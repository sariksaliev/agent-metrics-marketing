from __future__ import annotations

from ad_agent.adapters.base import AdPlatformAdapter
from ad_agent.adapters.google import GoogleAdsAdapter
from ad_agent.adapters.instagram import InstagramAdsAdapter
from ad_agent.adapters.mock_platform import MockPlatformAdapter
from ad_agent.adapters.registry import create_platform, list_platforms
from ad_agent.adapters.telegram import TelegramAdsAdapter
from ad_agent.adapters.yandex import YandexDirectAdapter

__all__ = [
    "AdPlatformAdapter",
    "GoogleAdsAdapter",
    "InstagramAdsAdapter",
    "MockPlatformAdapter",
    "TelegramAdsAdapter",
    "YandexDirectAdapter",
    "create_platform",
    "list_platforms",
]
