from __future__ import annotations

from abc import ABC, abstractmethod

from ad_agent.models import Campaign, RawStats


class AdPlatformAdapter(ABC):
    """Unified interface for any ad platform (Yandex, Google, Meta, Telegram, ...)."""

    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @abstractmethod
    def list_campaigns(self) -> list[Campaign]:
        ...

    @abstractmethod
    def get_stats(self, since_hours: int = 24) -> list[RawStats]:
        ...

    @abstractmethod
    def set_bid(self, campaign_id: str, bid: float) -> None:
        ...

    @abstractmethod
    def set_daily_budget(self, campaign_id: str, budget: float) -> None:
        ...

    @abstractmethod
    def set_status(self, campaign_id: str, active: bool) -> None:
        ...

    @abstractmethod
    def advance_time(self, minutes: int) -> None:
        """Advance simulation clock (no-op for live APIs)."""
        ...
