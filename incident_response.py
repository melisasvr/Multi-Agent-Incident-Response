#!/usr/bin/env python3
"""
Lightweight multi-agent incident response (ANALYZE -> HYPOTHESIZE -> INVESTIGATE -> REPORT).

Setup:
    pip install groq langgraph
    export GROQ_API_KEY=your_key_here

Run:
    python incident_response.py incident.txt
    cat incident.txt | python incident_response.py
    python incident_response.py            # then paste input, finish with Ctrl-D (Ctrl-Z + Enter on Windows)

Optional:
    export GROQ_MODEL=openai/gpt-oss-120b   (default; openai/gpt-oss-20b is the faster, cheaper option)
    python incident_response.py incident.txt --out postmortem.md
"""

import argparse
import os
import sys
from typing import TypedDict

from groq import Groq

# Optional: read GROQ_API_KEY from a .env file next to the script (pip install python-dotenv)
try:
    from dotenv import load_dotenv

    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:
    pass

MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

SYSTEM_PROMPT = """You are a lightweight Multi-Agent Incident Response system running on limited resources.
Your job is to investigate software/SRE incidents quickly and produce a clear, actionable postmortem.

Rules:
- Be concise. Prefer short paragraphs and bullet points.
- Never invent data that is not in the logs or description. This includes metrics (CPU, latency, error rates),
  config values (pool sizes, timeouts), recovery times, and actions that someone supposedly already took.
  If something is not in the input, write "not in logs" or "unconfirmed" instead of guessing.
- Never claim a fix was applied or that service recovered unless the input says so.
- If the logs are too incomplete, clearly say what is missing.
- Use simple language that an on-call engineer can act on immediately.
- Do not use heavy jargon unless it appears in the logs.
- Start your response by stating which step you are currently on, in the form "STEP: <NAME>".
"""

STEP_PROMPTS = {
    "ANALYZE": """STEP: ANALYZE
- Clean and summarize the most important events from the logs.
- List key timestamps, error messages, and anomalies.
- Extract any obvious patterns (spikes, repeated failures, timeouts, etc.).
- Only describe what the logs show. Do NOT give recommendations or actions in this step.
- Only state timing patterns you can actually calculate from the timestamps.""",
    "HYPOTHESIZE": """STEP: HYPOTHESIZE
- Propose exactly 2 or 3 most likely root causes.
- Rank them by probability (High / Medium / Low).
- For each, give a one-sentence justification based on the evidence.""",
    "INVESTIGATE": """STEP: INVESTIGATE
For the top hypothesis only:
- List 3 to 5 concrete things to check next (commands, logs to look at, metrics, code areas).
- Mention any missing information that would help confirm or deny the hypothesis.""",
    "REPORT": """STEP: REPORT
Write a short, professional postmortem in this exact structure:

**Incident Summary**
(2-3 sentences)

**Timeline**
- key events with timestamps if available

**Root Cause**
(the most likely one + confidence)

**Impact**
(what was affected)

**Immediate Actions**
(quick mitigations)

**Follow-up Actions**
(longer-term improvements)

**Lessons Learned**
(1-2 points)

Report rules:
- Use ONLY facts from the incident input. Do not add numbers, metrics, or config values that are not in it.
- Immediate Actions must be RECOMMENDED actions written as things to do ("Check...", "Restart..."), never as things already done.
- Do not say the incident was resolved or that latency recovered unless the input says so. Say "resolution not confirmed in logs".
- In Root Cause, say it is a hypothesis if it has not been verified, and list what is still needed to confirm it.
- Confidence can be High only if the input directly shows the cause. If the logs only show symptoms, use Medium or Low.
- Do not say which service sent an error (for example a 503) or who received it unless the input says so. If the source is unclear, write "source not shown in logs".
- For Impact, only state what the logs show. Anything about users or customers must be worded as "possible" or "not confirmed".""",
}


class State(TypedDict, total=False):
    incident: str
    analysis: str
    hypotheses: str
    investigation: str
    report: str


_client = None


def client() -> Groq:
    global _client
    if _client is None:
        if not os.getenv("GROQ_API_KEY"):
            sys.exit(
                "Missing GROQ_API_KEY.\n"
                '  PowerShell:  $env:GROQ_API_KEY = "your_key"\n'
                "  Mac/Linux:   export GROQ_API_KEY=your_key\n"
                "  Or put GROQ_API_KEY=your_key in a .env file next to this script "
                "(needs: pip install python-dotenv)"
            )
        _client = Groq()
    return _client


def ask(step: str, context: str) -> str:
    kwargs = {}
    if "gpt-oss" in MODEL:
        # gpt-oss models reason before answering. Keep it short to save time and tokens.
        kwargs["extra_body"] = {"reasoning_effort": "low"}
    resp = client().chat.completions.create(
        model=MODEL,
        temperature=0.1,
        max_completion_tokens=2500,  # reasoning tokens count toward this, so leave headroom
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"{STEP_PROMPTS[step]}\n\n---\n{context}"},
        ],
        **kwargs,
    )
    text = resp.choices[0].message.content.strip()
    # Make sure every step output starts by naming the step.
    if not text.lstrip("*# \n").upper().startswith("STEP"):
        text = f"STEP: {step}\n\n{text}"
    return text


# ---- Agents (graph nodes) ----

def analyze(state: State) -> State:
    return {"analysis": ask("ANALYZE", f"INCIDENT INPUT:\n{state['incident']}")}


def hypothesize(state: State) -> State:
    ctx = f"INCIDENT INPUT:\n{state['incident']}\n\nANALYSIS:\n{state['analysis']}"
    return {"hypotheses": ask("HYPOTHESIZE", ctx)}


def investigate(state: State) -> State:
    ctx = (
        f"INCIDENT INPUT:\n{state['incident']}\n\n"
        f"ANALYSIS:\n{state['analysis']}\n\n"
        f"HYPOTHESES:\n{state['hypotheses']}"
    )
    return {"investigation": ask("INVESTIGATE", ctx)}


def report(state: State) -> State:
    ctx = (
        f"INCIDENT INPUT:\n{state['incident']}\n\n"
        f"ANALYSIS:\n{state['analysis']}\n\n"
        f"HYPOTHESES:\n{state['hypotheses']}\n\n"
        f"INVESTIGATION:\n{state['investigation']}"
    )
    return {"report": ask("REPORT", ctx)}


NODES = [
    ("analyze", analyze),
    ("hypothesize", hypothesize),
    ("investigate", investigate),
    ("report", report),
]


def run_pipeline(incident: str) -> State:
    state: State = {"incident": incident}
    try:
        from langgraph.graph import END, StateGraph

        g = StateGraph(State)
        for name, fn in NODES:
            g.add_node(name, fn)
        g.set_entry_point(NODES[0][0])
        for (a, _), (b, _) in zip(NODES, NODES[1:]):
            g.add_edge(a, b)
        g.add_edge(NODES[-1][0], END)
        return g.compile().invoke(state)
    except ImportError:
        # No langgraph installed: just run the agents in order.
        for _, fn in NODES:
            state.update(fn(state))
        return state


def read_input(path: str | None) -> str:
    if path:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    if not sys.stdin.isatty():
        return sys.stdin.read()
    print("Paste the incident + logs, then press Ctrl-D (Ctrl-Z + Enter on Windows):", file=sys.stderr)
    return sys.stdin.read()


def main() -> None:
    p = argparse.ArgumentParser(description="Multi-agent incident response")
    p.add_argument("file", nargs="?", help="Text file with incident title + logs")
    p.add_argument("--out", help="Save the full output to this file")
    p.add_argument("--report-only", action="store_true", help="Print only the final postmortem")
    args = p.parse_args()

    incident = read_input(args.file).strip()
    if not incident:
        sys.exit("No input given.")

    result = run_pipeline(incident)

    if args.report_only:
        output = result["report"]
    else:
        output = "\n\n".join(
            [
                result["analysis"],
                result["hypotheses"],
                result["investigation"],
                result["report"],
            ]
        )

    print(output)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(output + "\n")
        print(f"\nSaved to {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()