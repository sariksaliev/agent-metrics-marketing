#!/usr/bin/env python3
"""Web dashboard for Ad Agent."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from ad_agent.adapters.registry import list_platforms
from ad_agent.agent import AdAgent
from ad_agent.models import AgentConfig, OptimizationTargets

agent: AdAgent | None = None
auto_run_task: asyncio.Task | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global agent, auto_run_task
    config = AgentConfig(
        platform="mock",
        targets=OptimizationTargets(target_cpl=200, target_cpa=500, target_roas=3.0, max_cpc=80),
        db_path="data/agent.db",
    )
    agent = AdAgent.create(config)
    agent.run_simulation(ticks=8)
    auto_run_task = asyncio.create_task(_auto_tick_loop())
    yield
    if auto_run_task:
        auto_run_task.cancel()


app = FastAPI(title="Ad Agent", version="0.2.0", lifespan=lifespan)


async def _auto_tick_loop() -> None:
    while True:
        await asyncio.sleep(5)
        if agent:
            agent.run_tick()


@app.get("/api/platforms")
def get_platforms():
    return list_platforms()


@app.get("/api/state")
def get_state():
    assert agent is not None
    return agent.get_state()


@app.post("/api/tick")
def run_tick():
    assert agent is not None
    return agent.run_tick()


@app.post("/api/simulate/{ticks}")
def simulate(ticks: int):
    assert agent is not None
    history = agent.run_simulation(ticks=min(ticks, 200))
    return {"ticks_run": len(history), "last": history[-1] if history else {}}


@app.get("/api/actions")
def get_actions():
    assert agent is not None
    return agent.store.recent_actions(50)


@app.get("/", response_class=HTMLResponse)
def dashboard():
    html_path = Path(__file__).parent / "static" / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=False)
