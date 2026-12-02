"""The examples' sandbox side, against a real LumiCage (E2B_DOMAIN, E2B_API_KEY). Models are replaced by fakes that
return a fixed tool call, so no model key is needed.

    pytest -v test_examples.py
"""
import asyncio
import csv
import json
from types import SimpleNamespace as NS

import pytest
from e2b import Sandbox
from e2b_code_interpreter import Sandbox as CodeSandbox

import claude_code
import code_interpreter_claude
import code_interpreter_openai
import coding_agent
import data_analysis
import parallel_eval
import browser_playwright

CODE = "import math\nprint(sum(1 for n in range(2, 1000) if all(n % d for d in range(2, math.isqrt(n) + 1))))"


def test_quickstart(capsys):
    import quickstart

    quickstart.main()
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "42" and out[1] == "hello from LumiCage"


def test_pause_resume(capsys):
    import pause_resume

    pause_resume.main()
    out = capsys.readouterr().out
    assert "state before pause" in out and "sleep still running: yes" in out


class FakeClaude:
    """Asks for one run_python call, then answers with what it got back."""

    def __init__(self):
        self.messages = NS(create=self.create)
        self.calls = 0

    def create(self, **kw):
        self.calls += 1
        if self.calls == 1:
            return NS(stop_reason="tool_use", content=[NS(type="tool_use", id="t1", name="run_python", input={"code": CODE})])
        result = kw["messages"][-1]["content"][0]
        assert result["type"] == "tool_result" and result["tool_use_id"] == "t1"
        return NS(stop_reason="end_turn", content=[NS(type="text", text=result["content"].strip())])


class FakeOpenAI:
    def __init__(self):
        self.responses = NS(create=self.create)
        self.calls = 0

    def create(self, **kw):
        self.calls += 1
        if self.calls == 1:
            call = NS(type="function_call", call_id="c1", name="run_python", arguments=json.dumps({"code": CODE}))
            return NS(output=[call], output_text="")
        out = kw["input"][-1]
        assert out["type"] == "function_call_output" and out["call_id"] == "c1"
        return NS(output=[NS(type="message")], output_text=out["output"].strip())


@pytest.fixture(scope="module")
def code_sandbox():
    with CodeSandbox.create(timeout=300) as s:
        yield s


def test_run_python_output_and_errors(code_sandbox):
    assert code_interpreter_claude.run_python(code_sandbox, "x = 41\nprint(x + 1)").strip() == "42"
    assert code_interpreter_claude.run_python(code_sandbox, "x * 2").strip() == "82"  # state is kept
    assert "ZeroDivisionError" in code_interpreter_claude.run_python(code_sandbox, "1 / 0")


def test_claude_tool_loop(code_sandbox):
    assert code_interpreter_claude.ask("how many primes below 1000?", code_sandbox, FakeClaude()) == "168"


def test_openai_tool_loop(code_sandbox):
    assert code_interpreter_openai.ask("how many primes below 1000?", code_sandbox, FakeOpenAI()) == "168"


def test_claude_code_installs():
    with Sandbox.create("base", timeout=600) as s:
        assert "Claude Code" in claude_code.install(s)


def test_parallel_eval(capsys):
    results = asyncio.run(parallel_eval.main())
    assert results == {"correct": True, "off_by_one": False, "crashes": False, "loops_forever": False}


def test_browser(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with Sandbox.create("browser", timeout=300) as s:
        assert browser_playwright.title_of(s, "https://example.com") == "Example Domain"
    assert (tmp_path / "page.png").stat().st_size > 1000


def test_desktop():
    from e2b_desktop import Sandbox as Desktop

    d = Desktop.create(timeout=300)
    try:
        assert d.screenshot()[:8] == b"\x89PNG\r\n\x1a\n"
        d.stream.start()
        assert d.stream.get_url().startswith("https://")
    finally:
        d.kill()


def test_package_managers():
    """npm and pip in the base template install from their registries (whatever the template points them at)."""
    with Sandbox.create("base", timeout=300) as s:
        s.commands.run("cd /tmp && npm install --no-audit --no-fund express", timeout=180)
        s.commands.run("pip install --user six", timeout=180)
        assert s.commands.run("python3 -c 'import six; print(six.__version__)'").stdout.strip()
        assert s.commands.run("node -e \"require('/tmp/node_modules/express'); console.log('ok')\"").stdout.strip() == "ok"


def test_pause_on_timeout_and_metadata():
    """What agent frameworks use (OpenAI Agents SDK, Pydantic AI, Mastra): pause at the timeout instead of ending,
    list by metadata and state, resume with connect."""
    import time
    import uuid
    from e2b import SandboxQuery, SandboxState

    tag = uuid.uuid4().hex[:8]
    s = Sandbox.create("base", timeout=20, metadata={"compat": tag}, lifecycle={"on_timeout": "pause"})
    try:
        s.files.write("/tmp/mark", tag)
        q = SandboxQuery(metadata={"compat": tag})
        assert s.sandbox_id in [x.sandbox_id for x in Sandbox.list(query=q).next_items()]
        time.sleep(45)
        paused = SandboxQuery(metadata={"compat": tag}, state=[SandboxState.PAUSED])
        assert s.sandbox_id in [x.sandbox_id for x in Sandbox.list(query=paused).next_items()]
        assert Sandbox.connect(s.sandbox_id).files.read("/tmp/mark") == tag
    finally:
        Sandbox.kill(s.sandbox_id)


def test_snapshot():
    """A snapshot of a sandbox, and a new sandbox from it (OpenAI Agents SDK, TanStack AI, Vercel AI SDK)."""
    with Sandbox.create("base", timeout=120) as s:
        s.files.write("/tmp/snap", "kept")
        sid = s.create_snapshot().snapshot_id
    try:
        with Sandbox.create(sid, timeout=60) as c:
            assert c.files.read("/tmp/snap") == "kept"
    finally:
        Sandbox.delete_snapshot(sid)


def test_no_internet():
    with Sandbox.create("base", timeout=60, allow_internet_access=False) as s:
        r = s.commands.run("curl -sS -m 5 -o /dev/null https://example.com || echo blocked")
        assert "blocked" in r.stdout


ANALYSIS = """import pandas as pd
import matplotlib.pyplot as plt

df = pd.read_csv('/home/user/sales.csv')
df['month'] = pd.to_datetime(df['month'])
df[df['month'].dt.year == 2025].groupby('region')['revenue'].sum().plot(kind='bar')
plt.ylabel('revenue')
plt.tight_layout()
plt.show()
print(df[df.region == "North"].revenue.sum())
"""


def _text(text):
    return NS(type="text", text=text)


def _tool(id_, name, input_):
    return NS(type="tool_use", id=id_, name=name, input=input_)


class FakeAnalyst:
    """Asks for one pandas analysis, then answers with the first line of output."""

    def __init__(self):
        self.messages = NS(create=self.create)
        self.calls = 0

    def create(self, **kw):
        self.calls += 1
        if self.calls == 1:
            return NS(stop_reason="tool_use", content=[_tool("a1", "run_python", {"code": ANALYSIS})])
        result = kw["messages"][-1]["content"][0]
        assert result["type"] == "tool_result" and result["tool_use_id"] == "a1"
        return NS(stop_reason="end_turn", content=[_text(result["content"].splitlines()[0])])


def test_data_analysis(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    answer = data_analysis.main("north revenue?", FakeAnalyst())
    with data_analysis.CSV.open() as f:
        expected = sum(int(row["revenue"]) for row in csv.DictReader(f) if row["region"] == "North")
    assert int(answer) == expected
    assert (tmp_path / "chart_1.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


_cart_source = (coding_agent.PROJECT / "shopcart" / "cart.py").read_text()
FIXED_CART = _cart_source.replace("(1 - discount_percent)", "(1 - discount_percent / 100)")
assert FIXED_CART != _cart_source

NOTE = "The discount is a percent, but the code treats it as a fraction.\n"


class FakeCoder:
    """Looks at the failure, writes a note, then resumes and fixes the bug."""

    def __init__(self):
        self.messages = NS(create=self.create)
        self.calls = 0

    def create(self, **kw):
        self.calls += 1
        if self.calls == 1:
            return NS(stop_reason="tool_use", content=[_tool("c1", "run_command", {"command": "python3 -m pytest -q"})])
        result = kw["messages"][-1]["content"][0]
        if self.calls == 2:
            assert result["tool_use_id"] == "c1" and "1 failed" in result["content"]
            return NS(
                stop_reason="tool_use",
                content=[_tool("c2", "write_file", {"path": "NOTES.md", "content": NOTE})],
            )
        if self.calls == 3:
            return NS(stop_reason="end_turn", content=[_text("The discount is applied as a fraction instead of a percent.")])
        if self.calls == 4:
            assert kw["messages"][-1]["content"] == coding_agent.FIX
            return NS(stop_reason="tool_use", content=[_tool("c4", "read_file", {"path": "NOTES.md"})])
        if self.calls == 5:
            assert result["tool_use_id"] == "c4" and result["content"] == NOTE
            return NS(
                stop_reason="tool_use",
                content=[_tool("c5", "write_file", {"path": "shopcart/cart.py", "content": FIXED_CART})],
            )
        if self.calls == 6:
            return NS(stop_reason="tool_use", content=[_tool("c6", "run_command", {"command": "python3 -m pytest -q"})])
        if self.calls == 7:
            assert result["tool_use_id"] == "c6" and "passed" in result["content"] and "failed" not in result["content"]
            return NS(stop_reason="end_turn", content=[_text("Fixed; the tests pass.")])
        raise AssertionError("unexpected extra model call")


def test_coding_agent(capsys):
    assert coding_agent.main(FakeCoder()) is True
    out = capsys.readouterr().out
    assert "resumed in" in out and "tests pass" in out
