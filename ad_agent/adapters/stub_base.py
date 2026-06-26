from __future__ import annotations

from ad_agent.adapters.base import AdPlatformAdapter
from ad_agent.models import Campaign, RawStats


class StubPlatformAdapter(AdPlatformAdapter):
    """
    Base for live platform adapters not yet wired to API.
    Documents the contract; raises clear error until credentials are set.
    """

    platform_id: str = "stub"
    display_name: str = "Stub"

    def __init__(self) -> None:
        missing = [k for k in self._required_env() if not self._get_env(k)]
        if missing:
            raise NotImplementedError(
                f"{self.display_name}: live API не подключён. "
                f"Задайте переменные окружения: {', '.join(missing)}. "
                f"Для демо используйте: python cli.py simulate 48 --platform mock"
            )

    def _required_env(self) -> list[str]:
        return []

    @staticmethod
    def _get_env(key: str) -> str | None:
        import os

        return os.environ.get(key)

    @property
    def name(self) -> str:
        return self.platform_id

    def list_campaigns(self) -> list[Campaign]:
        raise NotImplementedError

    def get_stats(self, since_hours: int = 24) -> list[RawStats]:
        raise NotImplementedError

    def set_bid(self, campaign_id: str, bid: float) -> None:
        raise NotImplementedError

    def set_daily_budget(self, campaign_id: str, budget: float) -> None:
        raise NotImplementedError

    def set_status(self, campaign_id: str, active: bool) -> None:
        raise NotImplementedError

    def advance_time(self, minutes: int) -> None:
        pass
