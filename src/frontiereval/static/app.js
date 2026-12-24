const state = {
  view: "dashboard",
  suites: [],
  models: [],
  runs: [],
  currentSuite: null,
};

const $ = (id) => document.getElementById(id);

function banner(message, kind = "ok") {
  const el = $("banner");
  el.textContent = message;
  el.className = `banner ${kind}`;
  el.classList.remove("hidden");
}

function hideBanner() {
  $("banner").classList.add("hidden");
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const text = await response.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = { detail: text }; }
  if (!response.ok) {
    const detail = data && data.detail ? data.detail : response.statusText;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

function showView(name) {
  state.view = name;
  document.querySelectorAll(".view").forEach((el) => el.classList.add("hidden"));
  $(`view-${name}`).classList.remove("hidden");
  document.querySelectorAll(".nav").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === name);
  });
}

function scoreText(value) {
  return value === null || value === undefined ? "—" : Number(value).toFixed(3);
}

function pill(status) {
  const kind = status === "completed" ? "ok" : status === "failed" ? "bad" : "run";
  return `<span class="pill ${kind}">${status}</span>`;
}

async function refresh() {
  const [suites, models, runs, review] = await Promise.all([
    api("/api/suites"),
    api("/api/models"),
    api("/api/runs"),
    api("/api/review"),
  ]);
  state.suites = suites;
  state.models = models;
  state.runs = runs;
  renderDashboard(review);
  renderSuites();
  renderModels();
  renderRuns();
  renderReview(review);
}

function renderDashboard(review) {
  $("metrics").innerHTML = [
    ["Suites", state.suites.length],
    ["Models", state.models.length],
    ["Runs", state.runs.length],
    ["Awaiting review", review.length],
  ].map(([label, value]) => `<div class="metric"><strong>${value}</strong><span>${label}</span></div>`).join("");

  $("dash-runs").innerHTML = state.runs.slice(0, 6).map(runCard).join("") || `<p class="muted">No runs yet.</p>`;
}

function runCard(run) {
  return `<article class="item">
    <header>
      <strong>${run.suite_name} · ${run.model_name}</strong>
      ${pill(run.status)}
    </header>
    <p class="muted">mean ${scoreText(run.mean_score)} · ${run.result_count || 0} results · ${run.provider}</p>
    <button data-run="${run.id}">Open run</button>
  </article>`;
}

function renderSuites() {
  $("suite-list").innerHTML = state.suites.map((suite) => `
    <article class="item">
      <header>
        <strong>${suite.name}</strong>
        <span class="pill">${suite.task_count || 0} tasks</span>
      </header>
      <p class="muted">${suite.description || ""} · ${suite.id}</p>
      <button data-suite="${suite.id}">Open suite</button>
    </article>
  `).join("") || `<p class="muted">No suites yet. Load the bundled suites or create one.</p>`;
}

function renderModels() {
  $("model-list").innerHTML = state.models.map((model) => `
    <article class="item">
      <header>
        <strong>${model.name}</strong>
        <span class="pill">${model.provider}</span>
      </header>
      <p class="muted">${model.model_id}${model.base_url ? " · " + model.base_url : ""} · key ${model.api_key_env || "provider default"}</p>
    </article>
  `).join("") || `<p class="muted">No models registered.</p>`;

  $("run-model").innerHTML = state.models.map((model) =>
    `<option value="${model.id}">${model.name} (${model.provider})</option>`
  ).join("");
}

function renderRuns() {
  $("run-list").innerHTML = state.runs.map(runCard).join("") || `<p class="muted">No runs yet.</p>`;
}

function renderReview(items) {
  $("review-list").innerHTML = items.map((item) => `
    <article class="card review-card" data-result="${item.id}">
      <header>
        <strong>${item.domain} · ${item.model_name}</strong>
        <span class="pill">${item.grader}</span>
      </header>
      <p>${item.prompt}</p>
      <p class="muted">Gold: ${item.gold ?? "—"} · Model score: ${scoreText(item.score)}</p>
      <pre>${item.response ?? item.error ?? ""}</pre>
      <div class="review-actions">
        <input name="expert" placeholder="Expert name" value="expert" />
        <select name="verdict">
          <option value="accept">accept</option>
          <option value="correct">correct</option>
          <option value="reject">reject</option>
          <option value="needs_review">needs_review</option>
        </select>
        <input name="score" type="number" min="0" max="1" step="0.1" placeholder="Expert score" />
        <input name="corrected_answer" placeholder="Corrected answer" />
      </div>
      <textarea name="notes" placeholder="Notes"></textarea>
      <button class="primary" data-annotate="${item.id}">Save annotation</button>
    </article>
  `).join("") || `<p class="muted">Review queue is empty.</p>`;
}

async function openSuite(id) {
  const suite = await api(`/api/suites/${id}`);
  state.currentSuite = suite;
  $("suite-detail").classList.remove("hidden");
  $("suite-title").textContent = suite.name;
  $("suite-desc").textContent = suite.description || "";
  $("task-list").innerHTML = suite.tasks.map((task) => `
    <article class="item">
      <header>
        <strong>${task.domain} · ${task.difficulty}</strong>
        <span class="pill">${task.grader}</span>
      </header>
      <p>${task.prompt}</p>
      <p class="muted">Gold: ${task.gold ?? "—"}</p>
    </article>
  `).join("");
  $("leaderboard").innerHTML = suite.leaderboard.length ? `
    <table>
      <thead><tr><th>Model</th><th>Mean</th><th>Passed</th><th>Errors</th></tr></thead>
      <tbody>
        ${suite.leaderboard.map((row) => `<tr>
          <td>${row.model_name}</td>
          <td>${scoreText(row.mean_score)}</td>
          <td>${row.passed}/${row.n}</td>
          <td>${row.errors}</td>
        </tr>`).join("")}
      </tbody>
    </table>` : `<p class="muted">No completed runs for this suite.</p>`;
}

async function openRun(id) {
  const summary = await api(`/api/runs/${id}`);
  showView("runs");
  $("run-detail").classList.remove("hidden");
  $("run-title").textContent = `${summary.run.suite_name} · ${summary.run.model_name}`;
  $("run-export").href = `/api/runs/${id}/export`;
  $("run-summary").innerHTML = [
    ["Status", summary.run.status],
    ["Mean score", scoreText(summary.mean_score)],
    ["Passed", `${summary.n_passed}/${summary.n_tasks}`],
    ["Errors", summary.n_errors],
  ].map(([label, value]) => `<div class="metric"><strong>${value}</strong><span>${label}</span></div>`).join("");
  $("run-results").innerHTML = summary.results.map((item) => `
    <article class="item">
      <header>
        <strong>${item.task_id}</strong>
        <span class="pill ${item.passed ? "ok" : item.error ? "bad" : ""}">${item.error ? "error" : item.passed ? "pass" : "fail"}</span>
      </header>
      <p>${item.prompt}</p>
      <p class="muted">Gold: ${item.gold ?? "—"} · score ${scoreText(item.score)}</p>
      <pre>${item.response ?? item.error ?? ""}</pre>
    </article>
  `).join("");
}

document.querySelectorAll(".nav").forEach((btn) => {
  btn.addEventListener("click", () => showView(btn.dataset.view));
});

$("btn-seed").addEventListener("click", async () => {
  try {
    hideBanner();
    const bundled = await api("/api/bundled-suites");
    for (const suite of bundled) {
      await api("/api/suites/import", {
        method: "POST",
        body: JSON.stringify({ bundled: suite.name, name: suite.name.replace(".jsonl", "").replaceAll("_", " ") }),
      });
    }
    if (state.models.length === 0) {
      const defaults = [
        { name: "GPT-4.1 mini", provider: "openai", model_id: "gpt-4.1-mini", api_key_env: "OPENAI_API_KEY" },
        { name: "Claude Sonnet", provider: "anthropic", model_id: "claude-sonnet-4-5", api_key_env: "ANTHROPIC_API_KEY" },
        { name: "Grok", provider: "xai", model_id: "grok-4", api_key_env: "XAI_API_KEY" },
        { name: "Local OpenAI-compatible", provider: "local", model_id: "llama3.2", base_url: "http://127.0.0.1:11434/v1", api_key_env: "LOCAL_API_KEY" },
      ];
      for (const model of defaults) {
        await api("/api/models", { method: "POST", body: JSON.stringify(model) });
      }
    }
    await refresh();
    banner("Bundled suites and default model slots are loaded.");
  } catch (err) {
    banner(err.message, "error");
  }
});

$("form-suite").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    await api("/api/suites", {
      method: "POST",
      body: JSON.stringify({ name: form.get("name"), description: form.get("description") }),
    });
    event.target.reset();
    await refresh();
  } catch (err) {
    banner(err.message, "error");
  }
});

$("form-task").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.currentSuite) return;
  const form = new FormData(event.target);
  try {
    await api(`/api/suites/${state.currentSuite.id}/tasks`, {
      method: "POST",
      body: JSON.stringify({
        prompt: form.get("prompt"),
        gold: form.get("gold") || null,
        grader: form.get("grader"),
        domain: form.get("domain") || "general",
      }),
    });
    event.target.reset();
    await openSuite(state.currentSuite.id);
    await refresh();
  } catch (err) {
    banner(err.message, "error");
  }
});

$("form-run").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.currentSuite) return;
  const form = new FormData(event.target);
  banner("Running evaluation against the registered provider…");
  try {
    const summary = await api("/api/runs", {
      method: "POST",
      body: JSON.stringify({ suite_id: state.currentSuite.id, model_id: form.get("model_id") }),
    });
    await refresh();
    await openRun(summary.run.id);
    banner(`Run ${summary.run.status}. Mean score ${scoreText(summary.mean_score)}.`);
  } catch (err) {
    banner(err.message, "error");
  }
});

$("form-model").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    await api("/api/models", {
      method: "POST",
      body: JSON.stringify({
        name: form.get("name"),
        provider: form.get("provider"),
        model_id: form.get("model_id"),
        base_url: form.get("base_url") || null,
        api_key_env: form.get("api_key_env") || null,
      }),
    });
    event.target.reset();
    await refresh();
  } catch (err) {
    banner(err.message, "error");
  }
});

document.body.addEventListener("click", async (event) => {
  const suiteBtn = event.target.closest("[data-suite]");
  const runBtn = event.target.closest("[data-run]");
  const annotateBtn = event.target.closest("[data-annotate]");
  try {
    if (suiteBtn) {
      showView("suites");
      await openSuite(suiteBtn.dataset.suite);
    }
    if (runBtn) await openRun(runBtn.dataset.run);
    if (annotateBtn) {
      const card = annotateBtn.closest(".review-card");
      const scoreRaw = card.querySelector("[name=score]").value;
      await api(`/api/results/${annotateBtn.dataset.annotate}/annotations`, {
        method: "POST",
        body: JSON.stringify({
          expert: card.querySelector("[name=expert]").value || "expert",
          verdict: card.querySelector("[name=verdict]").value,
          score: scoreRaw === "" ? null : Number(scoreRaw),
          corrected_answer: card.querySelector("[name=corrected_answer]").value || null,
          notes: card.querySelector("[name=notes]").value || "",
        }),
      });
      await refresh();
      banner("Annotation saved.");
    }
  } catch (err) {
    banner(err.message, "error");
  }
});

refresh().catch((err) => banner(err.message, "error"));
