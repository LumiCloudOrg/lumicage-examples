# LumiCage 示例

[English](README.md)

[LumiCage](https://lumicage.com) 的可运行示例。LumiCage 是位于新加坡的 AI agent 沙箱，提供 E2B 的 API：示例使用 E2B 官方 SDK，同一份代码设置两个环境变量即可在 LumiBox 上运行。

```sh
export E2B_DOMAIN=lumicage.dev
export E2B_API_KEY=<LumiCage 密钥>   # console.lumicloud.ai → 沙箱 → API 密钥
```

已在 E2B 上运行的代码无需其他改动。见[从 E2B 迁移](https://lumicage.com/docs/migrate-from-e2b)。设置 `E2B_DOMAIN=lumicloud.dev`（改名 LumiCage 之前的域名）的代码照常可用。

## 示例

| 内容 | Python | JavaScript | 模板 |
|---|---|---|---|
| 运行命令、写文件、开放端口 | [quickstart.py](python/quickstart.py) | [quickstart.mjs](js/quickstart.mjs) | `base` |
| 暂停与恢复，保留内存和进程 | [pause_resume.py](python/pause_resume.py) | | `base` |
| Claude 工具调用 + 代码解释器 | [code_interpreter_claude.py](python/code_interpreter_claude.py) | [code-interpreter-claude.mjs](js/code-interpreter-claude.mjs) | `code-interpreter-v1` |
| OpenAI 函数调用 + 代码解释器 | [code_interpreter_openai.py](python/code_interpreter_openai.py) | | `code-interpreter-v1` |
| 数据分析：Claude 为 CSV 写 pandas 和 matplotlib 代码，图表以 PNG 返回 | [data_analysis.py](python/data_analysis.py) | | `code-interpreter-v1` |
| 在沙箱中运行 Claude Code | [claude_code.py](python/claude_code.py) | | `base` |
| 编码 agent 修复失败的测试，轮次之间暂停沙箱 | [coding_agent.py](python/coding_agent.py) | | `base` |
| 无头 Chromium，Playwright 经 CDP 控制 | [browser_playwright.py](python/browser_playwright.py) | [browser-playwright.mjs](js/browser-playwright.mjs) | `browser` |
| Linux 桌面，用于 computer use | [desktop.py](python/desktop.py) | | `desktop` |
| 并行评测，每个候选一个沙箱 | [parallel_eval.py](python/parallel_eval.py) | [parallel-eval.mjs](js/parallel-eval.mjs) | `base` |

以上模板均为公共模板，所有账户可直接按名称使用。

## 运行

Python 3.10 及以上：

```sh
cd python
pip install -r requirements.txt
python quickstart.py
```

Node.js 24 及以上：

```sh
cd js
npm install
node quickstart.mjs
```

调用模型的示例另需 `ANTHROPIC_API_KEY` 或 `OPENAI_API_KEY`。模型由 `ANTHROPIC_MODEL`（默认 `claude-haiku-5-5`）或 `OPENAI_MODEL`（默认 `gpt-5.5`）指定。

## 测试

`python/test_examples.py` 和 `js/test.mjs` 对 LumiCage 运行每个示例的沙箱部分。模型由返回固定工具调用的替身代替，测试只需 `E2B_DOMAIN` 和 `E2B_API_KEY`。测试每天在 LumiBox 生产环境运行。

```sh
cd python && pytest -v test_examples.py
cd js && npm test
```

## 基准测试

[benchmarks/](benchmarks/README.md)（英文）：[lumicage.com/benchmarks](https://lumicage.com/benchmarks) 背后的工作负载（沙箱启动与恢复时间）及复现方法。

## 说明

- 单一地区：新加坡。价格以美元计，从预付余额按毫秒扣费：[价格](https://lumicage.com/#pricing)。
- LumiCage 由 LUMI CLOUD PTE. LTD.（LumiCloud）提供，与 E2B 公司无关。E2B SDK 依其 Apache-2.0 许可使用。

## 许可

MIT
