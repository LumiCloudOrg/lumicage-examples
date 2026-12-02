"""A coding agent: Claude gets a small Python project with a failing test and tools to run commands and read and write
files in a sandbox. The sandbox is paused between the agent's turns and resumed when it continues; files and installed
packages are kept.

    export ANTHROPIC_API_KEY=...
    python coding_agent.py
"""
import os
import posixpath
import time
from pathlib import Path

import anthropic
from e2b import CommandExitException, Sandbox

MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
PROJECT = Path(__file__).parent / "projects" / "shopcart"
WORKDIR = "/home/user/shopcart"
MAX_TURNS = 12
SYSTEM = f"""You work in a Python project at {WORKDIR}.
Use the tools to inspect files, edit them, and run commands. Paths are relative to the project.
Run tests with `python3 -m pytest -q`."""
LOOK = "Run the tests and find out why one fails. Do not change any files yet; explain the cause in two or three sentences."
FIX = "Now fix the bug in the code, not the tests, and run the tests until they pass."

TOOLS = [
    {
        "name": "run_command",
        "description": "Run a shell command in the project directory and return its output.",
        "input_schema": {
            "type": "object",
            "properties": {"command": {"type": "string", "description": "The shell command to run"}},
            "required": ["command"],
        },
    },
    {
        "name": "read_file",
        "description": "Read a text file from the project.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Path relative to the project"}},
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Write a text file in the project.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path relative to the project"},
                "content": {"type": "string", "description": "The complete file content"},
            },
            "required": ["path", "content"],
        },
    },
]


def upload(sandbox: Sandbox, project=PROJECT):
    files = [
        {"path": posixpath.join(WORKDIR, path.relative_to(project).as_posix()), "data": path.read_bytes()}
        for path in project.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and ".pytest_cache" not in path.parts
    ]
    sandbox.files.write_files(files)
    sandbox.commands.run("python3 -m pytest --version >/dev/null 2>&1 || pip install --user pytest", timeout=180)


def run_tool(sandbox: Sandbox, name: str, args: dict) -> str:
    if name == "run_command":
        print("$", args["command"])
        try:
            result = sandbox.commands.run(args["command"], cwd=WORKDIR, timeout=120)
            out = result.stdout + result.stderr
        except CommandExitException as e:
            out = e.stdout + e.stderr + f"\n(exit code {e.exit_code})"
    elif name == "read_file":
        print("read", args["path"])
        out = sandbox.files.read(posixpath.join(WORKDIR, args["path"]))
    elif name == "write_file":
        print("write", args["path"])
        sandbox.files.write(posixpath.join(WORKDIR, args["path"]), args["content"])
        out = "written"
    else:
        out = f"unknown tool: {name}"
    return out[-10000:] or "(no output)"


def agent_turn(sandbox: Sandbox, messages: list, client, max_turns: int) -> int:
    calls = 0
    for _ in range(max_turns):
        response = client.messages.create(model=MODEL, max_tokens=4096, system=SYSTEM, tools=TOOLS, messages=messages)
        calls += 1
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            text = "".join(block.text for block in response.content if block.type == "text")
            if text:
                print("agent:", text)
            return calls
        results = [
            {"type": "tool_result", "tool_use_id": block.id, "content": run_tool(sandbox, block.name, block.input)}
            for block in response.content
            if block.type == "tool_use"
        ]
        messages.append({"role": "user", "content": results})
    return calls


def main(client=None) -> bool:
    client = client or anthropic.Anthropic()
    sandbox = Sandbox.create("base", timeout=600)
    sandbox_id = sandbox.sandbox_id
    try:
        upload(sandbox)
        messages = [{"role": "user", "content": LOOK}]
        used = agent_turn(sandbox, messages, client, MAX_TURNS)
        # Between turns (in a real app, while the user reads the answer) the sandbox is not needed;
        # paused, it is not charged for running.
        sandbox.pause()
        print("paused", sandbox_id)
        start = time.monotonic()
        sandbox = Sandbox.connect(sandbox_id, timeout=600)
        print(f"resumed in {time.monotonic() - start:.2f} s")
        messages.append({"role": "user", "content": FIX})
        agent_turn(sandbox, messages, client, MAX_TURNS - used)
        try:
            sandbox.commands.run("python3 -m pytest -q", cwd=WORKDIR, timeout=120)
            passed = True
        except CommandExitException:
            passed = False
        print("tests pass" if passed else "tests still fail")
        return passed
    finally:
        Sandbox.kill(sandbox_id)


if __name__ == "__main__":
    main()
