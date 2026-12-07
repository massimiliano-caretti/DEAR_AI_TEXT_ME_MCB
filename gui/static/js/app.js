/*
==============================================================================
|| NAME     : gui/static/js/app.js
|| FUNCTION : Behaviour of the optional GUI: calls the JSON API, follows the
||            live inbox over server-sent events, renders the conversation,
||            measures latency, and reports structured errors. No dependencies.
==============================================================================
*/

/* **************************************************************************
 * CONSTANTS AND DOM LOOKUPS
 * ************************************************************************** */
const CSRF = { "x-dear-ai-gui": "1" };
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const ui = {
  version: $("#version"),
  connection: $("#connection"),
  live: $("#live"),
  liveLabel: $("#live-label"),
  banner: $("#setup-banner"),
  bannerMessage: $("#setup-message"),
  timeline: $("#timeline"),
  empty: $("#empty-state"),
  activity: $("#activity"),
  config: $("#config"),
  toasts: $("#toasts"),
  template: $("#tpl-message"),
};

/** Incoming messages already shown, by message id (SSE and /api/ask both report them). */
const shownIncoming = new Map();
let events = null;
let reconnectDelay = 1000;

/* **************************************************************************
 * API CLIENT
 * Every call is timed; library errors arrive as {"error": {...}} envelopes.
 * ************************************************************************** */
class ApiError extends Error {
  constructor(envelope, status) {
    super(envelope.message || `HTTP ${status}`);
    this.envelope = envelope;
    this.status = status;
  }
}

async function api(path, { method = "GET", json, form, label } = {}) {
  const init = { method, headers: { ...CSRF } };
  if (json !== undefined) {
    init.headers["content-type"] = "application/json";
    init.body = JSON.stringify(json);
  } else if (form !== undefined) {
    init.body = form;
  }
  const started = performance.now();
  let ok = false;
  try {
    const response = await fetch(path, init);
    const body = await response.json().catch(() => ({}));
    if (!response.ok || body.error) {
      throw new ApiError(
        body.error || { code: "HTTP_" + response.status, message: response.statusText },
        response.status,
      );
    }
    ok = true;
    return body;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError({ code: "NETWORK", message: "The GUI server is unreachable." }, 0);
  } finally {
    if (label) recordActivity(label, performance.now() - started, ok);
  }
}

/* **************************************************************************
 * STATUS PANEL
 * ************************************************************************** */
function setConnection(state, label) {
  ui.connection.dataset.state = state;
  $(".pill__label", ui.connection).textContent = label;
}

function setFact(id, value) {
  $(id).textContent = value === undefined || value === null || value === "" ? "—" : String(value);
}

async function refreshStatus({ quiet = false } = {}) {
  if (!quiet) setConnection("checking", "Checking…");
  try {
    const status = await api("/api/status");
    ui.version.textContent = "v" + status.version;
    if (!status.ok) {
      const error = status.error || {};
      setConnection("error", error.code || "Error");
      ui.banner.hidden = error.code !== "CONFIGURATION";
      ui.bannerMessage.textContent = error.message || "";
      ["#f-backend", "#f-bot", "#f-chat", "#f-poller", "#f-counts"].forEach((id) => setFact(id));
      if (!quiet && error.code !== "CONFIGURATION") toast(error);
      return;
    }
    ui.banner.hidden = true;
    const channel = status.channel || {};
    const inbound = status.inbound || {};
    const bot = channel.bot_username ? "@" + channel.bot_username : channel.echo ? "echo bot" : "";
    setConnection("ok", `${channel.backend} · ${bot || channel.chat_id}`);
    setFact("#f-backend", channel.backend);
    setFact("#f-bot", bot);
    setFact("#f-chat", channel.chat_id);
    setFact("#f-poller", inbound.running ? `running · ${inbound.subscribers} listener(s)` : "idle");
    setFact("#f-counts", `${inbound.delivered ?? 0} / ${inbound.unread ?? 0}`);
    ui.config.textContent = JSON.stringify(status.config, null, 2);
    if (!events) openEvents();
  } catch (error) {
    setConnection("error", "Offline");
    if (!quiet) toast(error.envelope);
  }
}

/* **************************************************************************
 * LIVE INBOX (SERVER-SENT EVENTS)
 * Reconnects with exponential back-off; stops on configuration errors.
 * ************************************************************************** */
function setLive(state, label) {
  ui.live.dataset.state = state;
  ui.liveLabel.textContent = label;
}

function openEvents() {
  events = new EventSource("/api/events");
  setLive("off", "Connecting…");
  events.addEventListener("ready", () => {
    reconnectDelay = 1000;
    setLive("on", "Listening");
  });
  events.addEventListener("message", (event) => renderIncoming(JSON.parse(event.data)));
  events.addEventListener("failure", (event) => {
    const error = JSON.parse(event.data);
    closeEvents();
    setLive("error", error.code);
    toast(error);
    if (error.retryable) scheduleReconnect();
  });
  events.onerror = () => {
    closeEvents();
    setLive("error", "Disconnected");
    scheduleReconnect();
  };
}

function closeEvents() {
  if (events) events.close();
  events = null;
}

function scheduleReconnect() {
  setTimeout(() => { if (!events) refreshStatus({ quiet: true }); }, reconnectDelay);
  reconnectDelay = Math.min(reconnectDelay * 2, 30000);
}

/* **************************************************************************
 * TIMELINE RENDERING
 * Text is always inserted with textContent: replies are never parsed as HTML.
 * ************************************************************************** */
function bubble({ direction, chip, chipKind, time, id, sender }) {
  ui.empty.hidden = true;
  const node = ui.template.content.firstElementChild.cloneNode(true);
  node.classList.add(direction === "out" ? "msg--out" : "msg--in");
  const chipNode = $(".chip", node);
  chipNode.textContent = chip;
  if (chipKind) chipNode.classList.add("chip--" + chipKind);
  const when = time ? new Date(time) : new Date();
  const timeNode = $("time", node);
  timeNode.dateTime = when.toISOString();
  timeNode.textContent = (sender ? sender + " · " : "") + when.toLocaleTimeString();
  const hasId = typeof id === "number";
  $(".msg__id", node).textContent = hasId ? "#" + id : "";
  // Ids grow per chat, so they give the true order: a reply pushed over SSE
  // can arrive before the HTTP response of the message that triggered it.
  const later = hasId
    ? $$(".msg[data-id]", ui.timeline).find((other) => Number(other.dataset.id) > id)
    : undefined;
  if (hasId) node.dataset.id = String(id);
  ui.timeline.insertBefore(node, later || null);
  node.scrollIntoView({ block: "end", behavior: "smooth" });
  return node;
}

function renderOutgoingText(text, id, chip = "sent", chipKind) {
  const node = bubble({ direction: "out", chip, chipKind, id });
  $(".msg__body", node).textContent = text;
  return node;
}

function renderOutgoingUpload(kind, file, caption, id) {
  const node = bubble({ direction: "out", chip: kind, id });
  const body = $(".msg__body", node);
  if (kind === "image") {
    const img = document.createElement("img");
    img.alt = file.name;
    img.src = URL.createObjectURL(file);
    img.onload = () => URL.revokeObjectURL(img.src);
    body.append(img);
  } else {
    const label = document.createElement("span");
    label.className = "msg__file";
    label.textContent = `📄 ${file.name} · ${formatBytes(file.size)}`;
    body.append(label);
  }
  if (caption) {
    const cap = document.createElement("div");
    cap.className = "msg__caption";
    cap.textContent = caption;
    body.append(cap);
  }
}

function renderIncoming(message) {
  if (shownIncoming.has(message.message_id)) return shownIncoming.get(message.message_id);
  const node = bubble({
    direction: "in", chip: "reply", chipKind: "reply",
    time: message.sent_at, id: message.message_id, sender: message.sender,
  });
  $(".msg__body", node).textContent = message.text;
  shownIncoming.set(message.message_id, node);
  return node;
}

function formatBytes(bytes) {
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes, unit = 0;
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit += 1; }
  return `${value.toFixed(unit ? 1 : 0)} ${units[unit]}`;
}

/* **************************************************************************
 * ACTIVITY PANEL AND TOASTS
 * ************************************************************************** */
const activityLog = [];

function recordActivity(label, ms, ok) {
  activityLog.unshift({ label, ms, ok });
  activityLog.length = Math.min(activityLog.length, 30);
  const scale = Math.max(...activityLog.map((entry) => entry.ms), 1);
  ui.activity.replaceChildren(...activityLog.map((entry) => {
    const li = document.createElement("li");
    const op = document.createElement("span");
    op.className = "op" + (entry.ok ? "" : " op--error");
    op.textContent = entry.label + (entry.ok ? "" : " ✕");
    const ms = document.createElement("span");
    ms.className = "ms";
    ms.textContent = entry.ms.toFixed(0);
    const bar = document.createElement("div");
    bar.className = "bar";
    const fill = document.createElement("span");
    fill.style.width = Math.max(2, (entry.ms / scale) * 100) + "%";
    if (!entry.ok) fill.className = "bad";
    bar.append(fill);
    li.append(op, ms, bar);
    return li;
  }));
}

function toast(envelope, kind = "error") {
  if (!envelope) return;
  const node = document.createElement("div");
  node.className = "toast toast--" + kind;
  node.setAttribute("role", kind === "error" ? "alert" : "status");
  if (envelope.code) {
    const code = document.createElement("div");
    code.className = "toast__code";
    code.textContent = envelope.code + (envelope.retryable ? " · retryable" : "");
    node.append(code);
  }
  const message = document.createElement("div");
  message.textContent = envelope.message || String(envelope);
  node.append(message);
  const hint = envelope.details && envelope.details.hint;
  if (hint) {
    const hintNode = document.createElement("div");
    hintNode.className = "toast__hint";
    hintNode.textContent = hint;
    node.append(hintNode);
  }
  ui.toasts.append(node);
  setTimeout(() => node.remove(), kind === "error" ? 9000 : 4000);
}

/* **************************************************************************
 * OPERATIONS
 * One handler per composer form; each disables its button while running.
 * ************************************************************************** */
const operations = {
  async text(form) {
    const input = $("#text-input");
    const text = input.value;
    const result = await api("/api/send/text", { method: "POST", json: { text }, label: "send_text" });
    renderOutgoingText(text, result.message_id);
    input.value = "";
  },

  async ask(form) {
    const input = $("#ask-input");
    const question = input.value;
    const timeout = Number($("#ask-timeout").value);
    const node = renderOutgoingText(question, undefined, "ask", "ask");
    const stopCountdown = countdown(node, timeout);
    input.value = "";
    try {
      const result = await api("/api/ask", { method: "POST", json: { question, timeout }, label: "ask" });
      if (result.answered) {
        const answer = renderIncoming(result.reply);
        answer.classList.add("msg--answer");
        const chip = $(".chip", answer);
        chip.textContent = "answer";
        chip.className = "chip chip--answer";
      } else {
        toast({ message: `No reply within ${timeout} s.` }, "info");
      }
    } finally {
      stopCountdown();
    }
  },

  async image(form) { await upload("image", form); },
  async file(form) { await upload("file", form); },
};

async function upload(kind, form) {
  const input = $("input[type=file]", form);
  const file = input.files[0];
  if (!file) throw new ApiError({ code: "INVALID_INPUT", message: "Choose a file first." }, 400);
  const caption = $(".caption", form).value.trim();
  const data = new FormData();
  data.append("file", file, file.name);
  if (caption) data.append("caption", caption);
  const result = await api(`/api/send/${kind}`, { method: "POST", form: data, label: "send_" + kind });
  renderOutgoingUpload(kind, file, caption, result.message_id);
  form.reset();
  syncDrop($(".drop", form));
}

function countdown(node, seconds) {
  const wait = document.createElement("div");
  wait.className = "wait";
  const label = document.createElement("span");
  const bar = document.createElement("div");
  bar.className = "wait__bar";
  const fill = document.createElement("div");
  fill.className = "wait__fill";
  bar.append(fill);
  wait.append(label, bar);
  $(".msg__bubble", node).append(wait);
  const deadline = Date.now() + seconds * 1000;
  const tick = () => {
    const left = Math.max(0, deadline - Date.now());
    label.textContent = `Waiting for a reply · ${Math.ceil(left / 1000)} s`;
    fill.style.transform = `scaleX(${left / (seconds * 1000)})`;
  };
  tick();
  const timer = setInterval(tick, 250);
  return () => { clearInterval(timer); wait.remove(); };
}

async function submit(form) {
  const button = $("button[type=submit]", form);
  if (button.disabled) return;
  button.disabled = true;
  try {
    await operations[form.dataset.op](form);
  } catch (error) {
    toast(error.envelope || { code: "INTERNAL", message: String(error) });
    if (error.envelope && error.envelope.code === "CONFIGURATION") refreshStatus();
  } finally {
    button.disabled = false;
  }
}

/* **************************************************************************
 * INTERACTION: TABS, DRAG AND DROP, SHORTCUTS, THEME
 * ************************************************************************** */
function selectTab(name) {
  $$(".tab").forEach((tab) => {
    const active = tab.dataset.tab === name;
    tab.setAttribute("aria-selected", String(active));
    $("#pane-" + tab.dataset.tab).hidden = !active;
  });
  const field = $(`#pane-${name} textarea, #pane-${name} input[type=file]`);
  if (field && field.tagName === "TEXTAREA") field.focus();
}

function syncDrop(drop) {
  const input = $("input[type=file]", drop);
  const file = input.files[0];
  drop.dataset.filled = String(Boolean(file));
  $(".drop__text", drop).textContent = file
    ? `${file.name} · ${formatBytes(file.size)}`
    : drop.dataset.accept === "image" ? "Drop an image or browse" : "Drop any file or browse";
}

function wireDrop(drop) {
  const input = $("input[type=file]", drop);
  input.addEventListener("change", () => syncDrop(drop));
  ["dragenter", "dragover"].forEach((type) => drop.addEventListener(type, (event) => {
    event.preventDefault();
    drop.dataset.drag = "true";
  }));
  ["dragleave", "drop"].forEach((type) => drop.addEventListener(type, () => { drop.dataset.drag = "false"; }));
  drop.addEventListener("drop", (event) => {
    event.preventDefault();
    if (event.dataTransfer.files.length) {
      input.files = event.dataTransfer.files;
      syncDrop(drop);
    }
  });
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem("dear-ai-theme", theme); } catch { /* storage disabled */ }
}

function init() {
  let theme = null;
  try { theme = localStorage.getItem("dear-ai-theme"); } catch { /* storage disabled */ }
  applyTheme(theme || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"));
  $("#theme-toggle").addEventListener("click", () =>
    applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));

  $$(".tab").forEach((tab) => tab.addEventListener("click", () => selectTab(tab.dataset.tab)));
  $$("form.pane").forEach((form) => form.addEventListener("submit", (event) => {
    event.preventDefault();
    submit(form);
  }));
  $$(".drop").forEach(wireDrop);
  $("#refresh").addEventListener("click", () => refreshStatus());

  document.addEventListener("keydown", (event) => {
    const typing = /^(TEXTAREA|INPUT|SELECT)$/.test(event.target.tagName);
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      const form = event.target.closest && event.target.closest("form.pane");
      if (form) { event.preventDefault(); submit(form); }
      return;
    }
    if (typing || event.altKey || event.ctrlKey || event.metaKey) return;
    const tabs = { 1: "text", 2: "ask", 3: "image", 4: "file" };
    if (tabs[event.key]) { event.preventDefault(); selectTab(tabs[event.key]); }
    if (event.key === "/") {
      event.preventDefault();
      const pane = $(".pane:not([hidden])");
      const field = $("textarea, .caption", pane);
      if (field) field.focus();
    }
  });

  refreshStatus();
  setInterval(() => { if (document.visibilityState === "visible") refreshStatus({ quiet: true }); }, 30000);
}

init();
