"""Catalog-bound retrieval. Source ranking cannot invent an answer."""

import re


def compact(text):
    return re.sub(r"\s+", "", text.lower())


def has_alias(text, alias):
    if alias.isascii():
        return bool(re.search(r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])", text))
    return alias in text


def lookup(facts, state, catalog, hint=""):
    raw = facts["text"].lower()
    text = compact(raw)
    by_id = {item["id"]: item for item in catalog}
    current = state.get("product", "")
    hits = [
        doc["id"]
        for doc in catalog
        if any(
            has_alias(raw if alias.isascii() else text, compact(alias)) for alias in doc["aliases"]
        )
    ]
    if facts["partner"]:
        hits = ["PARTNER"]
    elif len(hits) > 1 and "COMPUTE" in hits:
        hits.remove("COMPUTE")
    if facts["change"] and len(hits) > 1:
        hits = [max(hits, key=lambda k: max(text.rfind(compact(a)) for a in by_id[k]["aliases"]))]
    if len(hits) > 1:
        return {
            "id": "",
            "compare": set(hits) == {"EDGE4", "EDGE8"},
            "choices": hits,
            "h5": all(by_id[k]["h5"] for k in hits),
        }
    if not hits and not current and hint in by_id and hint != "PARTNER":
        hits = [hint]
    key = hits[0] if hits else current
    if key not in by_id:
        return {"id": "", "direct": False}
    doc = by_id[key]
    evidence, excerpt = "", ""
    for i, (terms, answer) in enumerate(doc["faq"], 1):
        if any(compact(term) in text for term in terms):
            evidence, excerpt = key + "." + str(i), answer
            break
    if not excerpt and (hits or facts["inquiry"]) and not facts["ask_price"] and not facts["buy"]:
        if facts["inquiry"] and not re.search(
            "介绍|有没有$|有没有[?。]|能做什么|是什么|有什么|怎么选|适合|区别|推荐", text
        ):
            excerpt = "现有资料没有说明这一点，需要由业务团队核实。"
        else:
            evidence, excerpt = key + ".0", doc["intro"]
    return {
        **{k: doc[k] for k in ("id", "name", "unit", "route", "h5", "desk")},
        "evidence": evidence,
        "answer": excerpt,
        "direct": bool(hits),
    }
