from ad_agent.adapters.stub_base import StubPlatformAdapter


class InstagramAdsAdapter(StubPlatformAdapter):
    platform_id = "instagram"
    display_name = "Instagram (Meta)"

    def _required_env(self) -> list[str]:
        return ["META_ACCESS_TOKEN", "META_AD_ACCOUNT_ID"]
