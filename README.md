# Logtrace Lab

Logtrace Lab turns a raw stack trace into a diagnosis a developer can act on. It combines an OpenAI-powered analysis path with a local rules engine, so the core workflow remains available without an API key.

## What it does

- Explains likely causes in plain language and suggests focused next steps
- Parses Python, JavaScript, and JVM stack frames into a compact trace view
- Redacts common credentials and email addresses before sending a trace to the model
- Accepts pasted logs or UTF-8 `.log` and `.txt` uploads
- Falls back to local diagnostics for common runtime errors
- Streams no data to storage; the log is held only for the current request

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app:app --reload
```

Open `http://127.0.0.1:8000`. Add an `OPENAI_API_KEY` to `.env` to use the OpenAI API. Set `OPENAI_MODEL` to choose a supported chat model. Without a key, the analyzer uses local diagnostics.

## Run with Docker

```bash
docker build -t logtrace-lab .
docker run --env-file .env -p 8000:8000 logtrace-lab
```

## API

| Route | Purpose |
| --- | --- |
| `GET /api/health` | Reports service status and whether the LLM path is configured |
| `POST /api/analyze` | Accepts a JSON stack trace and returns a structured diagnosis |
| `POST /api/read-log` | Reads a UTF-8 log upload for the browser editor |

## Stack

Python, FastAPI, OpenAI API, Docker, GitHub Actions, HTML, CSS, JavaScript
