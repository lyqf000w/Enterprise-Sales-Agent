"""Build the standalone HTML viewer and Markdown report using executed synthetic fixtures."""

import json
from pathlib import Path
from tests.replay import replay

ROOT = Path(__file__).resolve().parents[1]


def build():
    results = replay()
    count = len(results)
    turns = sum(len(c["steps"]) for c in results)
    normal = [c for c in results if not any(x["failure"] for x in c["steps"])]
    passed = sum(c["passed"] for c in results)
    template, style, js = [
        (ROOT / "tools" / p).read_text(encoding="utf-8")
        for p in ("view.html.in", "view.css", "view.js")
    ]
    payload = json.dumps(results, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    page = (
        template.replace("/*__THEME__*/", style)
        .replace("/*__CLIENT__*/", js)
        .replace("__REPLAYS__", payload)
    )
    (ROOT / "demo/index.html").write_text(page, encoding="utf8", newline="\n")
    report = [
        "# 本地回归记录",
        "",
        f"合成文本场景 **{passed} / {count}** 组通过，共 {turns} 轮。每组从空会话开始。",
        "逐轮校验回复必要内容、禁止出现的内容、状态字段、事件目标及其返回结果。未配置的字段不参与业务断言。",
        "",
        f"不含故障注入的 {len(normal)} 组、{sum(len(c['steps']) for c in normal)} 轮另可通过 "
        "\x60python -m unittest tests.test_dsl\x60 对照本地 YAML 代码节点。"
        "回放页只显示 Python 离线引擎的实际输出。",
        "没有连接线上工作流、模型、知识库、销售系统或消息渠道。不能据此推断线上准确率或时延。",
        "",
        "下载仓库后打开 [回放页](../demo/index.html) 查看每轮原文、变量和事件。",
        "",
        "| 编号 | 角色与场景 | 版本 | 轮数 | 结论 |",
        "|---|---|---|---:|---|",
    ]
    for c in results:
        status = "通过" if c["passed"] else "失败"
        report.append(
            f"| {c['id']} | {c['role']} · {c['title']} | {c['channel']} | {len(c['steps'])} | {status} |"
        )
    report += ["", "## 示例记录", ""]
    for c in results[:2]:
        report.extend(["### " + c["title"], "", c["goal"], ""])
        for i, step in enumerate(c["steps"], 1):
            report.append(f"**第 {i} 轮　{step['query']}**")
            report += [
                "",
                "> " + step["reply"].replace("\n", "\n>\n> "),
                "",
                "动作 \x60"
                + step["result"]
                + "\x60　"
                + " ".join(e["target"] + " (" + e["status"] + ")" for e in step["events"]),
                "",
            ]
    (ROOT / "reports/regression.md").write_text(
        "\n".join(x.rstrip() for x in report), encoding="utf8", newline="\n"
    )
    if count != passed:
        raise SystemExit(1)


if __name__ == "__main__":
    build()
