from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class EntityStatus(str, Enum):
    ACTIVE = "active"
    PAUSED = "paused"


class ActionType(str, Enum):
    ADJUST_BID = "adjust_bid"
    ADJUST_BUDGET = "adjust_budget"
    PAUSE = "pause"
    RESUME = "resume"
    REALLOCATE_BUDGET = "reallocate_budget"
    NOOP = "noop"


@dataclass
class Campaign:
    id: str
    name: str
    platform: str
    status: EntityStatus
    daily_budget: float
    bid: float
    targeting: str = ""


@dataclass
class RawStats:
    campaign_id: str
    impressions: int
    clicks: int
    spend: float
    leads: int
    conversions: int
    revenue: float
    period_start: datetime
    period_end: datetime


@dataclass
class ComputedMetrics:
    campaign_id: str
    impressions: int
    clicks: int
    spend: float
    leads: int
    conversions: int
    revenue: float
    cpc: float
    cpl: float
    cpa: float
    ctr: float
    lead_rate: float
    cvr: float
    roas: float
    timestamp: datetime


@dataclass
class AgentAction:
    action_type: ActionType
    campaign_id: str
    old_value: float | None = None
    new_value: float | None = None
    reason: str = ""
    confidence: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class OptimizationTargets:
    target_cpa: float = 500.0
    target_cpl: float = 200.0
    target_roas: float = 3.0
    max_cpc: float = 80.0
    min_daily_budget: float = 300.0
    max_daily_budget: float = 15000.0
    max_bid_change_pct: float = 0.15
    pause_if_cpa_above: float = 2.0
    pause_if_cpl_above: float = 2.5
    scale_if_roas_above: float = 1.3


@dataclass
class AgentConfig:
    tick_minutes: int = 15
    lookback_hours: int = 24
    targets: OptimizationTargets = field(default_factory=OptimizationTargets)
    platform: str = "mock"
    db_path: str = "data/agent.db"
