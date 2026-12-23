"""In-memory event journal: deliberately no HTTP client or real recipients."""

LABELS = {"qty": "数量", "use": "用途", "industry": "行业"}


def summary(state):
    need = state.get("need", {})
    parts = [state.get("item", "客户请求人工协助")]
    for key, label in LABELS.items():
        if key in need:
            suffix = state.get("unit", "") if key == "qty" and need[key].isdigit() else ""
            parts.append(label + " " + need[key] + suffix)
    return " · ".join(parts)


def payload(state):
    p = state["profile"]
    emails = p.get("emails", [])
    return {
        "product": state["product"],
        "desk": state["desk"],
        "company": p["company"],
        "name": p["name"],
        "phone": p.get("phone", ""),
        "email": emails[0] if emails else "",
        "need": dict(state["need"]),
    }


def deliver(plan, failure=""):
    state = plan["state"]
    events = []
    if plan["path"] == "handoff":
        if plan["channel"] != "enterprise" or state.get("group"):
            return [], "existing_group"
        ok = failure != "group"
        events.append(
            {
                "target": "group",
                "kind": "handoff",
                "status": "ok" if ok else "failed",
                "summary": summary(state),
                "priority": "urgent" if plan["urgent"] else "normal",
            }
        )
        if ok:
            state["group"] = True
        return events, "connected" if ok else "group_failed"
    if plan["path"] != "lead":
        return [], plan["action"]
    if plan["action"] != "retry":
        record = payload(state)
        old = state.get("last")
        if old == record:
            return [], "unchanged"
        if old is None or old["product"] != record["product"]:
            kind, note = "create", summary(state)
        else:
            kind = "update"
            diff = [
                LABELS[k] + "改为 " + v
                for k, v in record["need"].items()
                if old["need"].get(k) != v
            ]
            if any(old[k] != record[k] for k in ("phone", "email", "name", "company")):
                diff.append("联系信息已更新")
            note = " · ".join(diff) or "需求调整"
        state["revision"] = state.get("revision", 0) + 1
        state["pending"] = {
            "record": record,
            "kind": kind,
            "note": note,
            "targets": ["crm", "wecom"],
        }
    job = state["pending"]
    for target in list(job["targets"]):
        event = {
            "target": target,
            "kind": job["kind"],
            "key": str(state["revision"]) + "/" + target,
            "status": "failed" if failure == target else "ok",
        }
        if target == "crm":
            event["payload"] = job["record"]
        else:
            event.update(
                summary=job["note"],
                history=state.get("history", [])[:3],
                desk=job["record"]["desk"],
            )
        events.append(event)
        if event["status"] == "ok":
            job["targets"].remove(target)
    if job["targets"]:
        return events, "partial"
    state["last"] = job["record"]
    state["history"] = [job["note"]] + state.get("history", [])[:2]
    del state["pending"]
    return events, "created" if job["kind"] == "create" else "updated"
