"""Run a single turn. All persistent data belongs to the caller."""

from copy import deepcopy
import json
from pathlib import Path

from .understand import analyze
from .search import lookup
from .policy import decide
from .delivery import deliver
from .wording import render

ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / "knowledge/catalog.json").read_text(encoding="utf-8"))
CHANNELS = ("enterprise", "h5", "lite")


def turn(query, state=None, channel="enterprise", failure="", ranker=None):
    if channel not in CHANNELS or failure not in ("", "crm", "wecom", "group"):
        raise ValueError("unknown channel or simulation mode")
    state = deepcopy(state or {})
    if state.get("channel", channel) != channel:
        raise ValueError("start a new session to switch channels")
    facts = analyze(query)
    hit = lookup(facts, state, CATALOG)
    ranking = "catalog"
    can_match = (
        ranker
        and not state.get("blocked")
        and not state.get("pending")
        and not any(
            facts[k]
            for k in (
                "denied",
                "human",
                "ack",
                "greeting",
                "reset",
                "decline",
                "support",
                "privacy",
                "bare_name",
            )
        )
        and not any(facts["contact"].values())
    )
    if can_match and not hit.get("id") and not hit.get("choices") and not state.get("product"):
        hint, ranking = ranker(facts["text"], CATALOG)
        if hint:
            hit = lookup(facts, state, CATALOG, hint)
    if (
        can_match
        and hit.get("id")
        and facts["inquiry"]
        and not facts["buy"]
        and not hit.get("evidence")
        and (channel != "h5" or hit.get("h5"))
    ):
        doc = next(d for d in CATALOG if d["id"] == hit["id"])
        key, answer = ranker.evidence(facts["text"], doc)
        if key:
            hit.update(evidence=key, answer=answer)
            ranking += "+reader"
    plan = decide(state, facts, hit, channel)
    state["channel"] = channel
    events, result = deliver(plan, failure)
    return {
        "reply": render(plan, result),
        "action": plan["action"],
        "path": plan["path"],
        "result": result,
        "evidence": plan["evidence"],
        "state": state,
        "events": events,
        "ranking": ranking,
    }
