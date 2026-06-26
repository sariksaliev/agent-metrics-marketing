from ad_agent.adapters.stub_base import StubPlatformAdapter


class GoogleAdsAdapter(StubPlatformAdapter):
    platform_id = "google"
    display_name = "Google Ads"

    def _required_env(self) -> list[str]:
        return ["GOOGLE_ADS_DEVELOPER_TOKEN", "GOOGLE_ADS_REFRESH_TOKEN", "GOOGLE_ADS_CUSTOMER_ID"]
