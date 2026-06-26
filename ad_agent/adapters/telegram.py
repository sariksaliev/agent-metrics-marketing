from ad_agent.adapters.stub_base import StubPlatformAdapter


class TelegramAdsAdapter(StubPlatformAdapter):
    platform_id = "telegram"
    display_name = "Telegram Ads"

    def _required_env(self) -> list[str]:
        return ["TELEGRAM_ADS_TOKEN", "TELEGRAM_AD_ACCOUNT_ID"]
