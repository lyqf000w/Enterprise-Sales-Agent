"""Check only this project's own generated files. No evaluation of customer DSL."""

import json
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

from agent.runtime import turn, CHANNELS
from tests.replay import SUITE

ROOT = Path(__file__).resolve().parents[1]


def load(channel):
    from tools.build import application

    doc = yaml.safe_load((ROOT / f"workflows/{channel}-agent.yml").read_text(encoding="utf8"))
    if doc != application(channel):
        raise AssertionError("DSL drift: review local sources and regenerate")
    return doc["workflow"]["graph"]


def local_graph(g, query, memory):
    nodes = {node["id"]: node["data"] for node in g["nodes"]}
    values = {("sys", "query"): query, ("conversation", "session_state"): memory}

    def read(selector):
        return values[tuple(selector)]

    node_id, events = "100", []
    for _ in range(len(nodes)):
        d = nodes[node_id]
        kind = d["type"]
        handle = "source"
        if kind == "code":
            args = {v["variable"]: read(v["value_selector"]) for v in d["variables"]}
            sandbox = {}
            exec(d["code"], sandbox)
            outputs = sandbox["main"](**args)
            assert set(outputs) == set(d["outputs"])
            assert all(isinstance(s, str) for s in outputs.values())
            values.update({(node_id, k): v for k, v in outputs.items()})
            if "events" in outputs:
                events = json.loads(outputs["events"])
        elif kind == "if-else":
            handle = "false"
            for case in d["cases"]:
                (cond,) = case["conditions"]
                assert cond["comparison_operator"] == "is"
                if read(cond["variable_selector"]) == cond["value"]:
                    handle = case["case_id"]
                    break
        elif kind == "variable-aggregator":
            (selected,) = [read(s) for s in d["variables"] if tuple(s) in values]
            values[(node_id, "output")] = selected
        elif kind == "assigner":
            (item,) = d["items"]
            assert item["operation"] == "over-write"
            values[tuple(item["variable_selector"])] = read(item["value"])
        elif kind == "answer":
            return {
                "reply": read(d["answer"][3:-3].split(".")),
                "state": json.loads(read(["conversation", "session_state"])),
                "events": events,
                "result": read(["170", "result"]),
                "evidence": read(["170", "evidence"]),
            }
        elif kind != "start":
            raise AssertionError(kind)
        (node_id,) = [
            e["target"]
            for e in g["edges"]
            if e["source"] == node_id and e["sourceHandle"] == handle
        ]
    raise AssertionError("no terminal")


@unittest.skipIf(yaml is None, "install requirements-dev.txt for DSL verification")
class Chatflows(unittest.TestCase):
    def test_structure_and_rebuild(self):
        for channel in CHANNELS:
            g = load(channel)
            nodes = {n["id"]: n for n in g["nodes"]}
            self.assertEqual(len(nodes), len(g["nodes"]))
            self.assertEqual(len(set(e["id"] for e in g["edges"])), len(g["edges"]))
            reachable = {"100"}
            for k, node in nodes.items():
                self.assertIn(k, reachable)
                data = node["data"]
                handles = {"source"} if data["type"] != "answer" else set()
                if data["type"] == "if-else":
                    handles = {"false"} | {c["case_id"] for c in data["cases"]}
                edges = [e for e in g["edges"] if e["source"] == k]
                self.assertCountEqual([e["sourceHandle"] for e in edges], handles)
                for e in edges:
                    target = nodes[e["target"]]
                    self.assertLess(node["position"]["x"] + node["width"], target["position"]["x"])
                    self.assertEqual(e["data"]["targetType"], target["data"]["type"])
                    reachable.add(e["target"])
            self.assertEqual(set(nodes), reachable)

    def test_ordinary_turn_parity(self):
        graphs = {k: load(k) for k in CHANNELS}
        cases = turns = 0
        for c in SUITE["cases"]:
            if any(t.get("failure") for t in c["dialogue"]):
                continue  # one-shot failure injection is local only
            state = {}
            channel = c["channel"]
            cases += 1
            for step in c["dialogue"]:
                expected = turn(step["text"], state, channel)
                actual = local_graph(graphs[channel], step["text"], json.dumps(state))
                self.assertEqual(actual, {k: expected[k] for k in actual}, (c["id"], step["text"]))
                state = actual["state"]
                turns += 1
        print(f"DSL replay: {cases} scenarios / {turns} turns (local execution only)")
