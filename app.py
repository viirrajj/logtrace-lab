import os
import re
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from openai import OpenAI
from pydantic import BaseModel, Field

load_dotenv()

BASE_DIR = Path(__file__).parent
app = FastAPI(title="Logtrace Lab", version="1.0.0")
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


class AnalyzeRequest(BaseModel):
    log: str = Field(min_length=8, max_length=30000)


class Diagnosis(BaseModel):
    summary: str
    severity: str
    error_type: str
    likely_causes: list[str]
    fixes: list[str]
    excerpt: str
    model: str
    frames: list[dict[str, str | int]] = Field(default_factory=list)


def redact_log(log: str) -> str:
    value = re.sub(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+", "Bearer [REDACTED]", log)
    value = re.sub(r"(?i)\b([\w.-]*(?:api[_-]?key|token|password|secret)[\w.-]*\s*[=:]\s*)([^\s,;]+)", r"\1[REDACTED]", value)
    return re.sub(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "[REDACTED_EMAIL]", value)


def parse_frames(log: str) -> list[dict[str, str | int]]:
    frames = []
    patterns = [
        (r'File "([^\"]+)", line (\d+), in ([^\n]+)', "Python"),
        (r"at ([^\s(]+) \(([^():]+):(\d+):(\d+)\)", "JavaScript"),
        (r"at ([^\s]+)\s+([^():]+):(\d+):(\d+)", "JavaScript"),
        (r"at ([\w.$]+)\(([^():]+):(\d+)\)", "JVM"),
    ]
    for line in log.splitlines():
        for pattern, language in patterns:
            match = re.search(pattern, line.strip())
            if match:
                parts = match.groups()
                if language == "Python":
                    file, number, function = parts
                elif language == "JVM":
                    function, file, number = parts
                else:
                    function, file, number = parts[:3]
                frames.append({"language": language, "file": file, "line": int(number), "function": function})
                break
    return frames[:12]


def local_diagnosis(log: str) -> Diagnosis:
    text = log.strip()
    lower = text.lower()
    patterns = [
        (r"modulenotfounderror|cannot find module|no module named", "Missing dependency", "The runtime cannot locate a package or module imported by the application.", ["The dependency is missing from the active environment.", "The package name or import path does not match the installed module."], ["Install the package in the environment that runs the app.", "Check the import name and dependency manifest.", "Rebuild the deployment image after updating dependencies."]),
        (r"connectionrefusederror|econnrefused|connection refused", "Connection refused", "The application tried to connect to a service that did not accept the connection.", ["The service is stopped or listening on a different port.", "The host or port in the connection settings is incorrect."], ["Confirm the target service is running and healthy.", "Check the configured host, port, and container network.", "Retry with a bounded backoff if the service starts asynchronously."]),
        (r"timeouterror|timed out|deadline exceeded", "Request timeout", "An operation did not finish before its configured deadline.", ["A dependency is responding slowly or is unreachable.", "The request is doing more work than the current timeout allows."], ["Measure the slow operation and inspect dependency latency.", "Set a timeout appropriate to the operation and add bounded retries.", "Move long-running work out of the request path."]),
        (r"zerodivisionerror|division by zero", "Division by zero", "A calculation attempted to divide by zero.", ["The denominator can be empty or zero for this input.", "An earlier calculation produced an unexpected zero value."], ["Validate the denominator before division.", "Trace the input values that produce the zero denominator.", "Add a test for zero and boundary inputs."]),
        (r"keyerror|key not found", "Missing key", "A lookup requested a key that is not present in the current mapping.", ["The input payload omitted a required field.", "The code assumes a response shape that can vary."], ["Inspect the payload at the failing frame.", "Validate required fields at the boundary.", "Use an explicit default only when missing data is valid."]),
        (r"typeerror|cannot read properties of undefined|null", "Type mismatch", "The code used a value in a way that does not match its actual type or state.", ["A value is null, undefined, or a different type than expected.", "An API response or function result changed shape."], ["Inspect the value at the failing line.", "Validate external data before using it.", "Add a focused test for the failing input shape."]),
        (r"syntaxerror|syntax error|unexpected token", "Syntax error", "The parser found code that does not match the language grammar.", ["A delimiter, quote, or keyword is missing or misplaced.", "The file is being parsed with the wrong language version."], ["Open the indicated file and line, then check nearby delimiters.", "Confirm the runtime version matches the syntax used.", "Run the formatter or parser locally to pinpoint the token."]),
        (r"permissionerror|permission denied|eacces", "Permission denied", "The process lacks permission to read, write, or execute a requested resource.", ["The process runs under a user without access to the path.", "A file or directory permission is too restrictive."], ["Check the process user and resource ownership.", "Grant only the required read, write, or execute permission.", "Verify the path is mounted with the expected access mode."]),
    ]
    for pattern, kind, summary, causes, fixes in patterns:
        if re.search(pattern, lower):
            match = re.search(r"(?:[\w.]+(?:Error|Exception)|fatal error|error)\s*:?[^\n]*", text, re.I)
            return Diagnosis(summary=summary, severity="high" if "fatal" in lower else "medium", error_type=kind, likely_causes=causes, fixes=fixes, excerpt=(match.group(0) if match else text.splitlines()[-1])[:220], model="Local diagnostics")
    tail = next((line.strip() for line in reversed(text.splitlines()) if line.strip()), "No error line found")
    return Diagnosis(summary="The log contains an error that needs more context to identify confidently.", severity="medium", error_type="Unclassified error", likely_causes=["The failure may depend on application state or a service response not included in this excerpt.", "The root exception may appear earlier in the log."], fixes=["Review the first exception in the trace, not only the final frame.", "Include the request or job context immediately before the failure.", "Check recent changes to dependencies and configuration."], excerpt=tail[:220], model="Local diagnostics")


def ai_diagnosis(log: str) -> Diagnosis | None:
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        return None
    client = OpenAI(api_key=key)
    response = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": "Diagnose the supplied software log. Return JSON with summary, severity (low, medium, or high), error_type, likely_causes (array), fixes (array), and excerpt. Keep claims tied to the trace and say when uncertain."},
            {"role": "user", "content": log},
        ],
    )
    import json
    data = json.loads(response.choices[0].message.content or "{}")
    data["model"] = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    return Diagnosis.model_validate(data)


@app.get("/")
def home():
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok", "llm_enabled": bool(os.getenv("OPENAI_API_KEY"))}


@app.post("/api/analyze", response_model=Diagnosis)
def analyze(request: AnalyzeRequest):
    try:
        safe_log = redact_log(request.log)
        result = ai_diagnosis(safe_log) or local_diagnosis(safe_log)
        result.frames = parse_frames(safe_log)
        return result
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        return local_diagnosis(request.log)


@app.post("/api/read-log")
async def read_log(file: UploadFile = File(...)):
    if file.size and file.size > 30000:
        raise HTTPException(status_code=413, detail="Keep log files under 30 KB.")
    content = await file.read(30001)
    if len(content) > 30000:
        raise HTTPException(status_code=413, detail="Keep log files under 30 KB.")
    try:
        log = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=415, detail="Upload a UTF-8 text log.")
    return {"filename": file.filename, "log": log}
