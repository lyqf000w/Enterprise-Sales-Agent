"""Run the offline assistant with Python 3.10+."""

import argparse
import getpass
import json

from agent.ranking import make_ranker
from agent.runtime import CHANNELS, turn


def main():
    parser = argparse.ArgumentParser(description="本地测试台 · 请只使用虚构资料")
    parser.add_argument("--web", action="store_true", help="启动仅供本机使用的预览页")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--channel", choices=CHANNELS, default="enterprise")
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--model", default="", help="可选，本地模型名")
    parser.add_argument("--reader", default="", help="可选，本地知识证据选择模型")
    parser.add_argument("--model-port", type=int, default=11434)
    parser.add_argument("--dataset", default="", help="可选，本地 RAGFlow 测试库 ID")
    parser.add_argument("--rag-port", type=int, default=9380)
    args = parser.parse_args()
    key = getpass.getpass("独立演示库密钥（仅本进程使用）: ") if args.dataset else ""
    rank = make_ranker(args.model, args.model_port, args.dataset, args.rag_port, key, args.reader)
    if args.web:
        from agent.server import serve

        serve(args.port, rank)
        return
    print("本地演示 · 只用虚构资料 · 重置可清空会话 · /quit 退出")
    state = {}
    while True:
        try:
            q = input("你 > ")
        except (EOFError, KeyboardInterrupt):
            break
        if q == "/quit":
            break
        result = turn(q, state, args.channel, ranker=rank)
        state = result["state"]
        print("助手 >", result["reply"])
        if args.trace:
            print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
