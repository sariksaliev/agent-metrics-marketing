from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from ad_agent.models import AgentAction, ComputedMetrics


class MetricsStore:
    def __init__(self, db_path: str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS metric_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    campaign_id TEXT NOT NULL,
                    impressions INTEGER,
                    clicks INTEGER,
                    spend REAL,
                    leads INTEGER DEFAULT 0,
                    conversions INTEGER,
                    revenue REAL,
                    cpc REAL,
                    cpl REAL,
                    cpa REAL,
                    ctr REAL,
                    lead_rate REAL,
                    cvr REAL,
                    roas REAL,
                    timestamp TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS agent_actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action_type TEXT NOT NULL,
                    campaign_id TEXT NOT NULL,
                    old_value REAL,
                    new_value REAL,
                    reason TEXT,
                    confidence REAL,
                    timestamp TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS campaign_learning (
                    campaign_id TEXT PRIMARY KEY,
                    bid REAL,
                    observed_cpl REAL,
                    observed_cpa REAL,
                    observed_roas REAL,
                    samples INTEGER DEFAULT 0,
                    last_updated TEXT
                );
                """
            )
            self._migrate_columns(conn)

    def _migrate_columns(self, conn: sqlite3.Connection) -> None:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(metric_snapshots)")}
        migrations = {
            "leads": "INTEGER DEFAULT 0",
            "cpl": "REAL",
            "lead_rate": "REAL",
        }
        for col, typedef in migrations.items():
            if col not in cols:
                conn.execute(f"ALTER TABLE metric_snapshots ADD COLUMN {col} {typedef}")

        learn_cols = {row[1] for row in conn.execute("PRAGMA table_info(campaign_learning)")}
        if "observed_cpl" not in learn_cols:
            conn.execute("ALTER TABLE campaign_learning ADD COLUMN observed_cpl REAL")

    def save_metrics(self, metrics: list[ComputedMetrics]) -> None:
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO metric_snapshots
                (campaign_id, impressions, clicks, spend, leads, conversions, revenue,
                 cpc, cpl, cpa, ctr, lead_rate, cvr, roas, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        m.campaign_id,
                        m.impressions,
                        m.clicks,
                        m.spend,
                        m.leads,
                        m.conversions,
                        m.revenue,
                        m.cpc,
                        m.cpl,
                        m.cpa,
                        m.ctr,
                        m.lead_rate,
                        m.cvr,
                        m.roas,
                        m.timestamp.isoformat(),
                    )
                    for m in metrics
                ],
            )

    def save_action(self, action: AgentAction, timestamp: datetime) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_actions
                (action_type, campaign_id, old_value, new_value, reason, confidence, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    action.action_type.value,
                    action.campaign_id,
                    action.old_value,
                    action.new_value,
                    action.reason,
                    action.confidence,
                    timestamp.isoformat(),
                ),
            )

    def update_learning(
        self,
        campaign_id: str,
        bid: float,
        cpl: float,
        cpa: float,
        roas: float,
        timestamp: datetime,
    ) -> None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT samples, observed_cpl, observed_cpa, observed_roas FROM campaign_learning WHERE campaign_id = ?",
                (campaign_id,),
            ).fetchone()
            if row:
                n = row["samples"] + 1
                alpha = min(0.35, 2.0 / n)
                new_cpl = (row["observed_cpl"] or cpl) * (1 - alpha) + cpl * alpha
                new_cpa = (row["observed_cpa"] or cpa) * (1 - alpha) + cpa * alpha
                new_roas = (row["observed_roas"] or roas) * (1 - alpha) + roas * alpha
                conn.execute(
                    """
                    UPDATE campaign_learning
                    SET bid=?, observed_cpl=?, observed_cpa=?, observed_roas=?, samples=?, last_updated=?
                    WHERE campaign_id=?
                    """,
                    (bid, new_cpl, new_cpa, new_roas, n, timestamp.isoformat(), campaign_id),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO campaign_learning
                    (campaign_id, bid, observed_cpl, observed_cpa, observed_roas, samples, last_updated)
                    VALUES (?, ?, ?, ?, ?, 1, ?)
                    """,
                    (campaign_id, bid, cpl, cpa, roas, timestamp.isoformat()),
                )

    def get_learning(self, campaign_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM campaign_learning WHERE campaign_id = ?",
                (campaign_id,),
            ).fetchone()
            return dict(row) if row else None

    def recent_metrics(self, campaign_id: str, limit: int = 48) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM metric_snapshots
                WHERE campaign_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (campaign_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def recent_actions(self, limit: int = 50) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_actions ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def portfolio_summary(self, hours: int = 24) -> dict:
        cutoff = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT
                    SUM(spend) as total_spend,
                    SUM(revenue) as total_revenue,
                    SUM(leads) as total_leads,
                    SUM(conversions) as total_conversions,
                    SUM(clicks) as total_clicks,
                    SUM(impressions) as total_impressions
                FROM metric_snapshots
                WHERE timestamp >= ?
                """,
                (cutoff,),
            ).fetchone()
            if not row or row["total_spend"] is None:
                return {
                    "spend": 0,
                    "revenue": 0,
                    "leads": 0,
                    "conversions": 0,
                    "roas": 0,
                    "cpl": 0,
                    "cpa": 0,
                    "cpc": 0,
                }
            spend = row["total_spend"] or 0
            revenue = row["total_revenue"] or 0
            leads = row["total_leads"] or 0
            conv = row["total_conversions"] or 0
            clicks = row["total_clicks"] or 0
            return {
                "spend": round(spend, 2),
                "revenue": round(revenue, 2),
                "leads": leads,
                "conversions": conv,
                "roas": round(revenue / spend, 2) if spend else 0,
                "cpl": round(spend / leads, 2) if leads else 0,
                "cpa": round(spend / conv, 2) if conv else 0,
                "cpc": round(spend / clicks, 2) if clicks else 0,
            }
