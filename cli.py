#!/usr/bin/env python3
"""CLI for Ad Agent prototype."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table

from ad_agent.adapters.registry import list_platforms
from ad_agent.agent import AdAgent
from ad_agent.models import AgentConfig, OptimizationTargets

console = Console()


def cmd_simulate(args: argparse.Namespace) -> None:
    config = _load_config(args)
    agent = AdAgent.create(config)

    console.print(f"\n[bold cyan]Ad Agent[/] - simulyaciya {args.ticks} tikov po {config.tick_minutes} min\n")

    history = agent.run_simulation(ticks=args.ticks)
    first = history[0]["portfolio"] if history else {}
    last = history[-1]["portfolio"] if history else {}

    _print_portfolio_comparison(first, last)
    _print_final_campaigns(history[-1] if history else {})
    _print_recent_actions(agent)

    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
        console.print(f"\n[green]История сохранена:[/] {out}")


def cmd_tick(args: argparse.Namespace) -> None:
    config = _load_config(args)
    agent = AdAgent.create(config)
    result = agent.run_tick()
    _print_tick(result)


def cmd_status(args: argparse.Namespace) -> None:
    config = _load_config(args)
    agent = AdAgent.create(config)
    # warm up with some ticks if db empty
    if args.warmup:
        agent.run_simulation(ticks=args.warmup)
    state = agent.get_state()
    _print_state(state)


def cmd_platforms(_: argparse.Namespace) -> None:
    table = Table(title="Поддерживаемые площадки")
    table.add_column("ID")
    table.add_column("Название")
    table.add_column("Статус")
    table.add_column("Описание")
    for p in list_platforms():
        table.add_row(p["id"], p["name"], p["status"], p["description"])
    console.print(table)


def _load_config(args: argparse.Namespace) -> AgentConfig:
    targets = OptimizationTargets(
        target_cpa=args.target_cpa,
        target_cpl=args.target_cpl,
        target_roas=args.target_roas,
        max_cpc=args.max_cpc,
    )
    return AgentConfig(
        tick_minutes=args.tick_minutes,
        lookback_hours=args.lookback,
        targets=targets,
        platform=args.platform,
        db_path=args.db,
    )


def _print_portfolio_comparison(first: dict, last: dict) -> None:
    table = Table(title="Портфель: до → после")
    table.add_column("Метрика")
    table.add_column("Старт")
    table.add_column("Финал")
    table.add_column("Δ")

    for key in ("spend", "revenue", "leads", "roas", "cpl", "cpa", "cpc", "conversions"):
        a = first.get(key, 0)
        b = last.get(key, 0)
        delta = b - a if isinstance(a, (int, float)) else ""
        if key in ("roas", "cpa", "cpc", "cpl"):
            fmt = "{:.2f}"
        else:
            fmt = "{:.0f}" if key != "conversions" else "{}"
        table.add_row(key.upper(), fmt.format(a), fmt.format(b), fmt.format(delta) if delta != "" else "")

    console.print(table)


def _print_final_campaigns(snapshot: dict) -> None:
    table = Table(title="Кампании (финал)")
    table.add_column("Площадка")
    table.add_column("Кампания")
    table.add_column("Статус")
    table.add_column("Ставка")
    table.add_column("Бюджет")
    table.add_column("Заявки")
    table.add_column("CPL")
    table.add_column("ROAS")
    table.add_column("CPA")

    for c in snapshot.get("campaigns", []):
        m = c.get("metrics", {})
        table.add_row(
            c.get("platform", ""),
            c["name"],
            c["status"],
            f"{c['bid']:.0f}",
            f"{c['daily_budget']:.0f}",
            str(m.get("leads", 0)),
            f"{m.get('cpl', 0):.0f}",
            f"{m.get('roas', 0):.1f}",
            f"{m.get('cpa', 0):.0f}",
        )
    console.print(table)


def _print_recent_actions(agent: AdAgent) -> None:
    actions = agent.store.recent_actions(15)
    if not actions:
        return
    table = Table(title="Последние действия агента")
    table.add_column("Время")
    table.add_column("Кампания")
    table.add_column("Действие")
    table.add_column("Причина")

    for a in actions:
        table.add_row(
            a["timestamp"][:19],
            a["campaign_id"],
            a["action_type"],
            (a["reason"] or "")[:60],
        )
    console.print(table)


def _print_tick(result: dict) -> None:
    console.print(f"\n[bold]Тик #{result['tick']}[/]")
    p = result.get("portfolio", {})
    console.print(
        f"ROAS {p.get('roas', 0):.2f} | CPL {p.get('cpl', 0):.0f} | CPA {p.get('cpa', 0):.0f} | "
        f"Zayavki {p.get('leads', 0)} | Rashod {p.get('spend', 0):.0f}"
    )
    for a in result.get("actions", []):
        console.print(f"  → [yellow]{a['type']}[/] {a['campaign_name']}: {a['reason']}")


def _print_state(state: dict) -> None:
    console.print(f"\n[bold cyan]Платформа:[/] {state['platform']}")
    console.print(f"[bold]Тиков:[/] {state['tick_count']}")
    t = state["targets"]
    console.print(f"Celi: CPL <= {t['target_cpl']:.0f}, CPA <= {t['target_cpa']:.0f}, ROAS >= {t['target_roas']:.1f}")
    _print_final_campaigns(state)
    _print_recent_actions_table(state.get("recent_actions", []))


def _print_recent_actions_table(actions: list) -> None:
    if not actions:
        return
    table = Table(title="История действий")
    table.add_column("Время")
    table.add_column("Действие")
    table.add_column("Кампания")
    table.add_column("Причина")
    for a in actions:
        table.add_row(a["timestamp"][:19], a["action_type"], a["campaign_id"], (a["reason"] or "")[:50])
    console.print(table)


def main() -> None:
    import os
    if sys.platform == "win32":
        os.environ.setdefault("PYTHONIOENCODING", "utf-8")
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="Ad Agent")
    parser.add_argument("--db", default="data/agent.db", help="Путь к SQLite")
    parser.add_argument("--platform", default="mock", help="mock | yandex | google | instagram | telegram")
    parser.add_argument("--target-cpl", type=float, default=200, help="Celevoy CPL (zayavka)")
    parser.add_argument("--target-cpa", type=float, default=500, help="Celevoy CPA")
    parser.add_argument("--target-roas", type=float, default=3.0, help="Целевой ROAS")
    parser.add_argument("--max-cpc", type=float, default=80, help="Макс. CPC, ₽")
    parser.add_argument("--tick-minutes", type=int, default=15, help="Минут на тик симуляции")
    parser.add_argument("--lookback", type=int, default=24, help="Окно метрик, часов")

    sub = parser.add_subparsers(dest="command", required=True)

    sim = sub.add_parser("simulate", help="Прогнать N тиков и показать результат")
    sim.add_argument("ticks", type=int, nargs="?", default=48, help="Число тиков (по умолч. 48 = 12ч)")
    sim.add_argument("-o", "--output", help="Сохранить JSON истории")
    sim.set_defaults(func=cmd_simulate)

    tick = sub.add_parser("tick", help="Один тик оптимизации")
    tick.set_defaults(func=cmd_tick)

    status = sub.add_parser("status", help="Текущее состояние")
    status.add_argument("--warmup", type=int, default=0, help="Прогреть N тиков перед показом")
    status.set_defaults(func=cmd_status)

    pl = sub.add_parser("platforms", help="Spisok ploshchadok")
    pl.set_defaults(func=cmd_platforms)

    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    args.func(args)


if __name__ == "__main__":
    main()
