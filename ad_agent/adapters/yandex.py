from ad_agent.adapters.stub_base import StubPlatformAdapter


class YandexDirectAdapter(StubPlatformAdapter):
    """Yandex Direct API v5 — заглушка под live-интеграцию."""

    platform_id = "yandex"
    display_name = "Yandex Direct"

    def _required_env(self) -> list[str]:
        return ["YANDEX_DIRECT_TOKEN", "YANDEX_DIRECT_LOGIN"]
