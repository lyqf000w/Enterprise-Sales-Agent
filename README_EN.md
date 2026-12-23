# Enterprise Sales Agent · Sales Lab

[简体中文](README.md) · [Architecture](docs/design.md) · [Regression report](reports/regression.md)

Sales Lab is a local, Chinese-language B2B presales simulator. Follow a buyer who changes an order from two servers to four, then asks for a human. Inspect each turn to see what was remembered, whether the two delivery targets received the update, and which facts went into the handoff.

![Local scenario viewer](assets/preview.png)

### Run

Open [demo/index.html](demo/index.html) locally for an offline replay. To try the chat, use Python 3.10+ from this directory.

```bash
python run.py --web
```

Visit [the loopback UI](http://127.0.0.1:8765) and select 自由对话. Try the following messages in sequence.

1. `采购青屿 X4 两台` — request two units.
2. `竹舟测试有限公司 林安 team@example.invalid` — provide a fictional contact.
3. `数量改为四台` — amend the quantity.
4. `请转人工` — simulate a handoff.

For the CLI, run `python run.py --trace`. Send `重置` to reset. Use synthetic data only.

### Design

- A deterministic text recognizer and a small catalog keep the default path offline. Optional loopback adapters can rank products and select evidence using two local model roles and a test RAGFlow dataset.
- A single policy chooses the next action. Receipts control the final wording. A failed target remains pending until an explicit retry.
- Three self-contained [Chatflow templates](docs/workflows.md) expose enterprise, product-only H5 and read-only variants. The local Python harness evaluates the generated nodes. Import and execution on a live Dify instance have not been verified.

### Tests

```bash
python -m pip install -r requirements-dev.txt
python -m tests.replay
python -m unittest discover -v
python tools/audit.py
```

The synthetic suite covers 26 scenarios and 85 turns. The local graph comparison covers 23 scenarios and 74 turns. Fault injection is specific to the local Python runtime. Model and retrieval tests use simulated responses. No real CRM, messaging channel, or external customer account is connected.

The public example was written independently with invented data. Its scope, sizes and test outcomes refer exclusively to this demonstration.
