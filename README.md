# Multi-Agent Incident Response

A lightweight tool that turns raw incident logs into a structured postmortem. Four small agents work in sequence: they analyze the logs, propose likely root causes, suggest what to check next, and write the final report. It runs from the command line or from a simple Streamlit web interface.

The agents are built with [LangGraph](https://github.com/langchain-ai/langgraph) and use models hosted on [Groq](https://console.groq.com).

## How it works

```
ANALYZE  ->  HYPOTHESIZE  ->  INVESTIGATE  ->  REPORT
```

| Step | What it does |
|------|--------------|
| **ANALYZE** | Summarizes key events, timestamps, errors, and timing patterns from the logs. |
| **HYPOTHESIZE** | Proposes 2 or 3 likely root causes, ranked High / Medium / Low, with a one-sentence justification each. |
| **INVESTIGATE** | For the top hypothesis, lists 3 to 5 concrete checks and says what information is still missing. |
| **REPORT** | Writes a postmortem: summary, timeline, root cause, impact, immediate actions, follow-up actions, lessons learned. |

Each agent receives the outputs of the steps before it, and every response starts by naming the step it is on.

## Features

- Command line mode for quick runs and scripting
- Streamlit web interface with live progress and tabbed results
- Log overview chart (errors, warnings, and info per minute) built directly from your logs, with no AI involved
- Download buttons for the final report and the full investigation
- Prompts designed to avoid invented data: no made-up metrics, no claimed fixes, and confidence levels that reflect the evidence
- Works without LangGraph installed (falls back to running the agents in order)

## Requirements

- Python 3.10 or newer
- A Groq API key ([get one here](https://console.groq.com/keys))

## Installation

```
git clone <your-repo-url>
cd <your-repo-folder>
pip install -r requirements.txt
```

## Configuration

The script needs your Groq API key. Pick one option.

**Option 1: `.env` file (recommended).** Create a file named `.env` in the project folder:

```
GROQ_API_KEY=your_key_here
```

**Option 2: environment variable for the current terminal session.**

Windows PowerShell:

```
$env:GROQ_API_KEY = "your_key_here"
```

macOS / Linux:

```
export GROQ_API_KEY=your_key_here
```

> `export` does not work in PowerShell or Command Prompt. Use the PowerShell syntax above on Windows.

**Option 3:** paste the key into the sidebar of the Streamlit app.

### Choosing a model

The default model is `openai/gpt-oss-120b`. For faster and cheaper runs, use `openai/gpt-oss-20b`. To change the model for the command line, set `GROQ_MODEL`:

```
export GROQ_MODEL=openai/gpt-oss-20b
```

Groq updates its model lineup from time to time. If you get a model-not-found error, check the [current model list](https://console.groq.com/docs/models) and set `GROQ_MODEL` accordingly.

## Usage

### Command line

```
python incident_response.py incident.txt
```

You can also pipe input in, or run the script with no arguments and paste the incident:

```
cat incident.txt | python incident_response.py
```

Options:

| Flag | Description |
|------|-------------|
| `--report-only` | Print only the final postmortem |
| `--out FILE` | Save the output to a file |

### Streamlit app

```
streamlit run app.py
```

Then open the local URL shown in the terminal. Load the sample incident, upload a log file, or paste your own, and click **Run investigation**.

## Input format

Plain text with a short title, optional context, and the logs:

```
Incident: High latency on checkout service
Service: checkout
Time range: 2026-12-02 09:10 to 09:20

Logs:
[2026-12-02 09:14:22] ERROR timeout waiting for payment-gateway
[2026-12-02 09:14:25] WARN  connection pool exhausted
[2026-12-02 09:15:01] ERROR 503 Service Unavailable
```

For the chart in the web app, log lines should look like `[YYYY-MM-DD HH:MM:SS] LEVEL message`. Other formats still work for the investigation, but the chart will be empty.

## Project structure

```
.
├── incident_response.py   # Agents, prompts, and CLI
├── app.py                 # Streamlit interface
├── incident.txt           # Sample incident for testing
├── requirements.txt
└── README.md
```

## Limitations

- **The output is AI-written and can be wrong.** Always compare the report against your logs before sharing it or acting on it.
- The prompts reduce the chance of invented details but cannot rule it out. Models can still state loose patterns or assume things the logs do not show, for example, which service sent a given error.
- Commands, file paths, and metric names in the INVESTIGATE step are suggestions. They aren't from your environment, so please adapt them to your setup.
- Results depend only on the logs you provide. Short or partial logs lead to lower confidence and more "missing information" notes.
- Your incident text is sent to Groq's API. Do not paste logs containing secrets, personal data, or anything your organization does not allow you to share.

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `Missing GROQ_API_KEY` | Set the key using one of the options in Configuration. On Windows, use `$env:GROQ_API_KEY`, not `export`. |
| Model not found or deprecated | Set `GROQ_MODEL` to a model from Groq's current list. |
| `LangChainPendingDeprecationWarning` on startup | Harmless warning from LangGraph. It does not affect results. |
| Empty chart in the web app | Make sure log lines start with a bracketed timestamp and a level such as ERROR, WARN, or INFO. |
| `streamlit` is not recognized | Run `python -m streamlit run app.py` instead. |

## License
- This project is licensed under the MIT License.
- MIT License
```
Copyright (c) 2026 Melisa Sever

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
