"""Layer 6 — Model router: cheap / eu / frontier with hard privacy guard.

Tier config is read from environment variables (repo-root .env, backend/.env or
real env vars; see db._load_env_files). In MOCK_MODE (default) the router returns
deterministic synthetic answers without calling any LLM, so the app works with
zero API keys. When MOCK_MODE=false it calls an OpenAI-compatible HTTP endpoint
for the selected tier.

Hard privacy rule: data_classification == "confidential" never selects "cheap".
It uses "eu"; "frontier" only when FRONTIER_EU_APPROVED=true, otherwise the call
falls back to "eu" and is flagged with policy_fallback=True.

Every call is appended to audit_logs (tier, classification, latency_ms,
est_tokens, est_cost, agent_name, deal_id).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from typing import Any, Dict, Optional

from db import audit_log


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def _flag(name: str, default: str = "false") -> bool:
    return _env(name, default).lower() in ("1", "true", "yes", "on")


def MOCK_MODE() -> bool:
    return _flag("MOCK_MODE", "true")


def _tier_config(prefix: str, default_model: str) -> Dict[str, str]:
    return {
        "provider": _env(f"{prefix}_MODEL_PROVIDER", "openai-compatible"),
        "base_url": _env(f"{prefix}_MODEL_BASE_URL", "http://127.0.0.1:11434/v1"),
        "api_key": _env(f"{prefix}_MODEL_API_KEY", "ollama"),
        "model": _env(f"{prefix}_MODEL_NAME", default_model),
    }


TIER_CONFIG = {
    "cheap": _tier_config("CHEAP", "llama3.2"),
    "eu": _tier_config("EU", "llama3.1"),
    "frontier": _tier_config("FRONTIER", "llama3.1"),
}

FRONTIER_EU_APPROVED = _flag("FRONTIER_EU_APPROVED", "false")

# rough cost per 1k tokens (usd) — indicative only
EST_COST_PER_1K = {"cheap": 0.00015, "eu": 0.0015, "frontier": 0.015}


def _estimate_tokens(text: str) -> int:
    return max(1, round(len(text) / 4))


def select_tier(
    data_classification: str,
    task_complexity: str,
    want_frontier: bool = False,
) -> str:
    """Pick a tier respecting the hard privacy rule.

    - confidential -> never cheap. Use eu. frontier only if FRONTIER_EU_APPROVED.
    - public -> cheap unless complexity demands frontier.
    """
    if data_classification == "confidential":
        if want_frontier and task_complexity == "hard" and FRONTIER_EU_APPROVED:
            return "frontier"
        return "eu"
    # public
    if task_complexity == "hard" and want_frontier:
        return "frontier"
    return "cheap"


def route_llm(
    prompt: str,
    data_classification: str = "public",
    task_complexity: str = "simple",
    agent_name: str = "system",
    deal_id: Optional[int] = None,
    mock_hint: Optional[str] = None,
) -> Dict[str, Any]:
    """Route a prompt to the right model tier.

    mock_hint: optional deterministic answer used only in MOCK_MODE (e.g. the
    chat endpoint passes an answer grounded in local deal/document data).

    Returns a dict with: tier, model, answer, latency_ms, est_tokens,
    est_cost_usd, policy_fallback, mock_mode.
    """
    start = time.time()

    # --- hard privacy rule ------------------------------------------------- #
    wanted_frontier = task_complexity == "hard"
    tier = select_tier(data_classification, task_complexity, want_frontier=wanted_frontier)
    policy_fallback = False
    if (
        data_classification == "confidential"
        and wanted_frontier
        and not FRONTIER_EU_APPROVED
    ):
        # frontier requested but not EU-approved -> fall back to eu and flag it
        tier = "eu"
        policy_fallback = True

    cfg = TIER_CONFIG[tier]
    est_tokens = _estimate_tokens(prompt)
    est_cost = round(est_tokens / 1000.0 * EST_COST_PER_1K[tier], 6)

    # --- mock mode: deterministic synthetic answer ------------------------ #
    if MOCK_MODE():
        answer = _mock_answer(prompt, data_classification, agent_name, mock_hint)
        latency_ms = int((time.time() - start) * 1000) or 1
        result = {
            "tier": tier,
            "model": cfg["model"],
            "answer": answer,
            "latency_ms": latency_ms,
            "est_tokens": est_tokens,
            "est_cost_usd": est_cost,
            "policy_fallback": policy_fallback,
            "mock_mode": True,
        }
        _log_call(result, prompt, data_classification, agent_name, deal_id)
        return result

    # --- live mode: real OpenAI-compatible HTTP call ---------------------- #
    # A failed call is an ERROR. Never silently replace it with synthetic
    # findings: the caller (agent run or chat) must surface the failure.
    try:
        answer = _call_openai_compatible(cfg, prompt)
    except Exception as exc:
        audit_log(
            actor=agent_name,
            action="llm_error",
            deal_id=deal_id,
            sensitivity=data_classification,
            model_tier=tier,
            details={
                "model": cfg["model"],
                "error": str(exc)[:300],
                "policy_fallback": policy_fallback,
            },
        )
        raise RuntimeError(
            f"Model call failed on the '{tier}' tier ({cfg['model']}): {exc}"
        ) from exc

    latency_ms = int((time.time() - start) * 1000) or 1
    result = {
        "tier": tier,
        "model": cfg["model"],
        "answer": answer,
        "latency_ms": latency_ms,
        "est_tokens": est_tokens,
        "est_cost_usd": est_cost,
        "policy_fallback": policy_fallback,
        "mock_mode": False,
    }
    _log_call(result, prompt, data_classification, agent_name, deal_id)
    return result


def _call_openai_compatible(cfg: Dict[str, str], prompt: str) -> str:
    import requests  # type: ignore

    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }
    body = {
        "model": cfg["model"],
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a private-equity operating system assistant. "
                    "Answer in English, be concise and professional."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 700,
    }
    resp = requests.post(url, headers=headers, data=json.dumps(body), timeout=60)
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def _mock_answer(
    prompt: str,
    data_classification: str,
    agent_name: str,
    mock_hint: Optional[str] = None,
) -> str:
    """Deterministic synthetic answer. Structured agents get valid JSON so the
    rest of the pipeline (scoring, DD, IC, red-team) behaves like live mode."""
    if mock_hint:
        return mock_hint
    if agent_name == "sourcing":
        digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        score = 68 + int(digest[:4], 16) % 25  # 68..92, stable per prompt
        return json.dumps(
            {
                "score": score,
                "thesis_fit": "Solid regional player with recurring revenue.",
                "stage": "sourced",
            }
        )
    if agent_name == "dd":
        return json.dumps(
            {
                "revenue_concentration": "Top-5 customers ~40% of revenue; largest account up for renewal within 12 months [see data room].",
                "add_backs": ["One-off legal fees", "Owner salary normalisation"],
                "ebitda_bridge": "Reported EBITDA adjusts upward after non-recurring add-backs; verify supporting evidence.",
                "working_capital_flags": "Receivables days rising; inventory build-up ahead of a delayed product launch.",
                "missing_docs": ["Top-3 customer contracts", "Fixed-asset register"],
                "overall_assessment": "QoE acceptable subject to standard diligence conditions.",
            }
        )
    if agent_name == "ic":
        deal = re.search(r"deal (\d+) \('([^']+)'\)", prompt)
        company = deal.group(2) if deal else "The target"
        ebitda = re.search(r"EBITDA: ([^\n]+?) EUR", prompt)
        ebitda_txt = "n/a"
        if ebitda:
            try:
                ebitda_txt = f"€{float(ebitda.group(1)):,.0f}"
            except ValueError:
                ebitda_txt = ebitda.group(1)
        # Ground the mock memo in the citations the agent actually retrieved.
        cites = list(dict.fromkeys(re.findall(r"\[([^\[\]#\n]+#\d+)\]", prompt)))
        if cites:
            shown = ", ".join(f"[{c}]" for c in cites[:3])
            qoe_line = (
                f"Reported EBITDA of {ebitda_txt}; QoE findings attached. "
                f"Data room reviewed: {len(cites)} cited passage{'s' if len(cites) != 1 else ''} ({shown})."
            )
            summary = (
                f"{company} is a profitable Belgian SME with a clear buy-and-build angle, "
                f"supported by the data room ({cites[0]})."
            )
        else:
            qoe_line = (
                f"Reported EBITDA of {ebitda_txt}; QoE findings attached. "
                f"No data-room documents were available to cite."
            )
            summary = f"{company} is a profitable Belgian SME with a clear buy-and-build angle."
        return json.dumps(
            {
                "summary": summary,
                "market_and_thesis": "Fragmented regional market; consolidation and professionalisation upside.",
                "financials_qoe": qoe_line,
                "valuation": "Indicative 6-8x EV/EBITDA; confirm with the management case.",
                "risks": ["Customer concentration", "Key-person dependency"],
                "open_questions": ["Working-capital normalisation", "Management incentive plan"],
            }
        )
    if agent_name == "ic-redteam":
        cites = list(dict.fromkeys(re.findall(r"\[([^\[\]#\n]+#\d+)\]", prompt)))
        if cites:
            critique = (
                "The memo leans optimistic: customer concentration and key-person risk need harder "
                f"evidence beyond the cited passages ({', '.join(f'[{c}]' for c in cites[:2])})."
            )
        else:
            critique = (
                "The memo leans optimistic: customer concentration and key-person risk need harder "
                "evidence; no data-room citations support it yet."
            )
        return json.dumps(
            {
                "critique": critique,
                "dealbreakers": [],
                "missing_data": ["Signed top-3 customer contracts", "Audited FY accounts"],
                "recommendation": "conditional",
            }
        )
    if agent_name == "ops":
        return (
            "[MOCK] Ops KPI check completed. EBITDA variance below -15% of budget "
            "is flagged for board review."
        )
    return f"[MOCK] {agent_name} processed the request ({data_classification})."


def _log_call(
    result: Dict[str, Any],
    prompt: str,
    data_classification: str,
    agent_name: str,
    deal_id: Optional[int],
) -> None:
    audit_log(
        actor=agent_name,
        action="llm_call",
        deal_id=deal_id,
        sensitivity=data_classification,
        model_tier=result["tier"],
        details={
            "model": result["model"],
            "latency_ms": result["latency_ms"],
            "est_tokens": result["est_tokens"],
            "est_cost_usd": result["est_cost_usd"],
            "policy_fallback": result["policy_fallback"],
            "mock_mode": result["mock_mode"],
            "prompt_preview": prompt[:200],
        },
    )
