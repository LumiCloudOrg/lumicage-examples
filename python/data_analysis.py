"""Claude analyses a CSV in a sandbox: the file is uploaded, Claude writes pandas and matplotlib code that runs there,
and the charts come back as PNG files.

    export ANTHROPIC_API_KEY=...
    python data_analysis.py "Which region grew most from 2024 to 2025? Plot monthly revenue per region."
"""
import base64
import os
import sys
from pathlib import Path

import anthropic
from e2b_code_interpreter import Sandbox

MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
CSV = Path(__file__).parent / "data" / "sales.csv"
REMOTE_CSV = "/home/user/sales.csv"
MAX_TURNS = 8
QUESTION = "Which region grew most from 2024 to 2025? Plot monthly revenue per region."
SYSTEM = f"""You analyse the CSV file at {REMOTE_CSV} with Python in a Jupyter kernel.
Its columns are month, region, product, units, and revenue; revenue is in US dollars.
Use pandas for the data and matplotlib for charts. Show each chart with plt.show(); it is sent to the user as a PNG.
Finish with a short plain-text answer."""

TOOLS = [
    {
        "name": "run_python",
        "description": "Run Python code in a Jupyter kernel and return its output. State is kept between calls.",
        "input_schema": {
            "type": "object",
            "properties": {"code": {"type": "string", "description": "The Python code to run"}},
            "required": ["code"],
        },
    }
]


def run_python(sandbox: Sandbox, code: str) -> tuple[str, list[bytes]]:
    """The sandbox side of the tool: what the model gets back, plus chart images."""
    execution = sandbox.run_code(code)
    out = "".join(execution.logs.stdout) + "".join(execution.logs.stderr)
    if execution.text:
        out += execution.text
    if execution.error:
        out += f"{execution.error.name}: {execution.error.value}\n{execution.error.traceback}"
    charts = [base64.b64decode(r.png) for r in execution.results if r.png]
    return out or "(no output)", charts


def analyse(question: str, sandbox: Sandbox, client=None) -> tuple[str, list[bytes]]:
    client = client or anthropic.Anthropic()
    sandbox.files.write(REMOTE_CSV, CSV.read_bytes())
    messages = [{"role": "user", "content": question}]
    charts = []
    answer = ""
    for _ in range(MAX_TURNS):
        response = client.messages.create(
            model=MODEL, max_tokens=2048, system=SYSTEM, tools=TOOLS, messages=messages
        )
        messages.append({"role": "assistant", "content": response.content})
        text = "".join(block.text for block in response.content if block.type == "text")
        if text:
            answer = text
        if response.stop_reason != "tool_use":
            return answer, charts
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            output, new_charts = run_python(sandbox, block.input["code"])
            charts.extend(new_charts)
            if new_charts:
                output += f"\n({len(new_charts)} chart(s) sent to the user)"
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": output})
        messages.append({"role": "user", "content": results})
    return answer, charts


def main(question=QUESTION, client=None) -> str:
    with Sandbox.create(timeout=300) as sandbox:  # the public template code-interpreter-v1
        answer, charts = analyse(question, sandbox, client)
    for index, chart in enumerate(charts, 1):
        path = Path(f"chart_{index}.png")
        path.write_bytes(chart)
        print("chart saved to", path)
    print(answer)
    return answer


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else QUESTION)
