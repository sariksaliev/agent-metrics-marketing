from __future__ import annotations

from dataclasses import dataclass

from ad_agent.models import (
    ActionType,
    AgentAction,
    Campaign,
    ComputedMetrics,
    EntityStatus,
    OptimizationTargets,
)


@dataclass
class _CampaignScore:
    campaign_id: str
    efficiency: float  # higher = better
    cpa: float
    roas: float
    spend: float
    conversions: int
    confidence: float


class OptimizationEngine:
    """
    Rule-based optimizer with learning memory.

    Strategy (like a junior+ marketer with discipline):
    1. Score each campaign by efficiency (ROAS primary, CPA guardrail)
    2. Pause clear losers (high CPA, zero conversions with spend)
    3. Adjust bids toward target CPA using proportional control
    4. Reallocate budget from losers to winners (portfolio level)
    5. Use historical learning to avoid oscillation
    """

    def __init__(self, targets: OptimizationTargets) -> None:
        self.targets = targets

    def decide(
        self,
        campaigns: list[Campaign],
        metrics: list[ComputedMetrics],
        learning: dict[str, dict | None],
    ) -> list[AgentAction]:
        metrics_by_id = {m.campaign_id: m for m in metrics}
        actions: list[AgentAction] = []
        scores: list[_CampaignScore] = []

        for camp in campaigns:
            m = metrics_by_id.get(camp.id)
            if not m or m.clicks < 3:
                actions.append(
                    AgentAction(
                        action_type=ActionType.NOOP,
                        campaign_id=camp.id,
                        reason="Недостаточно данных для решения (мало кликов)",
                        confidence=0.2,
                    )
                )
                continue

            learn = learning.get(camp.id)
            eff_cpl = self._blend_metric(m.cpl, learn, "observed_cpl") if learn else m.cpl
            eff_cpa = self._blend_metric(m.cpa, learn, "observed_cpa") if learn else m.cpa
            eff_roas = self._blend_metric(m.roas, learn, "observed_roas") if learn else m.roas
            confidence = min(0.95, 0.3 + m.clicks * 0.02)

            score = self._efficiency_score(eff_cpa, eff_roas, m.conversions, m.leads, eff_cpl)
            scores.append(
                _CampaignScore(
                    campaign_id=camp.id,
                    efficiency=score,
                    cpa=eff_cpa,
                    roas=eff_roas,
                    spend=m.spend,
                    conversions=m.conversions,
                    confidence=confidence,
                )
            )

            actions.extend(self._campaign_actions(camp, m, eff_cpl, eff_cpa, eff_roas, confidence))

        actions.extend(self._budget_reallocation(campaigns, scores, metrics_by_id))
        return self._dedupe_actions(actions)

    def _dedupe_actions(self, actions: list[AgentAction]) -> list[AgentAction]:
        """One actionable change per campaign per tick (highest confidence wins)."""
        priority = {
            ActionType.PAUSE: 4,
            ActionType.RESUME: 3,
            ActionType.REALLOCATE_BUDGET: 2,
            ActionType.ADJUST_BID: 1,
            ActionType.ADJUST_BUDGET: 1,
            ActionType.NOOP: 0,
        }
        best: dict[str, AgentAction] = {}
        for a in actions:
            if a.action_type == ActionType.NOOP:
                continue
            prev = best.get(a.campaign_id)
            if not prev or priority[a.action_type] > priority[prev.action_type]:
                best[a.campaign_id] = a
            elif (
                prev
                and priority[a.action_type] == priority[prev.action_type]
                and a.confidence > prev.confidence
            ):
                best[a.campaign_id] = a
        return list(best.values())

    def _campaign_actions(
        self,
        camp: Campaign,
        m: ComputedMetrics,
        eff_cpl: float,
        eff_cpa: float,
        eff_roas: float,
        confidence: float,
    ) -> list[AgentAction]:
        actions: list[AgentAction] = []
        t = self.targets

        if m.spend > t.target_cpl * t.pause_if_cpl_above and m.leads == 0:
            if camp.status == EntityStatus.ACTIVE:
                actions.append(
                    AgentAction(
                        action_type=ActionType.PAUSE,
                        campaign_id=camp.id,
                        reason=f"Потрачено {m.spend:.0f}₽ без заявок — стоп",
                        confidence=0.88,
                    )
                )
            return actions

        if m.spend > t.target_cpa * 1.5 and m.conversions == 0 and m.leads == 0:
            if camp.status == EntityStatus.ACTIVE:
                actions.append(
                    AgentAction(
                        action_type=ActionType.PAUSE,
                        campaign_id=camp.id,
                        reason=f"Потрачено {m.spend:.0f}₽ без конверсий — стоп",
                        confidence=0.9,
                    )
                )
            return actions

        # Pause if CPA way above target
        if eff_cpa > t.target_cpa * t.pause_if_cpa_above and m.conversions >= 2:
            if camp.status == EntityStatus.ACTIVE:
                actions.append(
                    AgentAction(
                        action_type=ActionType.PAUSE,
                        campaign_id=camp.id,
                        old_value=camp.bid,
                        reason=f"CPA {eff_cpa:.0f}₽ >> цель {t.target_cpa:.0f}₽",
                        confidence=confidence,
                    )
                )
            return actions

        # Resume if was paused but metrics recovered (edge case for demo)
        if camp.status == EntityStatus.PAUSED and eff_roas >= t.target_roas:
            actions.append(
                AgentAction(
                    action_type=ActionType.RESUME,
                    campaign_id=camp.id,
                    reason=f"ROAS {eff_roas:.1f} выше цели — возобновляем",
                    confidence=confidence * 0.7,
                )
            )

        if camp.status != EntityStatus.ACTIVE:
            return actions

        # Bid adjustment — proportional control toward target CPA
        bid_action = self._bid_adjustment(camp, eff_cpl, eff_cpa, eff_roas, m, confidence)
        if bid_action:
            actions.append(bid_action)

        # CPC ceiling guard
        if m.cpc > t.max_cpc and camp.bid > 10:
            new_bid = max(10, camp.bid * (1 - t.max_bid_change_pct))
            actions.append(
                AgentAction(
                    action_type=ActionType.ADJUST_BID,
                    campaign_id=camp.id,
                    old_value=camp.bid,
                    new_value=round(new_bid, 2),
                    reason=f"CPC {m.cpc:.0f}₽ выше лимита {t.max_cpc:.0f}₽",
                    confidence=confidence,
                )
            )

        return actions

    def _bid_adjustment(
        self,
        camp: Campaign,
        eff_cpl: float,
        eff_cpa: float,
        eff_roas: float,
        m: ComputedMetrics,
        confidence: float,
    ) -> AgentAction | None:
        t = self.targets

        if m.conversions >= 1:
            cpa_ratio = eff_cpa / t.target_cpa if t.target_cpa and eff_cpa else 1.0
            if cpa_ratio > 1.15:
                delta = -t.max_bid_change_pct * min(1.0, (cpa_ratio - 1) * 1.5)
                return AgentAction(
                    action_type=ActionType.ADJUST_BID,
                    campaign_id=camp.id,
                    old_value=camp.bid,
                    new_value=round(max(8, camp.bid * (1 + delta)), 2),
                    reason=f"CPA выше цели на {(cpa_ratio-1)*100:.0f}% → снижаем ставку",
                    confidence=confidence,
                )
            if cpa_ratio < 0.85 and eff_roas >= t.target_roas * 0.9:
                scale = 1.3 if eff_roas >= t.target_roas * t.scale_if_roas_above else 1.0
                return AgentAction(
                    action_type=ActionType.ADJUST_BID,
                    campaign_id=camp.id,
                    old_value=camp.bid,
                    new_value=round(min(camp.bid * (1 + t.max_bid_change_pct * scale), t.max_cpc), 2),
                    reason=f"CPA ниже цели, ROAS {eff_roas:.1f} — наращиваем ставку",
                    confidence=confidence,
                )
            return None

        if m.leads >= 1:
            cpl_ratio = eff_cpl / t.target_cpl if t.target_cpl and eff_cpl else 1.0
            if cpl_ratio > 1.2:
                delta = -t.max_bid_change_pct * min(1.0, (cpl_ratio - 1) * 1.2)
                return AgentAction(
                    action_type=ActionType.ADJUST_BID,
                    campaign_id=camp.id,
                    old_value=camp.bid,
                    new_value=round(max(8, camp.bid * (1 + delta)), 2),
                    reason=f"CPL (заявка) выше цели на {(cpl_ratio-1)*100:.0f}% → снижаем ставку",
                    confidence=confidence,
                )
            if cpl_ratio < 0.8 and m.leads >= 2:
                return AgentAction(
                    action_type=ActionType.ADJUST_BID,
                    campaign_id=camp.id,
                    old_value=camp.bid,
                    new_value=round(min(camp.bid * (1 + t.max_bid_change_pct), t.max_cpc), 2),
                    reason=f"CPL ниже цели — наращиваем ставку за заявками",
                    confidence=confidence * 0.85,
                )

        if m.spend < t.target_cpl * 0.5:
            return None
        return None

    def _budget_reallocation(
        self,
        campaigns: list[Campaign],
        scores: list[_CampaignScore],
        metrics_by_id: dict[str, ComputedMetrics],
    ) -> list[AgentAction]:
        if len(scores) < 2:
            return []

        t = self.targets
        actions: list[AgentAction] = []
        sorted_scores = sorted(scores, key=lambda s: s.efficiency)

        loser = sorted_scores[0]
        winner = sorted_scores[-1]

        if loser.efficiency < 0.3 and winner.efficiency > 0.7 and loser.spend > 200:
            loser_camp = next(c for c in campaigns if c.id == loser.campaign_id)
            winner_camp = next(c for c in campaigns if c.id == winner.campaign_id)

            transfer = min(
                loser_camp.daily_budget * 0.15,
                winner_camp.daily_budget * 0.2,
                500,
            )
            if transfer < 50:
                return []

            new_loser_budget = max(t.min_daily_budget, loser_camp.daily_budget - transfer)
            new_winner_budget = min(t.max_daily_budget, winner_camp.daily_budget + transfer)

            actions.append(
                AgentAction(
                    action_type=ActionType.REALLOCATE_BUDGET,
                    campaign_id=loser.campaign_id,
                    old_value=loser_camp.daily_budget,
                    new_value=round(new_loser_budget, 2),
                    reason=f"Перераспределение: слабая кампания → {winner.campaign_id}",
                    confidence=0.75,
                    metadata={"to_campaign": winner.campaign_id, "amount": transfer},
                )
            )
            actions.append(
                AgentAction(
                    action_type=ActionType.REALLOCATE_BUDGET,
                    campaign_id=winner.campaign_id,
                    old_value=winner_camp.daily_budget,
                    new_value=round(new_winner_budget, 2),
                    reason=f"Получает бюджет от {loser.campaign_id}",
                    confidence=0.75,
                    metadata={"from_campaign": loser.campaign_id, "amount": transfer},
                )
            )

        return actions

    def _efficiency_score(
        self, cpa: float, roas: float, conversions: int, leads: int, cpl: float
    ) -> float:
        t = self.targets
        if conversions == 0 and leads == 0:
            return 0.1
        if conversions == 0 and leads > 0:
            cpl_score = max(0, min(1, t.target_cpl / max(cpl, 1)))
            return 0.5 * cpl_score + 0.5 * min(1, leads / 5)
        cpa_score = max(0, min(1, t.target_cpa / max(cpa, 1)))
        roas_score = max(0, min(1, roas / max(t.target_roas, 0.1)))
        return 0.4 * cpa_score + 0.6 * roas_score

    def _blend_metric(self, current: float, learn: dict, key: str) -> float:
        observed = learn.get(key) or current
        samples = learn.get("samples") or 0
        weight = min(0.6, samples * 0.05)
        return current * (1 - weight) + observed * weight
