const chatMessages = document.getElementById("chat-messages");
const chatForm = document.getElementById("chat-form");
const questionInput = document.getElementById("question-input");
const sendBtn = document.getElementById("send-btn");

const STEP_DELAY_MS = 320;

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function scrollToBottom() {
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

function formatPrice(value) {
  const num = Number(value);
  return num >= 1 ? `$${num.toFixed(2)}` : `$${num.toFixed(5)}`;
}

function formatSignedPct(value) {
  const num = Number(value);
  const sign = num > 0 ? "+" : "";
  return `${sign}${num}%`;
}

function formatStoch(stoch) {
  return `${Number(stoch.k).toFixed(2)} / ${Number(stoch.d).toFixed(2)}`;
}

function appendUserMessage(text) {
  const wrap = document.createElement("div");
  wrap.className = "msg msg-user";

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;

  wrap.appendChild(bubble);
  chatMessages.appendChild(wrap);
  scrollToBottom();
}

function createAgentMessageShell() {
  const wrap = document.createElement("div");
  wrap.className = "msg msg-agent";

  const trace = document.createElement("div");
  trace.className = "plan-trace";

  const header = document.createElement("div");
  header.className = "plan-header";

  const title = document.createElement("span");
  title.textContent = "Agent Fetch Plan";

  const status = document.createElement("span");
  status.className = "plan-status";
  status.textContent = "Planning...";

  header.append(title, status);

  const list = document.createElement("ul");
  list.className = "plan-list";

  const initialStep = document.createElement("li");
  initialStep.className = "plan-step active";
  initialStep.innerHTML = `<span class="step-icon">•</span><span>Parsing token & window...</span>`;
  list.appendChild(initialStep);

  trace.append(header, list);
  wrap.appendChild(trace);
  chatMessages.appendChild(wrap);
  scrollToBottom();

  return { wrap, status, list };
}

async function animatePlanSteps(shell, steps) {
  shell.list.innerHTML = "";
  shell.status.textContent = `0 / ${steps.length} fetched`;

  const rowEls = steps.map((stepText) => {
    const li = document.createElement("li");
    li.className = "plan-step";

    const icon = document.createElement("span");
    icon.className = "step-icon";
    icon.textContent = "•";

    const label = document.createElement("span");
    label.textContent = stepText;

    li.append(icon, label);
    shell.list.appendChild(li);
    return { li, icon };
  });

  scrollToBottom();

  for (let i = 0; i < rowEls.length; i++) {
    rowEls[i].li.classList.add("active");
    scrollToBottom();
    await sleep(STEP_DELAY_MS);

    rowEls[i].li.classList.remove("active");
    rowEls[i].li.classList.add("done");
    rowEls[i].icon.textContent = "✓";
    shell.status.textContent = `${i + 1} / ${steps.length} fetched`;
  }

  shell.status.textContent = "Plan complete";
}

function buildExplanationCard(data) {
  const card = document.createElement("article");
  card.className = "explain-card";

  const isUp = data.move_pct >= 0;
  const benchUp = data.benchmark.move_pct >= 0;

  // Header
  const top = document.createElement("div");
  top.className = "card-top";

  const tokenMeta = document.createElement("div");
  tokenMeta.className = "token-meta";

  const sym = document.createElement("span");
  sym.className = "token-symbol";
  sym.textContent = data.symbol;

  const name = document.createElement("span");
  name.className = "token-name";
  name.textContent = data.name;

  const win = document.createElement("span");
  win.className = "window-pill";
  win.textContent = `${data.window} window`;

  const isMock = String(data.source || "").toLowerCase().includes("mock");
  const sourceTag = document.createElement("span");
  sourceTag.className = isMock ? "badge badge-mock" : "badge badge-live";
  sourceTag.textContent = isMock ? "MOCK" : "LIVE";

  tokenMeta.append(sym, name, win, sourceTag);

  const moveBadge = document.createElement("div");
  moveBadge.className = `move-badge ${isUp ? "move-up" : "move-down"}`;
  moveBadge.textContent = formatSignedPct(data.move_pct);

  top.append(tokenMeta, moveBadge);

  // Metrics grid
  const grid = document.createElement("div");
  grid.className = "metrics-grid";

  const metrics = [
    {
      label: `Price (${data.window})`,
      value: `${formatPrice(data.price_from)} → ${formatPrice(data.price_to)}`,
      sub: "Window start → current",
      cls: "",
    },
    {
      label: `Volume Change (${data.window})`,
      value: formatSignedPct(data.volume_change_pct),
      sub: "Relative to prior window",
      cls: data.volume_change_pct >= 0 ? "val-up" : "val-down",
    },
    {
      label: "Stoch RSI (K / D)",
      value: `${formatStoch(data.stoch_before)} → ${formatStoch(data.stoch_after)}`,
      sub: "Before move → after move",
      cls: "",
    },
    {
      label: `Market Benchmark (${data.benchmark.symbol})`,
      value: `${data.benchmark.symbol} ${formatSignedPct(data.benchmark.move_pct)}`,
      sub: `Same ${data.window} window`,
      cls: benchUp ? "val-up" : "val-down",
    },
  ];

  metrics.forEach((m) => {
    const cell = document.createElement("div");
    cell.className = "metric";

    const label = document.createElement("div");
    label.className = "metric-label";
    label.textContent = m.label;

    const val = document.createElement("div");
    val.className = `metric-value ${m.cls}`.trim();
    val.textContent = m.value;

    const sub = document.createElement("div");
    sub.className = "metric-sub";
    sub.textContent = m.sub;

    cell.append(label, val, sub);
    grid.appendChild(cell);
  });

  // Narrative
  const narrative = document.createElement("div");
  narrative.className = "narrative-box";
  narrative.textContent = data.narrative;

  // Footer with CoinGecko attribution
  const footer = document.createElement("div");
  footer.className = "card-footer";

  const source = document.createElement("span");
  source.innerHTML = isMock
    ? `<strong>Data by CoinGecko</strong> · Mock snapshot`
    : `<strong>Data by CoinGecko</strong> · Live data · CoinGecko API`;

  const updated = document.createElement("span");
  updated.textContent = `Updated ${data.updated_at}`;

  footer.append(source, updated);

  card.append(top, grid, narrative, footer);
  return card;
}

function appendErrorCard(wrap, message) {
  const err = document.createElement("div");
  err.className = "error-card";
  err.textContent = message;
  wrap.appendChild(err);
  scrollToBottom();
}

async function askQuestion(question) {
  const trimmed = question.trim();
  if (!trimmed) return;

  sendBtn.disabled = true;
  questionInput.value = "";
  appendUserMessage(trimmed);

  const shell = createAgentMessageShell();

  try {
    const res = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: trimmed }),
    });

    const payload = await res.json();
    if (!res.ok) {
      shell.status.textContent = "Halted";
      appendErrorCard(shell.wrap, payload.detail || "Unable to answer that question.");
      return;
    }

    await animatePlanSteps(shell, payload.plan_steps || []);
    const card = buildExplanationCard(payload);
    shell.wrap.appendChild(card);
    scrollToBottom();
  } catch (err) {
    shell.status.textContent = "Error";
    appendErrorCard(shell.wrap, "Network error while contacting /api/ask.");
  } finally {
    sendBtn.disabled = false;
    questionInput.focus();
  }
}

chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  askQuestion(questionInput.value);
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    const q = chip.getAttribute("data-question");
    if (q) askQuestion(q);
  });
});