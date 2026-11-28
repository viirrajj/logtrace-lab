# Logtrace Lab

Logtrace Lab turns stack traces into a practical diagnosis. Paste a log or drop in a file to get a plain-language summary, likely causes, and a short list of fixes.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app:app --reload
```

Open `http://127.0.0.1:8000`. Add an `OPENAI_API_KEY` to `.env` to use the OpenAI API. Without a key, the analyzer uses a local diagnostic pass for common Python and JavaScript failures.

## Stack

Python, FastAPI, OpenAI API, HTML, CSS, JavaScript
