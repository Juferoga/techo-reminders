import signal
import sys
import threading
from types import FrameType

from techo_reminders.app import build_service
from techo_reminders.config import Config, ConfigError
from techo_reminders.observability.metrics import Metrics
from techo_reminders.server.http import create_server


def main() -> int:
    try:
        config = Config.from_env()
    except ConfigError as error:
        sys.stderr.write(f"Error de configuracion: {error}\n")
        return 2

    metrics = Metrics(config.event_publisher)
    service = build_service(config, metrics=metrics)
    server = create_server("0.0.0.0", config.port, service, metrics)

    def handle_signal(signum: int, frame: FrameType | None) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
