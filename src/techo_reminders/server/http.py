import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, TextIO
from urllib.parse import urlsplit

from prometheus_client import CONTENT_TYPE_LATEST

from techo_reminders.handler import ValidationError, parse_as_of
from techo_reminders.observability.context import RequestContext, new_context
from techo_reminders.observability.logging import log_http_request
from techo_reminders.observability.metrics import Metrics
from techo_reminders.payments.port import UpstreamError
from techo_reminders.publishing.port import PublishError
from techo_reminders.reminders.service import ReminderService
from techo_reminders.server.problems import ApiError, problem_body

SILENT_ROUTES = frozenset({"/health", "/metrics"})
KNOWN_ROUTES = {
    "/health": frozenset({"GET"}),
    "/metrics": frozenset({"GET"}),
    "/invoke": frozenset({"POST"}),
}
MAX_BODY_BYTES = 65536


class ReminderHttpServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple[str, int],
        service: ReminderService,
        metrics: Metrics,
        log_stream: TextIO | None = None,
    ) -> None:
        self.service = service
        self.metrics = metrics
        self.log_stream = log_stream
        super().__init__(address, ReminderRequestHandler)


class ReminderRequestHandler(BaseHTTPRequestHandler):
    server: ReminderHttpServer

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def do_PATCH(self) -> None:
        self._dispatch("PATCH")

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _dispatch(self, method: str) -> None:
        started = time.perf_counter()
        path = urlsplit(self.path).path
        context = new_context(
            request_id=self.headers.get("X-Request-Id"),
            traceparent=self.headers.get("traceparent"),
        )
        route = path if path in KNOWN_ROUTES else "unmatched"
        status = 500
        try:
            if path not in KNOWN_ROUTES:
                raise ApiError(404, "NOT_FOUND", "La ruta solicitada no existe")
            if method not in KNOWN_ROUTES[path]:
                raise ApiError(405, "METHOD_NOT_ALLOWED", "Metodo no permitido en esta ruta")
            if path == "/health":
                status = self._send_json(200, {"status": "UP"}, context.request_id)
            elif path == "/metrics":
                status = self._send_bytes(
                    200,
                    self.server.metrics.render(),
                    CONTENT_TYPE_LATEST,
                    context.request_id,
                )
            else:
                status = self._handle_invoke(context)
        except ApiError as error:
            status = self._send_problem(error, path, context.request_id)
        except ValidationError as error:
            api_error = ApiError(
                400,
                "VALIDATION_ERROR",
                "Los datos enviados no son validos",
                errors=((error.field, error.message),),
            )
            status = self._send_problem(api_error, path, context.request_id)
        except (UpstreamError, PublishError):
            api_error = ApiError(
                502,
                "UPSTREAM_ERROR",
                "No fue posible completar la ejecucion por un fallo de dependencia",
            )
            status = self._send_problem(api_error, path, context.request_id)
        except Exception:
            api_error = ApiError(
                500,
                "INTERNAL_ERROR",
                "Ocurrio un error interno al procesar la solicitud",
            )
            status = self._send_problem(api_error, path, context.request_id)
        finally:
            duration_seconds = time.perf_counter() - started
            if route not in SILENT_ROUTES:
                self.server.metrics.http_requests.labels(method, route, str(status)).inc()
                self.server.metrics.http_duration.labels(method, route).observe(duration_seconds)
                log_http_request(
                    request_id=context.request_id,
                    method=method,
                    route=route,
                    status=status,
                    duration_ms=duration_seconds * 1000.0,
                    stream=self.server.log_stream,
                )

    def _handle_invoke(self, context: RequestContext) -> int:
        payload = self._read_json_body()
        as_of = parse_as_of(payload.get("asOf"))
        result = self.server.service.run(context, as_of=as_of)
        return self._send_json(200, result.to_dict(), context.request_id)

    def _read_json_body(self) -> dict[str, Any]:
        raw_length = self.headers.get("Content-Length")
        if not raw_length:
            return {}
        try:
            length = int(raw_length)
        except ValueError as error:
            raise ApiError(400, "VALIDATION_ERROR", "Content-Length invalido") from error
        if length == 0:
            return {}
        if length < 0 or length > MAX_BODY_BYTES:
            raise ApiError(400, "VALIDATION_ERROR", "El cuerpo supera el tamano permitido")
        raw = self.rfile.read(length)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ApiError(400, "VALIDATION_ERROR", "El cuerpo debe ser un JSON valido") from error
        if not isinstance(parsed, dict):
            raise ApiError(400, "VALIDATION_ERROR", "El cuerpo debe ser un objeto JSON")
        return parsed

    def _send_json(self, status: int, body: dict[str, Any], request_id: str) -> int:
        raw = json.dumps(body, separators=(",", ":")).encode("utf-8")
        return self._send_bytes(status, raw, "application/json", request_id)

    def _send_problem(self, error: ApiError, instance: str, request_id: str) -> int:
        raw = json.dumps(
            problem_body(error, instance, request_id), separators=(",", ":")
        ).encode("utf-8")
        return self._send_bytes(error.status, raw, "application/problem+json", request_id)

    def _send_bytes(
        self,
        status: int,
        payload: bytes,
        content_type: str,
        request_id: str,
    ) -> int:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Request-Id", request_id)
        self.end_headers()
        self.wfile.write(payload)
        return status


def create_server(
    host: str,
    port: int,
    service: ReminderService,
    metrics: Metrics,
    log_stream: TextIO | None = None,
) -> ReminderHttpServer:
    return ReminderHttpServer((host, port), service, metrics, log_stream=log_stream)
