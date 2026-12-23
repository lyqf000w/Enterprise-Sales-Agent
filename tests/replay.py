"""Evaluate explicit turn contracts; emit a safe public replay of these fixtures."""

import json
from pathlib import Path
from agent.runtime import turn

ROOT = Path(__file__).resolve().parents[1]
SUITE = json.loads((ROOT / "tests/suite.json").read_text(encoding="utf8"))


def field(data, key):
    try:
        for name in key.split("."):
            data = data[int(name)] if isinstance(data, list) else data[name]
        return data
    except (IndexError, TypeError, KeyError):
        return None


def check(r, spec):
    errors = []
    if spec["contains"] not in r["reply"] or (
        spec.get("exclude") and spec["exclude"] in r["reply"]
    ):
        errors.append("reply: " + r["reply"])
    if not r["reply"].strip() or "{{#" in r["reply"]:
        errors.append("empty reply or unresolved template")
    for k, expected in {"result": spec["result"], **spec["fields"]}.items():
        actual = field(r, k)
        if actual != expected:
            errors.append(f"{k}: expected {expected!r}, got {actual!r}")
    sent = [e["target"] + ":" + e["status"] for e in r["events"]]
    if sent != spec["targets"]:
        errors.append(f"events: {sent} != {spec['targets']}")
    return errors


def replay():
    results = []
    for c in SUITE["cases"]:
        s = {}
        case = {key: c[key] for key in ("id", "title", "channel", "role", "coverage")}
        case.update(goal=c["checks"][0]["expected"], steps=[], passed=True)
        for i, step in enumerate(c["dialogue"], 1):
            r = turn(step["text"], s, c["channel"], step.get("failure", ""))
            s = r["state"]
            errors = check(r, step["expect"])
            if errors:
                print(c["id"], i, step["text"], errors)
                case["passed"] = False
            case["steps"].append(
                dict(query=step["text"], failure=step.get("failure", ""), errors=errors, **r)
            )
        results.append(case)
    return results


def main():
    results = replay()
    passed = sum(c["passed"] for c in results)
    total = sum(len(c["steps"]) for c in results)
    print(f"{passed}/{len(results)} scenarios passed, {total} turns")
    if passed != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
