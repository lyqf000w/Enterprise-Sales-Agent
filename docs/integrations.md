# 本地接口与可选检索

## 浏览器如何调用测试台

`python run.py --web` 默认仅监听 `127.0.0.1:8765`。端口被占用可加 `--port 8877`。页面仅允许同源的本机接口，使用终端显示的地址。默认不会调用外部模型。

| 请求 | 用途 |
| --- | --- |
| GET / | 返回自带合成回放记录的页面 |
| GET /api/health | 返回 offline 或 loopback 及 simulated 投递模式 |
| POST /api/chat | 运行本轮，返回文本、状态、动作、模拟事件和会话编号 |

请求体为 JSON。首轮省略 session，以后带回上轮 session。单条消息限 600 字符。换渠道须开启新会话。下面的代码可在启动服务后从第二个终端中的 Python 解释器运行。

```python
from http.client import HTTPConnection
import json

sid = ""
for i, query in enumerate(["采购青屿 X4 两台", "竹舟测试有限公司 林安 team@example.invalid", "重试"]):
    body = {"query": query, "session": sid, "channel": "enterprise",
            "failure": "crm" if i == 1 else "", "request_id": f"demo_{i}"}
    conn = HTTPConnection("127.0.0.1", 8765, timeout=5)
    conn.request("POST", "/api/chat", json.dumps(body), {"Content-Type": "application/json"})
    r = json.loads(conn.getresponse().read())
    sid = r["session"]
    print(r["result"], [(e["target"], e["status"]) for e in r["events"]])
    conn.close()
```

| 字段 | 约定 |
| --- | --- |
| channel | enterprise、h5、lite |
| failure | 仅本轮有效。空、crm、wecom、group |
| request_id | 可选。在同一会话中重复上一次的同编号同请求体，返回上次响应。编号冲突返回 409 |
| session | 内存会话，最多保留 64 个，进程关闭即丢失。已过期会话返回 409 |
| result | 已执行分支的结果。HTTP 成功只说明拿到了响应 |
| evidence | 目录标识和条目序号，0 为介绍，1 起为 FAQ 顺序 |
| events | 本轮模拟业务事件。空数组表示无投递 |
| state | 供本地调试查看的状态快照，包含本轮模拟资料 |

## 模拟事件的字段映射

| 来源 | CRM 事件 | 企微事件 / 交接 |
| --- | --- | --- |
| profile.company、name | company、name | 在本地观察栏展示，模拟通知仅展示摘要 |
| profile.phone、emails | phone、首个 email | 无号码外发 |
| product、desk | 产品编号、演示组 | 企微附带演示组 |
| need | 数量、用途、行业 | 首次为摘要，变更只描述差异，history 携带最近三条历史 |
| revision | 每个目标有独立 key | 同一会话同一版本补发沿用编号 |
| group | 不创建 CRM 事件 | 模拟群以最新需求为摘要，含普通或紧急标记 |

`failure` 控制模拟结果，所有回执由 [内存模拟器](../agent/delivery.py) 产生。未实现对外发送。该机制仅覆盖顺序执行和明确失败。真实服务需为租户、会话、版本与目标建立持久化事件标识，单独处理并发、超时未知及回查等问题。

## 可选的本地模型

仅 Python 测试台支持可选模型。先在本机准备兼容 Chat Completions 的推理服务，以下示例使用虚构的本地模型别名，请改为本机实际模型名。两个角色也可使用同一个模型。

```bash
python run.py --web --model local-router --reader local-reader --model-port 11434
```

1. 产品明确时走本地目录。没有明确对象、没有历史产品且符合输入过滤条件时，`--model` 用 [产品选择提示词](../prompts/rank.txt) 返回一个目录编号。
2. 未找到直接答案的知识问题可让 `--reader` 在该产品内部用 [证据选择提示词](../prompts/evidence.txt) 选择一条 FAQ。可以试问“青屿 X4 不连公网也能运行吗？”。
3. 两个角色只可返回一个 id。模型的自由文本不进入客户回复、联系方式或推送决定。非 JSON、额外字段、超范围编号、接口失败将退回目录逻辑。有效编号仍有选错可能。
4. 适配器调用本机服务的 `POST /v1/chat/completions`，请求超时设置为 8 秒，不读取通用环境凭据。识别出的联系资料和人工请求不参与模型排序。过滤规则不能识别全部隐私信息，请始终使用合成输入。

## 可选的本地 RAGFlow

1. 在独立测试库导入 [ragflow.csv](../knowledge/ragflow.csv)。每行一条，保留形如 `[CAT:EDGE4]` 的标识。切分后复核每个片段只包含一个标识。
2. 使用独立测试库 ID 和测试专用密钥，运行以下命令。没有测试服务可以直接跳过。

```bash
python run.py --trace --dataset demo-dataset --rag-port 9380
```

3. 按终端提示输入密钥，程序不写入文件。只请求本机 `POST /api/v1/retrieval`，并期望返回 `code=0`、`data.chunks`，片段含 content 和 similarity。接入前需按部署版本核对 [RAGFlow 接口文档](https://ragflow.io/docs/dev/http_api_reference)。
4. 演示阈值为 0.55，最多请求 4 条候选。只认目录内标识。多个候选且未配模型时拒绝任意挑选。检索片段不会原样展示，产品事实始终从受控目录读取。伙伴申请不参与候选排序。

适配器通过合成响应测试，未连接实际推理服务或 RAGFlow。任何本机推理服务和检索服务都可能有自己的日志与数据流向，启用前请核对本机配置。
