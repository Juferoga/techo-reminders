from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest


class Metrics:
    def __init__(self, publisher: str) -> None:
        self.registry = CollectorRegistry()
        self.http_requests = Counter(
            "reminders_http_requests",
            "Peticiones HTTP atendidas",
            ["method", "route", "status"],
            registry=self.registry,
        )
        self.http_duration = Histogram(
            "reminders_http_request_duration_seconds",
            "Duracion de las peticiones HTTP",
            ["method", "route"],
            registry=self.registry,
        )
        self.runs = Counter(
            "reminders_runs",
            "Ejecuciones de recordatorios",
            ["outcome"],
            registry=self.registry,
        )
        self.events_published = Counter(
            "reminders_events_published",
            "Eventos publicados por tipo",
            ["event_type"],
            registry=self.registry,
        )
        self.invoices_skipped = Counter(
            "reminders_invoices_skipped",
            "Cuentas omitidas sin saldo pendiente",
            registry=self.registry,
        )
        Gauge(
            "reminders_publisher_info",
            "Publicador de eventos configurado",
            ["publisher"],
            registry=self.registry,
        ).labels(publisher).set(1)

    def render(self) -> bytes:
        return generate_latest(self.registry)
