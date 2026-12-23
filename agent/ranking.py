"""Optional loopback-only retrieval adapters. No environment or proxy inheritance."""

from http.client import HTTPConnection, HTTPException
import json
from pathlib import Path
import re

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
ERRORS = (
    ValueError,
    TypeError,
    AttributeError,
    KeyError,
    IndexError,
    OSError,
    HTTPException,
    RecursionError,
)


def post(port, path, payload, token=""):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    client = HTTPConnection("127.0.0.1", port, timeout=8)
    try:
        client.request("POST", path, json.dumps(payload).encode(), headers)
        res = client.getresponse()
        if res.status != 200:
            raise ValueError("local response not OK")
        data = res.read(256001)
        if len(data) > 256000:
            raise ValueError("oversized response")
        return json.loads(data)
    finally:
        client.close()


def select(model, port, prompt, text, options):
    body = {
        "model": model,
        "temperature": 0,
        "stream": False,
        "messages": [
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": json.dumps({"query": text, "options": options}, ensure_ascii=False),
            },
        ],
    }
    raw = post(port, "/v1/chat/completions", body)
    result = json.loads(raw["choices"][0]["message"]["content"])
    if isinstance(result, dict) and set(result) == {"id"} and result["id"] in options:
        return result["id"]
    return ""


def skip(text):
    return bool(re.search(r"@|\d{5}|https?://|公司|我叫|姓名|手机|电话|微信", text, re.I))


class Ranker:
    def __init__(self, model, model_port, dataset, rag_port, token, reader):
        self.model, self.model_port, self.reader = model, model_port, reader
        self.dataset, self.rag_port, self.token = dataset, rag_port, token
        self.routing_prompt = (PROMPTS / "rank.txt").read_text(encoding="utf-8")
        self.evidence_prompt = (PROMPTS / "evidence.txt").read_text(encoding="utf-8")

    def __call__(self, text, catalog):
        if skip(text) or not (self.model or self.dataset):
            return "", "skipped"
        docs = {d["id"]: d["intro"] for d in catalog if d["id"] != "PARTNER"}
        try:
            if self.dataset:
                raw = post(
                    self.rag_port,
                    "/api/v1/retrieval",
                    {"question": text, "dataset_ids": [self.dataset], "page_size": 4},
                    self.token,
                )
                if raw["code"] != 0:
                    return "", "rag_error"
                hits = []
                for row in raw["data"]["chunks"]:
                    tags = re.findall(r"\[CAT:([A-Z0-9]+)\]", row["content"])
                    if len(tags) == 1 and tags[0] in docs and float(row["similarity"]) >= 0.55:
                        hits.append(tags[0])
                docs = {key: docs[key] for key in hits}
                if not docs:
                    return "", "rag_empty"
                if not self.model:
                    return (next(iter(docs)), "ragflow") if len(docs) == 1 else ("", "ambiguous")
            key = select(self.model, self.model_port, self.routing_prompt, text, docs)
            if key:
                return key, "ragflow+model" if self.dataset else "model"
            return "", "no_match"
        except ERRORS:
            return "", "fallback"

    def evidence(self, text, doc):
        if not self.reader or skip(text):
            return "", ""
        options = {doc["id"] + "." + str(i): answer for i, (_, answer) in enumerate(doc["faq"], 1)}
        try:
            key = select(self.reader, self.model_port, self.evidence_prompt, text, options)
            return key, options.get(key, "")
        except ERRORS:
            return "", ""


def make_ranker(model="", model_port=11434, dataset="", rag_port=9380, token="", reader=""):
    if not (model or dataset or reader):
        return None
    return Ranker(model, model_port, dataset, rag_port, token, reader)
