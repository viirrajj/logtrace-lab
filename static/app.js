 1 file changed, 2 insertions(+), 1 deletion(-)
const input = document.querySelector("#log-input")
const button = document.querySelector("#analyze-button")
const sampleButton = document.querySelector("#sample-button")
const fileInput = document.querySelector("#file-input")
const gutter = document.querySelector("#line-gutter")
const count = document.querySelector("#char-count")
const empty = document.querySelector("#empty-state")
const loading = document.querySelector("#loading-state")
const diagnosis = document.querySelector("#diagnosis")
const state = document.querySelector("#result-state")
const engine = document.querySelector("#engine-label")

const sample = `Traceback (most recent call last):
  File "app/routes.py", line 42, in list_projects
    projects = await db.fetch_all(query)
  File "database/pool.py", line 81, in fetch_all
    return await self.connection.fetch(query)
ConnectionRefusedError: [Errno 111] Connection refused`

function updateEditor() {
  const lines = input.value.split("\n").length
  gutter.textContent = Array.from({ length: lines }, (_, index) => index + 1).join("\n")
  count.textContent = `${input.value.length.toLocaleString()} / 30,000`
}

function escapeHtml(value) {
  return value.replace(/[&<>"']/g, character => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character])
}

function showDiagnosis(result) {
  const rawSeverity = String(result.severity || "medium").toLowerCase()
  const severity = ["low", "medium", "high"].includes(rawSeverity) ? rawSeverity : "medium"
  const frames = result.frames?.length ? `<div class="section-label">PARSED STACK FRAMES · ${result.frames.length}</div><div class="frame-list">${result.frames.slice(0, 5).map(frame => `<div><span>${escapeHtml(frame.language)}</span><code>${escapeHtml(frame.file)}:${frame.line}</code><small>${escapeHtml(frame.function)}</small></div>`).join("")}</div>` : ""
  diagnosis.innerHTML = `<div class="diagnosis-kicker"><span>◆</span> ${escapeHtml(result.error_type)}<span class="severity ${severity}">${escapeHtml(severity)} severity</span></div><h3>${escapeHtml(result.summary)}</h3><p class="diagnosis-summary">Start with the trace excerpt below, then check the most likely causes.</p><div class="section-label">TRACE SIGNAL</div><div class="trace-excerpt">${escapeHtml(result.excerpt)}</div>${frames}<div class="section-label">LIKELY CAUSES</div><ul>${result.likely_causes.map(item => `<li>${escapeHtml(item)}</li>`).join("")}</ul><div class="section-label">WHAT TO TRY</div><ol>${result.fixes.map(item => `<li>${escapeHtml(item)}</li>`).join("")}</ol><div class="diagnosis-footer"><span>ENGINE · ${escapeHtml(result.model || "Local diagnostics")}</span><span>BASED ON THE PROVIDED TRACE</span></div>`
  diagnosis.classList.remove("hidden")
  state.innerHTML = '<span class="state-dot"></span> ANALYSIS COMPLETE'
  engine.textContent = "TRACE ANALYSIS COMPLETE"
}

async function analyze() {
  const log = input.value.trim()
  if (log.length < 8) {
    input.focus()
    return
  }
  button.disabled = true
  empty.classList.add("hidden")
  diagnosis.classList.add("hidden")
  loading.classList.remove("hidden")
  state.innerHTML = '<span class="state-dot"></span> READING TRACE'
  engine.textContent = "FOLLOWING THE ERROR PATH"
  try {
    const response = await fetch("/api/analyze", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ log }) })
    const result = await response.json()
    if (!response.ok) throw new Error(result.detail || "The log could not be analyzed.")
    showDiagnosis(result)
  } catch (error) {
    showDiagnosis({ error_type: "Analysis unavailable", severity: "medium", summary: error.message || "The request failed.", excerpt: log.split("\n").at(-1), likely_causes: ["The local service may have stopped or the request could not be completed."], fixes: ["Confirm the app is running and try again.", "Check the server output for the underlying error."], model: "Request status" })
  } finally {
    loading.classList.add("hidden")
    button.disabled = false
  }
}

input.addEventListener("input", updateEditor)
input.addEventListener("scroll", () => { gutter.scrollTop = input.scrollTop })
button.addEventListener("click", analyze)
sampleButton.addEventListener("click", () => { input.value = sample; updateEditor() })
document.querySelector("#clear-button").addEventListener("click", () => { input.value = ""; updateEditor(); diagnosis.classList.add("hidden"); loading.classList.add("hidden"); empty.classList.remove("hidden"); state.innerHTML = '<span class="state-dot"></span> WAITING FOR INPUT'; engine.textContent = "DIAGNOSTIC ENGINE READY" })
fileInput.addEventListener("change", async () => {
  if (!fileInput.files[0]) return
  const body = new FormData()
  body.append("file", fileInput.files[0])
  try {
    const response = await fetch("/api/read-log", { method: "POST", body })
    const data = await response.json()
    if (!response.ok) throw new Error(data.detail)
    input.value = data.log
    updateEditor()
  } catch (error) {
    state.innerHTML = `<span class="state-dot"></span> ${escapeHtml(error.message || "UPLOAD FAILED")}`
  }
})
updateEditor()
fetch("/api/health").then(response => response.json()).then(data => { if (data.llm_enabled) engine.textContent = "OPENAI ENGINE READY" }).catch(() => {})
