"""Layer 2 — Orchestrator: agent harness, retries, idempotency, background scheduler.

run_agent(agent_name, deal_id, trigger_type, idempotency_key):
  - enforces the tool allowlist (agents raise PermissionError via _require_allowed)
  - enforces max steps + timeout
  - retries with exponential backoff (max 3), then marks the run failed_permanent
  - replays the stored result when the same idempotency_key already succeeded
  - writes trace + result to agent_runs and audit_logs

Scheduler: lightweight background thread over scheduled_jobs (start/stop via API).
"""

from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import agents  # noqa: E402
import radar  # noqa: E402
from db import (
    start_agent_run,
    finish_agent_run,
    get_agent_runs,
    get_scheduled_jobs,
    touch_scheduled_job,
    get_successful_run_by_key,
    audit_log,
)

AGENT_REGISTRY = {
    "sourcing": agents.run_sourcing,
    "dd": agents.run_dd,
    "ic": agents.run_ic,
    "ops": agents.run_ops,
    # Public Overname-Radar: processes due weekly sector-radar subscriptions.
    "weekly_sector_radar": radar.run_weekly_radar,
}

MAX_STEPS = 25
TIMEOUT_SECONDS = 120
MAX_RETRIES = 3
# Configuration / permission mistakes will not fix themselves on a retry.
NON_RETRYABLE = (ValueError, PermissionError)

# scheduler state (module-level, single process)
_scheduler_thread: Optional[threading.Thread] = None
_scheduler_stop = threading.Event()


def _count_steps(result: Dict[str, Any]) -> int:
    steps = (result.get("trace") or {}).get("steps")
    return len(steps) if isinstance(steps, list) else 0


def _fail_permanently(
    run_id: int,
    agent_name: str,
    deal_id: Optional[int],
    attempts: int,
    error: str,
    trace: Dict[str, Any],
) -> Dict[str, Any]:
    finish_agent_run(
        run_id=run_id,
        status="failed_permanent",
        attempts=attempts,
        error_text=error,
        trace=trace,
    )
    audit_log(
        actor=agent_name,
        action="agent_run",
        deal_id=deal_id,
        sensitivity=agents.AGENT_CLASSIFICATION.get(agent_name, "public"),
        details={"status": "failed_permanent", "attempts": attempts, "error": error},
    )
    return {
        "run_id": run_id,
        "status": "failed_permanent",
        "error": error,
        "trace": trace,
    }


def run_agent(
    agent_name: str,
    deal_id: Optional[int] = None,
    trigger_type: str = "manual",
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    if agent_name not in AGENT_REGISTRY:
        raise ValueError(f"unknown agent: {agent_name}")

    # Idempotency: a key that already produced a successful run replays it.
    if idempotency_key:
        existing = get_successful_run_by_key(idempotency_key)
        if existing:
            return {
                "run_id": existing["id"],
                "status": "success",
                "result": existing.get("result") or {},
                "trace": existing.get("trace") or {},
                "idempotent_replay": True,
            }
    else:
        idempotency_key = f"{agent_name}:{deal_id}:{uuid.uuid4().hex[:8]}"

    run_id = start_agent_run(
        agent_name=agent_name,
        deal_id=deal_id,
        trigger_type=trigger_type,
        idempotency_key=idempotency_key,
    )

    attempt = 0
    last_error: Optional[str] = None
    trace: Dict[str, Any] = {"steps": [], "attempts": 0}
    fn = AGENT_REGISTRY[agent_name]

    while attempt < MAX_RETRIES:
        attempt += 1
        trace["attempts"] = attempt
        try:
            start = time.time()

            # DD / IC operate on one specific deal; Ops and Sourcing can run
            # across the whole pipeline (deal_id=None).
            if agent_name in ("dd", "ic") and deal_id is None:
                raise ValueError(f"{agent_name} requires deal_id")

            result = fn(deal_id=deal_id)
            elapsed_ms = int((time.time() - start) * 1000)

            steps = _count_steps(result)
            if steps > MAX_STEPS:
                raise RuntimeError(f"max steps exceeded ({steps} > {MAX_STEPS})")
            if elapsed_ms > TIMEOUT_SECONDS * 1000:
                raise TimeoutError(f"agent exceeded {TIMEOUT_SECONDS}s timeout")

            trace["steps"].append(result.get("trace", {}))
            trace["step_count"] = steps
            trace["elapsed_ms"] = elapsed_ms
            trace["result_summary"] = _summarize(result)

            finish_agent_run(
                run_id=run_id,
                status="success",
                attempts=attempt,
                error_text=None,
                trace=trace,
                result=result,
            )
            audit_log(
                actor=agent_name,
                action="agent_run",
                deal_id=deal_id,
                sensitivity=agents.AGENT_CLASSIFICATION.get(agent_name, "public"),
                details={
                    "status": "success",
                    "attempts": attempt,
                    "elapsed_ms": elapsed_ms,
                    "steps": steps,
                },
            )
            return {"run_id": run_id, "status": "success", "result": result, "trace": trace}

        except Exception as exc:
            last_error = str(exc)
            trace["steps"].append({"error": last_error, "attempt": attempt})

            if isinstance(exc, NON_RETRYABLE):
                return _fail_permanently(run_id, agent_name, deal_id, attempt, last_error, trace)

            if attempt < MAX_RETRIES:
                backoff = 2 ** (attempt - 1)
                time.sleep(backoff)
                finish_agent_run(
                    run_id=run_id,
                    status="retrying",
                    attempts=attempt,
                    error_text=last_error,
                    trace=trace,
                )
            else:
                return _fail_permanently(run_id, agent_name, deal_id, attempt, last_error, trace)

    # unreachable
    return _fail_permanently(
        run_id, agent_name, deal_id, attempt, last_error or "unknown error", trace
    )


def _summarize(result: Dict[str, Any]) -> Dict[str, Any]:
    agent = result.get("agent")
    if agent == "sourcing":
        rows = result.get("results", [])
        return {
            "deals_scanned": len(rows),
            "deals_created": sum(1 for r in rows if r.get("created")),
            "scores": [r["score"] for r in rows],
        }
    if agent == "dd":
        return {
            "deal_id": result.get("deal_id"),
            "citations": result.get("dd_findings", {}).get("_citations", []),
        }
    if agent == "ic":
        return {
            "deal_id": result.get("deal_id"),
            "memo_tier": result.get("ic_memo", {}).get("_model_tier"),
        }
    if agent == "ops":
        return {"alerts": len(result.get("alerts", []))}
    if agent == "weekly_sector_radar":
        return {"subscriptions_processed": len(result.get("results", []))}
    return {}


# =========================================================================== #
# background scheduler
# =========================================================================== #
def _parse_due(ts: Optional[str]) -> Optional[float]:
    """Parse a scheduled-job timestamp; naive values are treated as UTC."""
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _scheduler_loop() -> None:
    while not _scheduler_stop.is_set():
        _scheduler_stop.wait(5)
        if _scheduler_stop.is_set():
            break
        try:
            now = time.time()
            for job in get_scheduled_jobs():
                if not job["enabled"]:
                    continue
                due = _parse_due(job.get("next_run_at"))
                if due is None or due > now:
                    continue
                run_agent(
                    agent_name=job["agent_name"],
                    deal_id=None,
                    trigger_type="scheduled",
                    idempotency_key=f"sched:{job['id']}:{int(now)}",
                )
                touch_scheduled_job(job["id"])
            # Weekly sector radar (public subscriptions): every tick checks which
            # active subscriptions are due; the function itself is a fast no-op
            # when nothing is due and is protected by a non-blocking lock.
            try:
                radar.run_due_subscriptions()
            except Exception:
                pass
        except Exception:
            # the scheduler must never crash the process
            pass


def start_scheduler() -> bool:
    global _scheduler_thread
    if _scheduler_thread is not None and _scheduler_thread.is_alive():
        return False
    _scheduler_stop.clear()
    _scheduler_thread = threading.Thread(
        target=_scheduler_loop, name="pe-os-scheduler", daemon=True
    )
    _scheduler_thread.start()
    return True


def stop_scheduler() -> bool:
    global _scheduler_thread
    _scheduler_stop.set()
    if _scheduler_thread is not None:
        _scheduler_thread.join(timeout=3)
        _scheduler_thread = None
    return True


def get_runs(limit: int = 100) -> List[Dict[str, Any]]:
    return get_agent_runs(limit=limit)
