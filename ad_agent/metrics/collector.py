from __future__ import annotations

from datetime import datetime

from ad_agent.models import ComputedMetrics, RawStats


def _safe_div(num: float, den: float, default: float = 0.0) -> float:
    return num / den if den else default


class MetricsCollector:
    """Сырые данные площадки → KPI маркетолога."""

    def compute(self, stats: list[RawStats], timestamp: datetime | None = None) -> list[ComputedMetrics]:
        ts = timestamp or datetime.utcnow()
        result: list[ComputedMetrics] = []
        for s in stats:
            result.append(
                ComputedMetrics(
                    campaign_id=s.campaign_id,
                    impressions=s.impressions,
                    clicks=s.clicks,
                    spend=round(s.spend, 2),
                    leads=s.leads,
                    conversions=s.conversions,
                    revenue=round(s.revenue, 2),
                    cpc=round(_safe_div(s.spend, s.clicks), 2),
                    cpl=round(_safe_div(s.spend, s.leads), 2),
                    cpa=round(_safe_div(s.spend, s.conversions), 2),
                    ctr=round(_safe_div(s.clicks, s.impressions), 4),
                    lead_rate=round(_safe_div(s.leads, s.clicks), 4),
                    cvr=round(_safe_div(s.conversions, s.clicks), 4),
                    roas=round(_safe_div(s.revenue, s.spend), 2),
                    timestamp=ts,
                )
            )
        return result

    def aggregate_portfolio(self, metrics: list[ComputedMetrics]) -> ComputedMetrics:
        impressions = sum(m.impressions for m in metrics)
        clicks = sum(m.clicks for m in metrics)
        spend = sum(m.spend for m in metrics)
        leads = sum(m.leads for m in metrics)
        conversions = sum(m.conversions for m in metrics)
        revenue = sum(m.revenue for m in metrics)
        return ComputedMetrics(
            campaign_id="__portfolio__",
            impressions=impressions,
            clicks=clicks,
            spend=round(spend, 2),
            leads=leads,
            conversions=conversions,
            revenue=round(revenue, 2),
            cpc=round(_safe_div(spend, clicks), 2),
            cpl=round(_safe_div(spend, leads), 2),
            cpa=round(_safe_div(spend, conversions), 2),
            ctr=round(_safe_div(clicks, impressions), 4),
            lead_rate=round(_safe_div(leads, clicks), 4),
            cvr=round(_safe_div(conversions, clicks), 4),
            roas=round(_safe_div(revenue, spend), 2),
            timestamp=metrics[0].timestamp if metrics else datetime.utcnow(),
        )
