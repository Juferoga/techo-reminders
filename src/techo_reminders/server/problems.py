from collections.abc import Sequence
from typing import Any

TITLES = {
    400: "Solicitud incorrecta",
    404: "No encontrado",
    405: "Metodo no permitido",
    500: "Error interno del servidor",
    502: "Puerta de enlace incorrecta",
    503: "Servicio no disponible",
}


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        detail: str,
        errors: Sequence[tuple[str, str]] = (),
    ) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.errors = tuple(errors)


def problem_body(error: ApiError, instance: str, request_id: str) -> dict[str, Any]:
    return {
        "type": "about:blank",
        "title": TITLES.get(error.status, "Error"),
        "status": error.status,
        "detail": error.detail,
        "instance": instance,
        "code": error.code,
        "requestId": request_id,
        "errors": [{"field": field, "message": message} for field, message in error.errors],
    }
