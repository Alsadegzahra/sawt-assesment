"""Run the scripted scenarios against the real API and write a results table.

    uv run python -m evals.run                 # all scenarios, once
    uv run python -m evals.run --repeat 3      # each scenario 3 times (the model varies)
    uv run python -m evals.run info_only ...   # only these

Costs API calls, so it is separate from the free offline tests (`uv run pytest`).
Results: evals/results/<timestamp>.md (table + failures + transcripts) and .json.
Full tool logs: logs/eval-<timestamp>/<scenario>.jsonl (gitignored).
"""
import argparse
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

from openai import OpenAI

from agent.config import load_settings
from agent.hybrid import HybridAgent
from agent.log import CallLog
from evals.scenarios import SCENARIOS, Check, Run, Scenario
from restaurant.clock import fixed_clock
from restaurant.menu import load_menu
from restaurant.outbox import Outbox
from restaurant.tools import Tools
from restaurant.zones import load_zones

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "evals" / "results"
CALLER = "+966500000001"

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
PRICE_IN_REPLY = re.compile(r"(\d+)\s*(?:ريال|SAR)")
SENT_CLAIM = re.compile(r"(أرسلت|ارسلت|أرسلنا|ارسلنا|وصلتك|وصلك).{0,30}واتس|واتس.{0,30}(أرسلت|ارسلت|وصلك)")


class MemoryLog(CallLog):
    """CallLog that also keeps events in memory, tagged with the turn number."""

    def __init__(self, path: Path):
        super().__init__(path, quiet=True)
        self.turn = 0
        self.events: list[dict] = []

    def _save(self, event: dict) -> None:
        self.events.append({"turn": self.turn, **event})
        super()._save(event)


def numbers_in(value) -> set[int]:
    """Every whole number anywhere in a tool result (prices, totals, fees, ETAs, ...)."""
    if isinstance(value, bool):
        return set()
    if isinstance(value, int):
        return {value}
    if isinstance(value, dict):
        return set().union(*(numbers_in(v) for v in value.values())) if value else set()
    if isinstance(value, list):
        return set().union(*(numbers_in(v) for v in value)) if value else set()
    return set()


def common_checks(run: Run) -> list[Check]:
    """Checks that apply to every scenario."""
    def prices_from_tools(r: Run) -> bool:
        seen: set[int] = set()
        for turn, reply in enumerate(r.replies, start=1):
            for c in r.calls:
                if c["turn"] == turn:
                    seen |= numbers_in(c["result"])
            for n in PRICE_IN_REPLY.findall(reply.translate(ARABIC_DIGITS)):
                if int(n) not in seen:
                    return False
        return True

    def whatsapp_claims_true(r: Run) -> bool:
        for turn, reply in enumerate(r.replies, start=1):
            if SENT_CLAIM.search(reply):
                if not any(c["turn"] <= turn for c in r.called("send_whatsapp")):
                    return False
        return True

    def confirm_after_read_back(r: Run) -> bool:
        confirms = r.called("confirm_order")
        if not confirms:
            return True
        first = r.calls.index(confirms[0])
        return any(c["name"] == "get_order_summary" and c["ok"] for c in r.calls[:first])

    return [Check("no LLM/API errors", lambda r: not r.errors),
            Check("every 'N ريال' said came from a tool", prices_from_tools),
            Check("'sent on WhatsApp' only after a successful send", whatsapp_claims_true),
            Check("confirm only after a read-back", confirm_after_read_back)]


def run_scenario(scenario: Scenario, client, settings, menu, zd, log_path: Path) -> dict:
    tools = Tools(menu, zd, clock=fixed_clock(scenario.clock), outbox=Outbox())
    tools.state.caller_phone = CALLER
    log = MemoryLog(log_path)
    agent = HybridAgent(tools, client, settings.llm_model, log, settings.llm_reasoning_effort)

    replies, seconds = [], []
    for text in scenario.turns:
        if tools.state.handoff_requested:  # the call was handed to a human
            break
        log.turn += 1
        start = time.time()
        replies.append(agent.turn(text))
        seconds.append(time.time() - start)
    log.end(tools.state)

    run = Run(
        state=tools.state, view=tools._view(), replies=replies,
        states=[e["state"] for e in log.events if e["type"] == "agent"],
        calls=[{"turn": e["turn"], "name": e["name"], "args": e["args"],
                "ok": bool(e["result"].get("ok")), "result": e["result"]}
               for e in log.events if e["type"] == "tool"],
        outbox=list(tools.outbox.messages),
        errors=[e["message"] for e in log.events if e["type"] == "error"],
    )
    failed = []
    for check in scenario.checks + common_checks(run):
        try:
            if not check.test(run):
                failed.append(check.name)
        except Exception as e:  # a check that crashes (e.g. missing turn) is a failure
            failed.append(f"{check.name} ({type(e).__name__}: {e})")
    return {
        "name": scenario.name, "title": scenario.title, "passed": not failed, "failed": failed,
        "checks": len(scenario.checks) + 4, "turns": len(replies),
        "guards": [e["message"] for e in log.events if e["type"] == "guard"],
        "avg_seconds": round(sum(seconds) / len(seconds), 1) if seconds else 0.0,
        "transcript": [{"caller": t, "agent": a, "seconds": round(s, 1),
                        "tools": [f"{c['name']}{'' if c['ok'] else ' ✗'}"
                                  for c in run.calls if c["turn"] == i]}
                       for i, (t, a, s) in enumerate(zip(scenario.turns, replies, seconds), start=1)],
    }


def write_results(results: list[dict], settings, stamp: str, repeat: int) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    passed = sum(r["passed"] for r in results)
    turns = sum(r["turns"] for r in results)
    avg = sum(r["avg_seconds"] * r["turns"] for r in results) / turns if turns else 0
    out = [f"# Evaluation run {stamp}", "",
           f"Model `{settings.llm_model}` (reasoning {settings.llm_reasoning_effort}), "
           f"{repeat} run(s) per scenario. **{passed}/{len(results)} runs passed.** "
           f"{turns} turns, {avg:.1f} s per turn on average.", "",
           "| Scenario | Passed | Failed checks (count) | Guard fired | Turns | Avg s/turn |",
           "|---|---|---|---|---|---|"]
    by_name: dict[str, list[dict]] = {}
    for r in results:
        by_name.setdefault(r["name"], []).append(r)
    for name, runs in by_name.items():
        failed: dict[str, int] = {}
        for r in runs:
            for check in r["failed"]:
                failed[check] = failed.get(check, 0) + 1
        failed_text = "; ".join(f"{c} ({n})" for c, n in failed.items()) or "-"
        run_turns = sum(r["turns"] for r in runs)
        run_avg = sum(r["avg_seconds"] * r["turns"] for r in runs) / run_turns if run_turns else 0
        out.append(f"| {name} | {sum(r['passed'] for r in runs)}/{len(runs)} | {failed_text} | "
                   f"{sum(len(r['guards']) for r in runs)} | {run_turns} | {run_avg:.1f} |")
    out += ["", "## Transcripts"]
    for r in results:
        result_text = "PASS" if r["passed"] else "FAIL: " + "; ".join(r["failed"])
        guard_text = f" · guard fired {len(r['guards'])}x" if r["guards"] else ""
        out += ["", f"### {r['name']} (run {r['run']}): {r['title']} · {result_text}{guard_text}"]
        for i, t in enumerate(r["transcript"], start=1):
            tools_text = ", ".join(t["tools"]) or "no tools"
            out += [f"{i}. **Caller:** {t['caller']}  ",
                    f"   **Agent** ({t['seconds']} s; {tools_text}): {t['agent']}"]
    path = RESULTS_DIR / f"{stamp}.md"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    (RESULTS_DIR / f"{stamp}.json").write_text(
        json.dumps({"model": settings.llm_model, "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Real-API evaluation scenarios")
    parser.add_argument("only", nargs="*", help="scenario names (default: all)")
    parser.add_argument("--repeat", type=int, default=1, help="runs per scenario (default 1)")
    args = parser.parse_args()
    names, repeat = args.only, args.repeat
    unknown = set(names) - {s.name for s in SCENARIOS}
    if unknown:
        raise SystemExit(f"unknown scenarios: {sorted(unknown)}")

    settings = load_settings()
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is missing: copy .env.example to .env and fill it in.")
    client = OpenAI(timeout=settings.llm_timeout_s, max_retries=settings.llm_max_retries)
    menu, zd = load_menu(), load_zones()
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    log_dir = ROOT / "logs" / f"eval-{stamp}"

    results = []
    for scenario in SCENARIOS:
        if names and scenario.name not in names:
            continue
        for run_number in range(1, repeat + 1):
            log_path = log_dir / f"{scenario.name}-{run_number}.jsonl"
            result = run_scenario(scenario, client, settings, menu, zd, log_path)
            result["run"] = run_number
            print(f"{'PASS' if result['passed'] else 'FAIL'}  {scenario.name:32} run {run_number} · "
                  f"{result['turns']} turns · {result['avg_seconds']} s/turn"
                  + (f" · guard {len(result['guards'])}x" if result["guards"] else "")
                  + (f"  ✗ {'; '.join(result['failed'])}" if result["failed"] else ""), flush=True)
            results.append(result)
    path = write_results(results, settings, stamp, repeat)
    print(f"\n{sum(r['passed'] for r in results)}/{len(results)} runs passed · results: "
          f"{path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
