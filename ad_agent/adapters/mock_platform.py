from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ad_agent.adapters.base import AdPlatformAdapter
from ad_agent.models import Campaign, EntityStatus, RawStats


@dataclass
class _CampaignSim:
    campaign: Campaign
    audience_quality: float
    competition: float
    base_ctr: float
    avg_order_value: float
    impressions_buffer: int = 0
    clicks_buffer: int = 0
    spend_buffer: float = 0.0
    leads_buffer: int = 0
    conversions_buffer: int = 0
    revenue_buffer: float = 0.0
    history: list[RawStats] = field(default_factory=list)


class MockPlatformAdapter(AdPlatformAdapter):
    """
    Multi-platform mock: Yandex, Google, Instagram, Telegram в одном симуляторе.

    Воронка: показ → клик → заявка → конверсия (покупка).
    Качество аудитории скрыто — агент учится только по метрикам.
    """

    def __init__(self, seed: int = 42) -> None:
        self._rng = random.Random(seed)
        self._clock = datetime(2026, 6, 25, 9, 0, 0)
        self._campaigns: dict[str, _CampaignSim] = {}
        self._init_demo_campaigns()

    @property
    def name(self) -> str:
        return "mock"

    @property
    def current_time(self) -> datetime:
        return self._clock

    def _init_demo_campaigns(self) -> None:
        presets = [
            ("cmp_yd_brand", "yandex", "Поиск — бренд", 45.0, 2500.0, 0.85, 0.6, 0.08, 3200),
            ("cmp_yd_generic", "yandex", "Поиск — общие", 55.0, 3000.0, 0.55, 0.85, 0.04, 2800),
            ("cmp_g_search", "google", "Google Search", 62.0, 2800.0, 0.62, 0.75, 0.035, 3100),
            ("cmp_ig_stories", "instagram", "Instagram Stories", 35.0, 2200.0, 0.45, 0.65, 0.018, 2400),
            ("cmp_tg_feed", "telegram", "Telegram Ads", 30.0, 1800.0, 0.48, 0.7, 0.015, 1900),
        ]
        for cid, platform, name, bid, budget, quality, competition, ctr, aov in presets:
            self._campaigns[cid] = _CampaignSim(
                campaign=Campaign(
                    id=cid,
                    name=name,
                    platform=platform,
                    status=EntityStatus.ACTIVE,
                    daily_budget=budget,
                    bid=bid,
                    targeting=name,
                ),
                audience_quality=quality,
                competition=competition,
                base_ctr=ctr,
                avg_order_value=aov,
            )

    def list_campaigns(self) -> list[Campaign]:
        return [s.campaign for s in self._campaigns.values()]

    def _aggregate(self, stats: list[RawStats], campaign_id: str, cutoff: datetime) -> RawStats | None:
        if not stats:
            return None
        return RawStats(
            campaign_id=campaign_id,
            impressions=sum(s.impressions for s in stats),
            clicks=sum(s.clicks for s in stats),
            spend=sum(s.spend for s in stats),
            leads=sum(s.leads for s in stats),
            conversions=sum(s.conversions for s in stats),
            revenue=sum(s.revenue for s in stats),
            period_start=min(s.period_start for s in stats),
            period_end=max(s.period_end for s in stats),
        )

    def get_stats(self, since_hours: int = 24) -> list[RawStats]:
        cutoff = self._clock - timedelta(hours=since_hours)
        result: list[RawStats] = []
        for sim in self._campaigns.values():
            period_stats = [h for h in sim.history if h.period_end >= cutoff]
            agg = self._aggregate(period_stats, sim.campaign.id, cutoff)
            if agg:
                result.append(agg)
            elif sim.impressions_buffer or sim.clicks_buffer:
                result.append(
                    RawStats(
                        campaign_id=sim.campaign.id,
                        impressions=sim.impressions_buffer,
                        clicks=sim.clicks_buffer,
                        spend=sim.spend_buffer,
                        leads=sim.leads_buffer,
                        conversions=sim.conversions_buffer,
                        revenue=sim.revenue_buffer,
                        period_start=cutoff,
                        period_end=self._clock,
                    )
                )
        return result

    def set_bid(self, campaign_id: str, bid: float) -> None:
        self._campaigns[campaign_id].campaign.bid = max(5.0, round(bid, 2))

    def set_daily_budget(self, campaign_id: str, budget: float) -> None:
        self._campaigns[campaign_id].campaign.daily_budget = max(100.0, round(budget, 2))

    def set_status(self, campaign_id: str, active: bool) -> None:
        sim = self._campaigns[campaign_id]
        sim.campaign.status = EntityStatus.ACTIVE if active else EntityStatus.PAUSED

    def advance_time(self, minutes: int) -> None:
        period_start = self._clock
        self._clock += timedelta(minutes=minutes)
        period_end = self._clock

        hour_factor = self._hourly_traffic_factor(self._clock.hour)
        tick_scale = minutes / 60.0

        for sim in self._campaigns.values():
            if sim.campaign.status != EntityStatus.ACTIVE:
                continue

            c = sim.campaign
            budget_left = c.daily_budget * self._rng.uniform(0.4, 0.9)
            if budget_left <= 0:
                continue

            win_rate = self._auction_win_rate(c.bid, sim.competition)
            base_impressions = 800 * hour_factor * tick_scale * win_rate
            impressions = max(0, int(self._rng.gauss(base_impressions, base_impressions * 0.2)))

            ctr = sim.base_ctr * (0.9 + 0.2 * win_rate) * self._rng.uniform(0.85, 1.15)
            clicks = min(impressions, max(0, int(impressions * ctr + self._rng.gauss(0, 1))))

            cpc = c.bid * self._rng.uniform(0.92, 1.08)
            spend = min(budget_left, clicks * cpc)
            if spend < budget_left * 0.1 and impressions > 50:
                spend = min(budget_left, spend * self._rng.uniform(1.0, 1.4))

            actual_clicks = int(spend / cpc) if cpc > 0 else 0

            lead_rate = sim.audience_quality * 0.14 * self._rng.uniform(0.75, 1.25)
            sale_rate = 0.22 * sim.audience_quality * self._rng.uniform(0.8, 1.2)

            leads = 0
            conversions = 0
            for _ in range(actual_clicks):
                if self._rng.random() < lead_rate:
                    leads += 1
                    if self._rng.random() < sale_rate:
                        conversions += 1

            revenue = conversions * sim.avg_order_value * self._rng.uniform(0.95, 1.05)

            sim.impressions_buffer += impressions
            sim.clicks_buffer += actual_clicks
            sim.spend_buffer += spend
            sim.leads_buffer += leads
            sim.conversions_buffer += conversions
            sim.revenue_buffer += revenue

            sim.history.append(
                RawStats(
                    campaign_id=c.id,
                    impressions=impressions,
                    clicks=actual_clicks,
                    spend=spend,
                    leads=leads,
                    conversions=conversions,
                    revenue=revenue,
                    period_start=period_start,
                    period_end=period_end,
                )
            )

    def _auction_win_rate(self, bid: float, competition: float) -> float:
        x = (bid - 35) / 15 - competition
        return 1 / (1 + math.exp(-x))

    def _hourly_traffic_factor(self, hour: int) -> float:
        curve = {0: 0.3, 6: 0.5, 9: 1.0, 12: 0.9, 15: 1.1, 18: 0.85, 21: 0.6, 23: 0.4}
        keys = sorted(curve)
        for i, k in enumerate(keys):
            if hour < k:
                return curve[keys[max(0, i - 1)]]
            if i == len(keys) - 1 or hour < keys[i + 1]:
                lo, hi = k, keys[min(i + 1, len(keys) - 1)]
                t = (hour - lo) / max(1, hi - lo)
                return curve[lo] + t * (curve[hi] - curve[lo])
        return 0.5
