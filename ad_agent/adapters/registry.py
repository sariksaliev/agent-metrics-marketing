from __future__ import annotations

from ad_agent.adapters.base import AdPlatformAdapter
from ad_agent.adapters.mock_platform import MockPlatformAdapter


def list_platforms() -> list[dict]:
    """Platforms known to the agent (live stubs + working mock)."""
    return [
        {
            "id": "mock",
            "name": "Multi-platform mock",
            "status": "ready",
            "description": "Yandex, Google, Instagram, Telegram в одном реалистичном симуляторе",
        },
        {
            "id": "yandex",
            "name": "Yandex Direct",
            "status": "stub",
            "description": "API v5 — нужны OAuth-токен и логин",
        },
        {
            "id": "google",
            "name": "Google Ads",
            "status": "stub",
            "description": "Google Ads API — нужен developer token + OAuth",
        },
        {
            "id": "instagram",
            "name": "Instagram (Meta)",
            "status": "stub",
            "description": "Marketing API — нужен Meta Business + access token",
        },
        {
            "id": "telegram",
            "name": "Telegram Ads",
            "status": "stub",
            "description": "Telegram Ads API — нужен рекламный кабинет",
        },
    ]


def create_platform(platform_id: str, *, seed: int = 42) -> AdPlatformAdapter:
    if platform_id in ("mock", "mock_yandex", ""):
        return MockPlatformAdapter(seed=seed)

    from ad_agent.adapters.google import GoogleAdsAdapter
    from ad_agent.adapters.instagram import InstagramAdsAdapter
    from ad_agent.adapters.telegram import TelegramAdsAdapter
    from ad_agent.adapters.yandex import YandexDirectAdapter

    stubs = {
        "yandex": YandexDirectAdapter,
        "google": GoogleAdsAdapter,
        "instagram": InstagramAdsAdapter,
        "telegram": TelegramAdsAdapter,
    }
    cls = stubs.get(platform_id)
    if cls is None:
        raise ValueError(f"Unknown platform: {platform_id}. Use: mock, yandex, google, instagram, telegram")
    return cls()
