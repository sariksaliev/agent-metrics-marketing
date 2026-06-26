from __future__ import annotations

import logging
from datetime import datetime

from ad_agent.adapters.base import AdPlatformAdapter
from ad_agent.adapters.mock_platform import MockPlatformAdapter
from ad_agent.adapters.registry import create_platform
from ad_agent.metrics.collector import MetricsCollector
from ad_agent.metrics.store import MetricsStore
from ad_agent.models import ActionType, AgentAction, AgentConfig, Campaign
from ad_agent.optimizer.engine import OptimizationEngine

logger = logging.getLogger(__name__)


class AdAgent:
    """
    Main control loop:

        observe → compute KPIs → learn → decide → act → log
    """

    def __init__(
        self,
        platform: AdPlatformAdapter,
        config: AgentConfig | None = None,
    ) -> None:
        self.platform = platform
        self.config = config or AgentConfig()
        self.collector = MetricsCollector()
        self.store = MetricsStore(self.config.db_path)
        self.optimizer = OptimizationEngine(self.config.targets)
        self.tick_count = 0
        self.action_log: list[dict] = []

    @classmethod
    def create(cls, config: AgentConfig | None = None) -> AdAgent:
        cfg = config or AgentConfig()
        platform = create_platform(cfg.platform)
        return cls(platform, cfg)

    @classmethod
    def create_demo(cls, config: AgentConfig | None = None) -> AdAgent:
        cfg = config or AgentConfig()
        cfg.platform = "mock"
        return cls.create(cfg)

    def run_tick(self) -> dict:
        now = datetime.utcnow()
        if isinstance(self.platform, MockPlatformAdapter):
            self.platform.advance_time(self.config.tick_minutes)

        raw_stats = self.platform.get_stats(since_hours=self.config.lookback_hours)
        metrics = self.collector.compute(raw_stats, timestamp=now)

        decision_hours = max(1, self.config.tick_minutes * 4 // 60) or 1
        decision_stats = self.platform.get_stats(since_hours=decision_hours)
        decision_metrics = self.collector.compute(decision_stats, timestamp=now)

        self.store.save_metrics(metrics)

        campaigns = self.platform.list_campaigns()
        learning = {c.id: self.store.get_learning(c.id) for c in campaigns}

        for m in decision_metrics:
            camp = next((c for c in campaigns if c.id == m.campaign_id), None)
            if camp and (m.leads > 0 or m.conversions > 0):
                self.store.update_learning(camp.id, camp.bid, m.cpl, m.cpa, m.roas, now)

        actions = self.optimizer.decide(campaigns, decision_metrics, learning)
        applied = self._apply_actions(actions, campaigns)

        self.tick_count += 1
        portfolio = self.collector.aggregate_portfolio(metrics) if metrics else None

        result = {
            "tick": self.tick_count,
            "timestamp": now.isoformat(),
            "campaigns": [self._campaign_snapshot(c, metrics) for c in campaigns],
            "portfolio": self._metrics_dict(portfolio) if portfolio else {},
            "actions": applied,
        }
        self.action_log.extend(applied)
        return result

    def run_simulation(self, ticks: int = 48) -> list[dict]:
        return [self.run_tick() for _ in range(ticks)]

    def _apply_actions(self, actions: list[AgentAction], campaigns: list[Campaign]) -> list[dict]:
        applied: list[dict] = []
        now = datetime.utcnow()
        camp_map = {c.id: c for c in campaigns}

        for action in actions:
            if action.action_type == ActionType.NOOP:
                continue
            camp = camp_map.get(action.campaign_id)
            if not camp:
                continue
            try:
                if action.action_type == ActionType.ADJUST_BID and action.new_value is not None:
                    self.platform.set_bid(action.campaign_id, action.new_value)
                elif action.action_type in (ActionType.ADJUST_BUDGET, ActionType.REALLOCATE_BUDGET):
                    if action.new_value is not None:
                        self.platform.set_daily_budget(action.campaign_id, action.new_value)
                elif action.action_type == ActionType.PAUSE:
                    self.platform.set_status(action.campaign_id, False)
                elif action.action_type == ActionType.RESUME:
                    self.platform.set_status(action.campaign_id, True)

                self.store.save_action(action, now)
                applied.append(
                    {
                        "type": action.action_type.value,
                        "campaign_id": action.campaign_id,
                        "campaign_name": camp.name,
                        "platform": camp.platform,
                        "old": action.old_value,
                        "new": action.new_value,
                        "reason": action.reason,
                        "confidence": round(action.confidence, 2),
                    }
                )
            except Exception as e:
                logger.error("Failed to apply %s: %s", action, e)
        return applied

    def _campaign_snapshot(self, camp: Campaign, metrics: list) -> dict:
        m = next((x for x in metrics if x.campaign_id == camp.id), None)
        return {
            "id": camp.id,
            "name": camp.name,
            "platform": camp.platform,
            "status": camp.status.value,
            "bid": camp.bid,
            "daily_budget": camp.daily_budget,
            "metrics": self._metrics_dict(m) if m else {},
            "learning": self.store.get_learning(camp.id),
        }

    @staticmethod
    def _metrics_dict(m) -> dict:
        if not m:
            return {}
        return {
            "impressions": m.impressions,
            "clicks": m.clicks,
            "spend": m.spend,
            "leads": m.leads,
            "conversions": m.conversions,
            "revenue": m.revenue,
            "cpc": m.cpc,
            "cpl": m.cpl,
            "cpa": m.cpa,
            "ctr": m.ctr,
            "lead_rate": m.lead_rate,
            "cvr": m.cvr,
            "roas": m.roas,
        }

    def get_state(self) -> dict:
        campaigns = self.platform.list_campaigns()
        raw = self.platform.get_stats(since_hours=self.config.lookback_hours)
        metrics = self.collector.compute(raw)
        return {
            "platform": self.platform.name,
            "tick_count": self.tick_count,
            "targets": {
                "target_cpl": self.config.targets.target_cpl,
                "target_cpa": self.config.targets.target_cpa,
                "target_roas": self.config.targets.target_roas,
                "max_cpc": self.config.targets.max_cpc,
            },
            "campaigns": [self._campaign_snapshot(c, metrics) for c in campaigns],
            "portfolio": self._metrics_dict(self.collector.aggregate_portfolio(metrics))
            if metrics
            else {},
            "recent_actions": self.store.recent_actions(20),
            "summary": self.store.portfolio_summary(),
        }
