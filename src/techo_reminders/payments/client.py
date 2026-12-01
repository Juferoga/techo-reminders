from datetime import date
from typing import Any

import httpx

from techo_reminders.observability.context import RequestContext
from techo_reminders.payments.port import DueInvoice, UpstreamError

CLIENT_NAME = "job"


def _parse_invoice(raw: Any) -> DueInvoice:
    if not isinstance(raw, dict):
        raise UpstreamError("Respuesta invalida de payments: cuenta mal formada")
    try:
        invoice_id = str(raw["id"])
        tenant_user_id = str(raw["tenantUserId"])
        period = str(raw["period"])
        pending_amount = int(raw["pendingAmount"])
        due_date = date.fromisoformat(str(raw["dueDate"]))
    except (KeyError, TypeError, ValueError) as error:
        raise UpstreamError("Respuesta invalida de payments: faltan campos de la cuenta") from error
    if not invoice_id or not tenant_user_id or not period:
        raise UpstreamError("Respuesta invalida de payments: campos vacios en la cuenta")
    return DueInvoice(
        invoice_id=invoice_id,
        tenant_user_id=tenant_user_id,
        period=period,
        pending_amount=pending_amount,
        due_date=due_date,
    )


class HttpInvoicesGateway:
    def __init__(
        self,
        base_url: str,
        page_size: int = 100,
        timeout_seconds: float = 10.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._page_size = page_size
        self._timeout_seconds = timeout_seconds
        self._client = client

    def list_due_invoices(
        self, due_within_days: int, context: RequestContext
    ) -> list[DueInvoice]:
        if self._client is not None:
            return self._fetch_all_pages(self._client, due_within_days, context)
        with httpx.Client(timeout=self._timeout_seconds) as client:
            return self._fetch_all_pages(client, due_within_days, context)

    def _fetch_all_pages(
        self,
        client: httpx.Client,
        due_within_days: int,
        context: RequestContext,
    ) -> list[DueInvoice]:
        collected: list[DueInvoice] = []
        page = 0
        while True:
            headers = {
                "Accept": "application/json",
                "X-Client": CLIENT_NAME,
                "X-Request-Id": context.request_id,
                "traceparent": context.child_traceparent(),
            }
            params = {
                "dueWithinDays": due_within_days,
                "page": page,
                "size": self._page_size,
            }
            try:
                response = client.get(
                    f"{self._base_url}/invoices",
                    params=params,
                    headers=headers,
                )
            except httpx.HTTPError as error:
                raise UpstreamError("No fue posible consultar las cuentas en payments") from error

            if response.status_code != 200:
                raise UpstreamError(
                    f"payments respondio con estado {response.status_code} al consultar cuentas"
                )

            try:
                payload = response.json()
            except ValueError as error:
                raise UpstreamError("payments devolvio una respuesta JSON invalida") from error

            if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
                raise UpstreamError("payments devolvio una pagina invalida")

            raw_items = payload["items"]
            total = payload.get("total")
            if not isinstance(total, int) or total < 0:
                raise UpstreamError("payments devolvio un total invalido")

            for item in raw_items:
                collected.append(_parse_invoice(item))

            if not raw_items or len(collected) >= total or len(raw_items) < self._page_size:
                return collected
            page += 1
