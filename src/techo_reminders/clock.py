from datetime import date, datetime
from typing import Protocol
from zoneinfo import ZoneInfo

BOGOTA_ZONE = ZoneInfo("America/Bogota")


class Clock(Protocol):
    def now(self) -> datetime: ...
    def today(self) -> date: ...


class BogotaClock:
    def now(self) -> datetime:
        return datetime.now(BOGOTA_ZONE)

    def today(self) -> date:
        return self.now().date()
