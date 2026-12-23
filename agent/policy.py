"""One writer for conversation progress. Transport and replies cannot re-plan."""


def merge_profile(profile, fields):
    if fields["personal"]:
        profile["company"] = "个人采购"
    for key in ("company", "name", "phone", "kind"):
        if fields[key]:
            profile[key] = fields[key]
    if profile.get("company"):
        profile.pop("candidate", None)
    elif fields["candidate"]:
        profile["candidate"] = fields["candidate"]
    if fields["emails"]:
        profile["emails"] = list(dict.fromkeys(profile.get("emails", []) + fields["emails"]))[:4]


def decide(state, f, hit, channel):
    """state belongs to this turn. Return a single action, never multiple follow-ups."""
    if f["reset"]:
        state.clear()
    state["turn"] = state.get("turn", 0) + 1
    q = f["text"]
    plan = {
        "channel": channel,
        "state": state,
        "action": "",
        "path": "reply",
        "answer": "",
        "evidence": "",
        "quote": False,
        "missing": [],
        "wechat": False,
    }

    def choose(action, path="reply"):
        plan.update(action=action, path=path)
        return plan

    if f["reset"]:
        return choose("reset")
    if not q:
        return choose("empty")
    if f["decline"]:
        state["paused"] = True
        state.pop("profile", None)
        state.pop("confirming", None)
        state.pop("pending", None)
        state.pop("last", None)
        state.pop("last_candidate", None)
        return choose("decline")
    if f["denied"] or (state.get("blocked") and f["bypass"] and not hit.get("direct")):
        state["blocked"] = True
        return choose("restricted")
    if f["privacy"]:
        return choose("privacy")
    if f["human"]:
        if channel == "lite":
            return choose("read_only")
        if channel == "h5":
            return choose("contact")
        if state.get("group"):
            return choose("existing_group")
        plan["urgent"] = f["urgent"]
        return choose("handoff", "handoff")
    if f["greeting"]:
        return choose("greet")
    if channel == "h5" and hit.get("h5") is False:
        return choose("scope")
    if f["support"]:
        return choose("support")
    if f["resume"]:
        state.pop("paused", None)
    if f["retry"] and channel != "lite":
        return choose("retry", "lead") if state.get("pending") else choose("no_pending")
    if state.get("pending") and not f["ack"]:
        return choose("pending_change")
    if hit.get("direct") or hit.get("choices"):
        state.pop("blocked", None)
    if state.get("blocked") and not f["ack"]:
        return choose("restricted")
    if channel == "h5" and not hit.get("id") and not hit.get("choices") and not f["ack"]:
        return choose("scope")
    if hit.get("choices"):
        if hit.get("compare"):
            plan["evidence"] = "COMPUTE.1"
        plan["choices"] = hit["choices"]
        return choose("compare" if hit.get("compare") else "clarify")
    if channel == "lite":
        if hit["id"]:
            state["product"] = hit["id"]
            plan["answer"], plan["evidence"] = hit["answer"], hit["evidence"]
        plan["quote"] = f["ask_price"]
        return choose("knowledge" if plan["answer"] or plan["quote"] else "read_only")
    if hit.get("direct") and hit["id"] != state.get("product"):
        refining = state.get("product") == "COMPUTE" and hit["id"] in ("EDGE4", "EDGE8")
        if not refining:
            for k in (
                "need",
                "asked",
                "buying",
                "profile",
                "confirming",
                "last_candidate",
                "email_ok",
            ):
                state.pop(k, None)
        state.update(
            product=hit["id"],
            item=hit["name"],
            route=hit["route"],
            desk=hit["desk"],
            unit=hit["unit"],
        )
    if not hit["id"] and (f["unknown"] or f["buy"]) and not state.get("product"):
        if f["ask_price"] and not f["unknown"]:
            plan["quote"] = True
            return choose("which")
        state.update(product="OTHER", item="待核实业务", route="review", desk="演示组 R", unit="项")
    if not state.get("product"):
        return choose("ack" if f["ack"] else "which")
    if hit["id"]:
        plan["answer"], plan["evidence"] = hit["answer"], hit["evidence"]
    plan["quote"] = f["ask_price"]
    if state.get("paused"):
        return choose("knowledge" if plan["answer"] or plan["quote"] else "paused")
    need = state.setdefault("need", {})
    asked = state.setdefault("asked", [])
    p = state.setdefault("profile", {})
    for key in ("qty", "use", "industry"):
        if f[key]:
            need[key] = f[key]
    if f["phone_refused"]:
        state["email_ok"] = True
    if state.get("confirming") and (f["yes"] or f["no"] or f["contact"]["company"]):
        if f["yes"] and p.get("candidate"):
            p["company"] = p["candidate"]
        state.pop("confirming", None)
        p.pop("candidate", None)
    elif f["ack"]:
        return choose("ack")
    if (
        f["bare_name"]
        and state.get("buying")
        and not p.get("name")
        and not hit.get("direct")
        and not (f["use"] or f["industry"] or f["skip"])
    ):
        p["name"] = f["bare_name"]
    merge_profile(p, f["contact"])
    plan["wechat"] = f["wechat"] and not p.get("phone") and not p.get("emails")
    if f["buy"] or f["qty"] or f["partner"] or state.get("product") == "OTHER":
        state["buying"] = True
    if not state.get("buying"):
        return choose("knowledge" if plan["answer"] else "which")
    if f["inquiry"] and not f["buy"] and not f["qty"] and plan["answer"]:
        return choose("knowledge")
    if f["skip"] and asked and asked[-1] not in need:
        need[asked[-1]] = "待定"
    specific = state["product"] in ("EDGE4", "EDGE8", "DESK", "NET")
    if state["route"] in ("partner", "review", "platform", "cloud"):
        questions = ["use"]
    elif specific:
        questions = ["qty"]
    else:
        questions = ["use", "qty"]
    for key in questions:
        if key not in need and key not in asked:
            asked.append(key)
            return choose("ask_" + key)
    if (
        not p.get("company")
        and p.get("candidate")
        and p["candidate"] != state.get("last_candidate")
    ):
        state["last_candidate"] = p["candidate"]
        state["confirming"] = True
        return choose("confirm_company")
    if not p.get("company"):
        plan["missing"].append("company")
    if not p.get("name"):
        plan["missing"].append("name")
    if not (p.get("phone") or p.get("emails")):
        plan["missing"].append("email" if state.get("email_ok") else "phone")
    if plan["missing"]:
        if state.get("confirming") and plan["missing"] == ["company"]:
            return choose("waiting")
        return choose("collect")
    return choose("submit", "lead")
