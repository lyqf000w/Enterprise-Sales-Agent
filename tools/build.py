"""Build self-contained Dify Chatflow files from the same local modules."""

import csv
import json
from pathlib import Path
import uuid
import yaml

ROOT = Path(__file__).resolve().parents[1]
CHANNELS = {"enterprise": "企业售前", "h5": "青屿专版", "lite": "知识问答"}
CAT = json.loads((ROOT / "knowledge/catalog.json").read_text(encoding="utf-8"))


class Writer(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def multiline(dumper, text):
    return dumper.represent_scalar(
        "tag:yaml.org,2002:str", text, style="|" if "\n" in text else None
    )


Writer.add_representer(str, multiline)


def source(module):
    return (ROOT / "agent" / (module + ".py")).read_text(encoding="utf-8").rstrip() + "\n\n"


def uid(name):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "sales-demo/" + name))


def graph(channel):
    nodes, edges, types = [], [], {}
    cv = ["conversation", "session_state"]

    def node(n, x, title, kind, desc, y=300, **fields):
        pos = {"x": 50 + x * 350, "y": y}
        types[n] = kind
        data = {"title": title, "type": kind, "desc": desc, "selected": False, **fields}
        nodes.append(
            {
                "id": n,
                "type": "custom",
                "data": data,
                "width": 244,
                "height": 186 if kind == "if-else" else 116,
                "position": pos,
                "positionAbsolute": dict(pos),
                "selected": False,
                "sourcePosition": "right",
                "targetPosition": "left",
            }
        )

    def code(n, x, title, desc, body, inputs, outputs, y=300):
        node(
            n,
            x,
            title,
            "code",
            desc,
            y,
            code_language="python3",
            code="import json\n" + body.strip() + "\n",
            variables=[
                {"variable": key, "value_selector": val, "value_type": "string"}
                for key, val in inputs.items()
            ],
            outputs={k: {"type": "string", "children": None} for k in outputs},
        )

    def connect(a, b, handle="source"):
        edges.append(
            {
                "id": f"{a}-{handle}-{b}-target",
                "type": "custom",
                "source": a,
                "target": b,
                "sourceHandle": handle,
                "targetHandle": "target",
                "zIndex": 0,
                "data": {
                    "sourceType": types[a],
                    "targetType": types[b],
                    "isInIteration": False,
                    "isInLoop": False,
                },
            }
        )

    node(
        "100",
        0,
        "入口｜接收咨询",
        "start",
        "仅用于虚构文字样例。输入重置开始新会话。",
        variables=[],
    )
    code(
        "110",
        1,
        "理解｜提取本轮信息",
        "识别产品、数量和意图。此处不修改历史记录。",
        source("understand")
        + """
def main(query: str) -> dict:
    return {"facts": json.dumps(analyze(query), ensure_ascii=False)}
""",
        {"query": ["sys", "query"]},
        ["facts"],
    )
    code(
        "120",
        2,
        "知识｜查询产品目录",
        "优先当前明确型号。未命中时读取会话中的产品。",
        source("search")
        + "CATALOG = "
        + repr(CAT)
        + """
def main(facts: str, memory: str) -> dict:
    hit = lookup(json.loads(facts), json.loads(memory or "{}"), CATALOG)
    return {"hit":json.dumps(hit, ensure_ascii=False)}
""",
        {"facts": ["110", "facts"], "memory": cv},
        ["hit"],
    )
    code(
        "130",
        3,
        "决策｜合并资料并选动作",
        "本轮只产生一个动作。人工和留资分别判断。",
        source("policy")
        + """
def main(facts: str, hit: str, memory: str) -> dict:
    channel = """
        + repr(channel)
        + """
    state = json.loads(memory or "{}")
    p = decide(state, json.loads(facts), json.loads(hit), channel)
    state["channel"] = channel
    return {"path": p["path"], "plan":json.dumps(p, ensure_ascii=False)}
""",
        {"facts": ["110", "facts"], "hit": ["120", "hit"], "memory": cv},
        ["path", "plan"],
    )
    for a, b in (("100", "110"), ("110", "120"), ("120", "130")):
        connect(a, b)
    if channel != "lite":
        paths = [("lead", "150", "线索｜模拟双端登记", 70)]
        if channel == "enterprise":
            paths.append(("handoff", "151", "人工｜模拟建群与交接", 300))
        cases = []
        for path, n, title, y in paths:
            key = "true" if path == "lead" else uid(channel + path)
            cases.append(
                {
                    "case_id": key,
                    "id": key,
                    "logical_operator": "and",
                    "conditions": [
                        {
                            "id": uid(channel + path + "condition"),
                            "comparison_operator": "is",
                            "value": path,
                            "varType": "string",
                            "variable_selector": ["130", "path"],
                        }
                    ],
                }
            )
        node("140", 4, "分流｜是否需要执行动作", "if-else", "未满足执行条件时只回复。", cases=cases)
        connect("130", "140")
        for case, (path, n, title, y) in zip(cases, paths):
            code(
                n,
                5,
                title,
                "只在会话内模拟并输出事件，无外部连接。",
                source("delivery")
                + """
def main(plan: str) -> dict:
    p = json.loads(plan)
    events, result = deliver(p)
    return {"out":json.dumps([p,result], ensure_ascii=False),
            "events":json.dumps(events,ensure_ascii=False)}
""",
                {"plan": ["130", "plan"]},
                ["out", "events"],
                y,
            )
            connect("140", n, case["case_id"])
        code(
            "152",
            5,
            "对话｜保留当前动作",
            "知识问答和补充信息无需执行外部动作。",
            """
def main(plan: str) -> dict:
    p = json.loads(plan)
    return {"out":json.dumps([p,p["action"]],ensure_ascii=False)}
""",
            {"plan": ["130", "plan"]},
            ["out"],
            530,
        )
        connect("140", "152", "false")
        ids = [x[1] for x in paths] + ["152"]
        node(
            "160",
            6,
            "汇合｜选择当前回执",
            "variable-aggregator",
            "仅有一条分支执行。",
            output_type="string",
            variables=[[k, "out"] for k in ids],
            advanced_settings={"group_enabled": False, "groups": []},
        )
        for n in ids:
            connect(n, "160")
        src, field, col, unpack = "160", "output", 7, "p, result = json.loads(data)"
    else:
        src, field, col, unpack = "130", "plan", 4, 'p = json.loads(data)\n    result = p["action"]'
    code(
        "170",
        col,
        "回复｜依据结果组织答复",
        "生成文本与同一轮状态，避免重复追问。",
        source("wording")
        + """
def main(data: str) -> dict:
    """
        + unpack
        + """
    return {"text":render(p,result), "memory":json.dumps(p["state"],ensure_ascii=False),
            "result":result, "evidence":p["evidence"]}
""",
        {"data": [src, field]},
        ["memory", "text", "result", "evidence"],
    )
    connect(src, "170")
    node(
        "180",
        col + 1,
        "记忆｜保存本轮状态",
        "assigner",
        "覆盖当前会话记录。输入重置可以清空。",
        version="2",
        items=[
            {
                "input_type": "variable",
                "operation": "over-write",
                "value": ["170", "memory"],
                "variable_selector": cv,
            }
        ],
    )
    node(
        "190",
        col + 2,
        "出口｜发送答复",
        "answer",
        "只显示对客文本。",
        answer="{{#170.text#}}",
        variables=[],
    )
    connect("170", "180")
    connect("180", "190")
    return {"nodes": nodes, "edges": edges, "viewport": {"x": 20, "y": 60, "zoom": 0.55}}


def application(channel):
    title = CHANNELS[channel]
    features = {
        "opening_statement": "欢迎体验" + title + "。所有资料均为虚构，请勿输入真实联系信息。",
        "suggested_questions": ["青屿 X4 支持离线吗？", "采购两台青屿 X8", "转人工"],
        "file_upload": {
            "enabled": False,
            "image": {
                "enabled": False,
                "number_limits": 3,
                "transfer_methods": ["local_file", "remote_url"],
            },
        },
        "retriever_resource": {"enabled": False},
        "sensitive_word_avoidance": {"enabled": False},
        "speech_to_text": {"enabled": False},
        "text_to_speech": {"enabled": False, "language": "", "voice": ""},
        "suggested_questions_after_answer": {"enabled": False},
    }
    cv = {
        "id": uid(channel + "state"),
        "name": "session_state",
        "description": "会话内需求、联系表单、进度与模拟投递回执",
        "selector": ["conversation", "session_state"],
        "value_type": "string",
        "value": "{}",
    }
    return {
        "app": {
            "description": "合成语料，离线规则，无外部发送。",
            "icon": "🧭",
            "icon_background": "#E1F5F0",
            "mode": "advanced-chat",
            "name": "Sales Lab · " + title,
            "use_icon_as_answer_icon": False,
        },
        "dependencies": [],
        "kind": "app",
        "version": "0.3.0",
        "workflow": {
            "conversation_variables": [cv],
            "environment_variables": [],
            "features": features,
            "graph": graph(channel),
        },
    }


def build():
    for key in CHANNELS:
        app = application(key)
        s = yaml.dump(app, Dumper=Writer, sort_keys=False, allow_unicode=True, width=120)
        (ROOT / "workflows" / (key + "-agent.yml")).write_text(s, encoding="utf-8", newline="\n")
        g = app["workflow"]["graph"]
        print(key, len(g["nodes"]), "nodes", len(g["edges"]), "edges")
    with (ROOT / "knowledge/ragflow.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["content"])
        for item in CAT:
            if item["id"] != "PARTNER":
                writer.writerow(
                    [
                        "[CAT:"
                        + item["id"]
                        + "] "
                        + item["intro"]
                        + " "
                        + " ".join(answer for _, answer in item["faq"])
                    ]
                )


if __name__ == "__main__":
    build()
