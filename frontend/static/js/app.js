// FocusAgent frontend logic — no framework, plain fetch + DOM updates.

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const post = (url, body) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) }).then((r) => r.json());

// ---------------- Tab navigation ----------------
$$(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => {
    $$(".nav-item").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const tab = btn.dataset.tab;
    $$(".tab-panel").forEach((p) => p.classList.add("hidden"));
    $(`#tab-${tab}`).classList.remove("hidden");
    if (tab === "dashboard") loadRecentNudges();
    if (tab === "history") loadHistory();
    if (tab === "analytics") loadML();
    if (tab === "settings") loadSettings();
  });
});

// ---------------- Charts (Chart.js, bundled locally) ----------------
const COLORS = { productive: "#3ECF8E", neutral: "#6B7280", distraction: "#FF6B6B", accent: "#F5C518", grid: "#2b2e38", text: "#9a9ca6" };
const charts = {};
if (typeof Chart !== "undefined") {
  Chart.defaults.color = COLORS.text;
  Chart.defaults.borderColor = COLORS.grid;
  Chart.defaults.font.family = "Inter, sans-serif";
  Chart.defaults.maintainAspectRatio = false;
  Chart.defaults.plugins.legend.labels.boxWidth = 10;
}

// Create the chart once, then just swap its data (no flicker on live refresh).
function drawChart(key, canvasId, config) {
  if (typeof Chart === "undefined") return;
  const canvas = $(canvasId);
  if (!canvas) return;
  if (charts[key]) {
    charts[key].data = config.data;
    charts[key].update("none");
    return;
  }
  config.options = Object.assign({ animation: false }, config.options || {});
  charts[key] = new Chart(canvas, config);
}

const clip = (text, n) => (text.length > n ? text.slice(0, n - 1) + "…" : text);
const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;

// ---------------- Monitor control ----------------
let isRunning = false;
let desktopPopupActive = false;
let soundEnabled = true;
let popupTimeoutSeconds = 20;

async function refreshStatus() {
  try {
    const res = await fetch("/api/status");
    const data = await res.json();
    isRunning = !!data.running;
    updateDashboard(data);
  } catch (e) {
    console.error("status error", e);
  }
}

function fmtMin(seconds) {
  return (seconds / 60).toFixed(1) + " min";
}

function updateDashboard(data) {
  const btn = $("#toggle-monitor-btn");
  if (data.running) {
    btn.textContent = "Stop Monitoring";
    btn.classList.add("stop");
  } else {
    btn.textContent = "Start Monitoring";
    btn.classList.remove("stop");
  }

  if (!data.running) {
    $("#current-window").textContent = "Not monitoring";
    $("#current-type-tag").textContent = "—";
    $("#streak-strip").classList.add("hidden");
    $("#timeline-empty").classList.remove("hidden");
    return;
  }
  desktopPopupActive = !!data.desktop_popup_active;

  $("#current-window").textContent = data.current_window || "Detecting…";
  const typeTagMap = { productive: "✅ Productive", neutral: "⚪ Neutral", distraction: "❌ Distraction" };
  const methodMap = { ml: "ML model", rules: "rules", override: "your preference", url_rule: "URL rule", default: "default" };
  const how = methodMap[data.current_method];
  $("#current-type-tag").textContent = (typeTagMap[data.current_type] || "—") + (how ? "  ·  " + how : "");

  $("#prod-score").textContent = (data.productivity_pct || 0) + "%";
  $("#session-length").textContent = "Session: " + Math.round(data.total_seconds / 60) + " min";

  $("#dist-time").textContent = fmtMin(data.distraction_seconds || 0);
  $("#current-streak").textContent = "Off-track streak: " + mmss(data.distraction_streak_seconds || 0);

  const total = data.total_seconds || 1;
  $("#bar-productive").style.width = ((data.productive_seconds / total) * 100) + "%";
  $("#bar-neutral").style.width = ((data.neutral_seconds / total) * 100) + "%";
  $("#bar-distraction").style.width = ((data.distraction_seconds / total) * 100) + "%";

  $("#legend-productive").textContent = fmtMin(data.productive_seconds || 0);
  $("#legend-neutral").textContent = fmtMin(data.neutral_seconds || 0);
  $("#legend-distraction").textContent = fmtMin(data.distraction_seconds || 0);

  updateStreakStrip(data);
  updateLiveCharts(data);
  handleNudge(data.last_nudge);
}

function updateStreakStrip(data) {
  const strip = $("#streak-strip");
  const streak = data.distraction_streak_seconds || 0;
  if (data.snoozed) {
    strip.className = "streak-strip snoozed";
    $("#streak-text").textContent = "Nudges are snoozed for a few minutes.";
  } else if (streak > 0) {
    strip.className = "streak-strip";
    const next = data.next_nudge_at_seconds;
    $("#streak-text").textContent = "Off-track for " + mmss(streak) +
      (next ? " · next nudge at " + mmss(next) : " · repeating reminders are on");
  } else {
    strip.classList.add("hidden");
  }
}

function updateLiveCharts(data) {
  const pts = data.timeline || [];
  $("#timeline-empty").classList.toggle("hidden", pts.length > 1);
  drawChart("timeline", "#chart-timeline", {
    type: "line",
    data: {
      labels: pts.map((p) => mmss(p.t)),
      datasets: [{ label: "Focus %", data: pts.map((p) => p.p), borderColor: COLORS.accent, backgroundColor: "rgba(245,197,24,0.12)",
                   fill: true, pointRadius: 0, tension: 0.25, borderWidth: 2 }],
    },
    options: { scales: { y: { min: 0, max: 100, ticks: { callback: (v) => v + "%" } }, x: { ticks: { maxTicksLimit: 6 } } },
               plugins: { legend: { display: false } } },
  });

  const tops = data.top_distractions || [];
  $("#live-distractions-empty").classList.toggle("hidden", tops.length > 0);
  drawChart("liveDistractions", "#chart-live-distractions", {
    type: "bar",
    data: { labels: tops.map((t) => clip(t.title, 30)), datasets: [{ data: tops.map((t) => +(t.seconds / 60).toFixed(1)), backgroundColor: COLORS.distraction, borderRadius: 4, maxBarThickness: 26 }] },
    options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { title: { display: true, text: "minutes" } } } },
  });
}

$("#toggle-monitor-btn").addEventListener("click", async () => {
  const btn = $("#toggle-monitor-btn");
  btn.disabled = true;
  try {
    if (isRunning) {
      await fetch("/api/monitor/stop", { method: "POST" });
      hideToast();
    } else {
      const goalMode = $("#goal-mode-select").value;
      await post("/api/monitor/start", { goal_mode: goalMode });
      // Asking for permission needs a click, so do it here. Only used when the desktop popup is off.
      if ("Notification" in window && Notification.permission === "default" && window.isSecureContext) {
        Notification.requestPermission();
      }
    }
  } finally {
    btn.disabled = false;
    refreshStatus();
  }
});

// ---------------- Gentle Nudge popup ----------------
// Two layers, so a nudge is never missed:
//  1. Desktop popup (Tkinter, shown by the backend) - visible even when this tab is hidden.
//  2. This in-dashboard popup - plus a browser notification / sound when the desktop popup is off.
let shownNudgeId = null;
let toastNudge = null;
let toastTimer = null;

function handleNudge(nudge) {
  if (!nudge) return;
  if (nudge.id !== shownNudgeId) {
    shownNudgeId = nudge.id;
    loadRecentNudges();
    if (!nudge.action && nudge.age_seconds < 90) showToast(nudge);
  } else if (nudge.action && toastNudge && toastNudge.id === nudge.id) {
    hideToast(); // answered on the desktop popup
    loadRecentNudges();
  }
}

const TOAST_TITLES = { low: "Gentle nudge", medium: "Time to refocus", high: "Let's get back on track" };

function showToast(nudge) {
  toastNudge = nudge;
  const toast = $("#nudge-toast");
  toast.dataset.severity = nudge.severity;
  $("#toast-title").textContent = TOAST_TITLES[nudge.severity] || "Gentle nudge";
  $("#toast-message").textContent = nudge.message;
  $("#toast-window").textContent = nudge.window ? "Now on: " + nudge.window : "";
  $("#toast-snooze").textContent = "Snooze";
  $("#toast-notme").classList.toggle("hidden", !!nudge.test);
  toast.classList.remove("hidden");

  // restart the countdown bar
  const bar = $("#toast-timer-bar");
  clearTimeout(toastTimer);
  bar.style.transition = "none";
  bar.style.transform = "scaleX(1)";
  void bar.offsetWidth;
  const ms = Math.max(popupTimeoutSeconds, 10) * 1000;
  bar.style.transition = `transform ${ms}ms linear`;
  bar.style.transform = "scaleX(0)";
  toastTimer = setTimeout(() => respondToNudge("timeout"), ms);

  if (!desktopPopupActive) {
    if (soundEnabled) beep();
    if (document.hidden && "Notification" in window && Notification.permission === "granted") {
      const n = new Notification("FocusAgent · " + (TOAST_TITLES[nudge.severity] || "Gentle nudge"), { body: nudge.message });
      n.onclick = () => { window.focus(); n.close(); };
    }
  }
  document.title = "● Nudge — FocusAgent";
}

function hideToast() {
  clearTimeout(toastTimer);
  $("#nudge-toast").classList.add("hidden");
  toastNudge = null;
  document.title = "FocusAgent — Privacy-First Productivity Agent";
}

async function respondToNudge(action) {
  const nudge = toastNudge;
  hideToast();
  if (!nudge || nudge.test || nudge.id == null) return;
  // a self-closing popup only needs recording when the desktop popup isn't doing it
  if (action === "timeout" && desktopPopupActive) return;
  try {
    await post(`/api/nudge/${nudge.id}/action`, { action });
  } catch (e) {
    console.error("nudge action error", e);
  }
  loadRecentNudges();
}

$("#toast-ack").addEventListener("click", () => respondToNudge("ack"));
$("#toast-snooze").addEventListener("click", () => respondToNudge("snooze"));
$("#toast-notme").addEventListener("click", () => respondToNudge("not_distraction"));
$("#toast-close").addEventListener("click", () => respondToNudge("timeout"));
$("#nudge-toast").addEventListener("mouseenter", () => {
  // pause the auto-close while the mouse is over the popup
  clearTimeout(toastTimer);
  const bar = $("#toast-timer-bar");
  bar.style.transition = "none";
});
$("#nudge-toast").addEventListener("mouseleave", () => {
  if (!toastNudge) return;
  const bar = $("#toast-timer-bar");
  bar.style.transition = "transform 8000ms linear";
  bar.style.transform = "scaleX(0)";
  toastTimer = setTimeout(() => respondToNudge("timeout"), 8000);
});

function beep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.value = 660;
    gain.gain.setValueAtTime(0.0001, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.12, ctx.currentTime + 0.03);
    gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.5);
    osc.connect(gain); gain.connect(ctx.destination);
    osc.start(); osc.stop(ctx.currentTime + 0.55);
  } catch (e) { /* audio blocked - ignore */ }
}

const ACTION_LABELS = { ack: "went back to work", snooze: "snoozed", not_distraction: "marked “not a distraction”", timeout: "no response" };

async function loadRecentNudges() {
  try {
    const rows = await (await fetch("/api/nudges?limit=6")).json();
    const list = $("#recent-nudges");
    if (!rows.length) { list.innerHTML = '<li class="empty-msg">No nudges yet.</li>'; return; }
    list.innerHTML = rows.map((n) => `
      <li>
        <span class="sev-chip sev-${esc(n.severity)}">${esc(n.severity)}</span>
        <span class="msg" title="${esc(n.message)}">${esc(n.message)}</span>
        <span class="when">${esc(ACTION_LABELS[n.action] || "waiting")} · ${new Date(n.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
      </li>`).join("");
  } catch (e) { console.error("nudges error", e); }
}

// ---------------- ML analytics ----------------
async function loadML() {
  loadAnalytics();
  loadClassifierCard();
  try {
    const res = await fetch("/api/ml");
    const data = await res.json();

    $("#sessions-analyzed-badge").textContent = data.sessions_analyzed + " sessions analyzed";

    // Anomaly
    const anomaly = data.model_1_anomaly;
    const box = $("#anomaly-box");
    if (anomaly.ready) {
      box.textContent = anomaly.anomaly ? "⚠️ " + anomaly.msg : "✓ " + anomaly.msg;
      box.className = "status-box " + (anomaly.anomaly ? "status-alert" : "status-ok");
    } else {
      box.textContent = anomaly.msg;
      box.className = "status-box status-neutral";
    }

    // Trend
    const trend = data.model_2_trend;
    if (trend.ready) {
      const arrowMap = { UP: ["📈", "status-ok"], DOWN: ["📉", "status-alert"], STABLE: ["→", "status-neutral"] };
      const [arrow] = arrowMap[trend.direction] || ["→"];
      $("#trend-arrow").textContent = arrow;
      $("#trend-label").textContent =
        trend.direction === "UP" ? "Productivity is improving" :
        trend.direction === "DOWN" ? "Productivity is declining" : "Productivity is stable";
      $("#trend-current").textContent = trend.current;
      $("#trend-predicted").textContent = trend.predicted;
    } else {
      $("#trend-label").textContent = trend.msg;
      $("#trend-current").textContent = "--";
      $("#trend-predicted").textContent = "--";
    }

    // Patterns
    const patternList = $("#pattern-list");
    const patterns = data.model_3_patterns;
    if (patterns.ready && patterns.patterns.length) {
      patternList.innerHTML = patterns.patterns.map(p =>
        `<div class="pattern-row"><span class="p-label">${p.label}</span><span class="p-count">${p.sessions} sessions · ${p.avg_productivity}% avg</span></div>`
      ).join("");
    } else {
      patternList.innerHTML = `<span class="empty-msg">${patterns.msg || "Not enough data yet"}</span>`;
    }

  } catch (e) {
    console.error("ml error", e);
  }
}


// ---------------- Analytics charts + insights ----------------
async function loadAnalytics() {
  try {
    const d = await (await fetch("/api/analytics/summary")).json();

    // productivity per session (+ predicted next)
    const labels = d.sessions.map((s) => "#" + s.id);
    const values = d.sessions.map((s) => s.rate);
    $("#sessions-empty").classList.toggle("hidden", d.sessions.length > 0);
    const predicted = d.predicted_next;
    drawChart("sessions", "#chart-sessions", {
      type: "line",
      data: {
        labels: predicted != null ? labels.concat("next") : labels,
        datasets: [
          { label: "Productivity %", data: values, borderColor: COLORS.productive, backgroundColor: "rgba(62,207,142,0.12)", fill: true, tension: 0.25, pointRadius: 3 },
          ...(predicted != null ? [{ label: "Predicted", data: values.map(() => null).concat(predicted).map((v, i, a) => (i === a.length - 2 ? values[values.length - 1] : v)),
            borderColor: COLORS.accent, borderDash: [6, 4], pointRadius: 4, fill: false }] : []),
        ],
      },
      options: { scales: { y: { min: 0, max: 100, ticks: { callback: (v) => v + "%" } } }, plugins: { legend: { display: predicted != null } } },
    });

    // last 7 days, stacked
    drawChart("daily", "#chart-daily", {
      type: "bar",
      data: {
        labels: d.daily.map((x) => new Date(x.date + "T00:00").toLocaleDateString([], { weekday: "short" })),
        datasets: [
          { label: "Productive", data: d.daily.map((x) => x.productive), backgroundColor: COLORS.productive },
          { label: "Neutral", data: d.daily.map((x) => x.neutral), backgroundColor: COLORS.neutral },
          { label: "Distraction", data: d.daily.map((x) => x.distraction), backgroundColor: COLORS.distraction },
        ],
      },
      options: { scales: { x: { stacked: true }, y: { stacked: true, title: { display: true, text: "minutes" } } } },
    });

    // focus by hour of day
    $("#hours-empty").classList.toggle("hidden", d.by_hour.length > 0);
    drawChart("hours", "#chart-hours", {
      type: "bar",
      data: { labels: d.by_hour.map((h) => String(h.hour).padStart(2, "0") + ":00"),
              datasets: [{ data: d.by_hour.map((h) => h.avg_rate), backgroundColor: COLORS.accent, borderRadius: 4 }] },
      options: { plugins: { legend: { display: false } }, scales: { y: { min: 0, max: 100, ticks: { callback: (v) => v + "%" } } } },
    });

    // biggest distractions overall
    $("#top-empty").classList.toggle("hidden", d.top_distractions.length > 0);
    drawChart("topDistractions", "#chart-top-distractions", {
      type: "bar",
      data: { labels: d.top_distractions.map((t) => clip(t.window_title || "(untitled)", 30)),
              datasets: [{ data: d.top_distractions.map((t) => +(t.seconds / 60).toFixed(1)), backgroundColor: COLORS.distraction, borderRadius: 4, maxBarThickness: 26 }] },
      options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { title: { display: true, text: "minutes" } } } },
    });

    $("#insights-list").innerHTML = d.insights.map((i) => `<li>${esc(i)}</li>`).join("");
  } catch (e) {
    console.error("analytics error", e);
  }
}

// ---------------- Local classifier card ----------------
async function loadClassifierCard() {
  try {
    const info = await (await fetch("/api/classifier/info?benchmark=1")).json();
    $("#classifier-model").textContent = `${info.model} · ${info.training_samples} training titles · runs on this device`;
    const b = info.cv_accuracy_on_seed_data;
    $("#classifier-bench").textContent = b
      ? `Cross-validated on the built-in training titles: Naive Bayes ${b.naive_bayes}% vs Decision Tree ${b.decision_tree}%. ` +
        "This is a sanity check on the seed data, not a guarantee for every window you will open."
      : "";
  } catch (e) { console.error("classifier info error", e); }
}

$("#try-btn").addEventListener("click", async () => {
  const title = $("#try-title").value.trim();
  if (!title) return;
  const r = await post("/api/classifier/test", { title, process: "chrome.exe" });
  const names = { productive: "Productive (on-track)", neutral: "Neutral", distraction: "Distraction (off-track)" };
  const how = { ml: "ML model", rules: "keyword rule", override: "your saved preference", url_rule: "URL rule", default: "default" }[r.method] || r.method;
  const box = $("#try-result");
  box.className = "status-box " + (r.label === "productive" ? "status-ok" : r.label === "distraction" ? "status-alert" : "status-neutral");
  box.textContent = `${names[r.label]} · decided by ${how}` + (r.method === "ml" ? ` · ${Math.round(r.confidence * 100)}% confident` : "");
});
$("#try-title").addEventListener("keydown", (e) => { if (e.key === "Enter") $("#try-btn").click(); });

// ---------------- History ----------------
async function loadHistory() {
  try {
    const res = await fetch("/api/history");
    const sessions = await res.json();
    const body = $("#history-body");
    if (!sessions.length) {
      body.innerHTML = `<tr><td colspan="7" class="empty-msg">No sessions recorded yet.</td></tr>`;
      return;
    }
    body.innerHTML = sessions.map((s, i) => `
      <tr>
        <td>${s.id}</td>
        <td>${new Date(s.start_time).toLocaleString()}</td>
        <td>${s.goal_mode}</td>
        <td>${(s.productive_seconds / 60).toFixed(1)} min</td>
        <td>${(s.distraction_seconds / 60).toFixed(1)} min</td>
        <td class="score-cell">${s.productivity_rate}%</td>
        <td>${s.source}</td>
      </tr>`).join("");
  } catch (e) {
    console.error("history error", e);
  }
}
$("#refresh-history-btn").addEventListener("click", loadHistory);

// ---------------- Settings ----------------
async function loadSettings() {
  try {
    const res = await fetch("/api/settings");
    const s = await res.json();
    $("#setting-goal-mode").value = s.goal_mode;
    $("#setting-interval").value = s.check_interval_seconds;
    $("#setting-low").value = s.low_threshold_seconds;
    $("#setting-medium").value = s.medium_threshold_seconds;
    $("#setting-high").value = s.high_threshold_seconds;
    $("#setting-snooze").value = s.snooze_minutes;
    $("#setting-repeat").value = s.repeat_nudge_seconds;
    $("#setting-popup-timeout").value = s.popup_timeout_seconds;
    $("#setting-desktop-popup").checked = s.desktop_popup === "1";
    $("#setting-sound").checked = s.nudge_sound === "1";
    soundEnabled = s.nudge_sound === "1";
    popupTimeoutSeconds = Number(s.popup_timeout_seconds) || 20;
    loadLearned();
  } catch (e) {
    console.error("settings error", e);
  }
}

async function loadLearned() {
  try {
    const info = await (await fetch("/api/classifier/info")).json();
    const list = $("#learned-list");
    const prefs = info.learned_preferences || [];
    if (!prefs.length) { list.innerHTML = '<li class="empty-msg">Nothing yet.</li>'; return; }
    list.innerHTML = prefs.map((p) => `
      <li><span class="msg"><b>${esc(p.pattern)}</b> counts as on-track</span>
      <button class="rm" data-pattern="${esc(p.pattern)}">Remove</button></li>`).join("");
    list.querySelectorAll(".rm").forEach((b) => b.addEventListener("click", async () => {
      await post("/api/classifier/overrides/delete", { pattern: b.dataset.pattern });
      loadLearned();
    }));
  } catch (e) { console.error("learned error", e); }
}

$("#save-settings-btn").addEventListener("click", async () => {
  const payload = {
    goal_mode: $("#setting-goal-mode").value,
    check_interval_seconds: $("#setting-interval").value,
    low_threshold_seconds: $("#setting-low").value,
    medium_threshold_seconds: $("#setting-medium").value,
    high_threshold_seconds: $("#setting-high").value,
    snooze_minutes: $("#setting-snooze").value,
    repeat_nudge_seconds: $("#setting-repeat").value,
    popup_timeout_seconds: $("#setting-popup-timeout").value,
    desktop_popup: $("#setting-desktop-popup").checked ? "1" : "0",
    nudge_sound: $("#setting-sound").checked ? "1" : "0",
  };
  await post("/api/settings", payload);
  soundEnabled = payload.nudge_sound === "1";
  popupTimeoutSeconds = Number(payload.popup_timeout_seconds) || 20;
  const msg = $("#settings-saved-msg");
  msg.textContent = isRunning ? "Saved ✓ — applies from your next session" : "Saved ✓";
  msg.classList.remove("hidden");
  setTimeout(() => msg.classList.add("hidden"), 2500);
});

$$(".test-nudge-btn").forEach((b) => b.addEventListener("click", async () => {
  const r = await post("/api/nudge/test", { severity: b.dataset.severity });
  showToast(r.nudge);
  const note = $("#test-nudge-note");
  note.classList.toggle("hidden", r.desktop_popup_shown);
  if (!r.desktop_popup_shown) {
    note.textContent = r.desktop_popup_error || "The desktop popup is switched off in the settings above.";
  }
}));

// ---------------- Detection mode pill ----------------
async function loadSystemInfo() {
  try {
    const res = await fetch("/api/system-info");
    const info = await res.json();
    const label = $("#detection-label");
    const pill = $("#detection-pill");
    if (info.real_detection_available) {
      label.textContent = "Native detection (" + info.platform + ")";
    } else {
      label.textContent = "Simulation mode (demo)";
      pill.querySelector(".dot").style.background = "#F5C518";
      pill.querySelector(".dot").style.boxShadow = "0 0 6px #F5C518";
    }
  } catch (e) {
    console.error("system-info error", e);
  }
}

// ---------------- Init ----------------
(async function init() {
  try {
    const s = await (await fetch("/api/settings")).json();
    soundEnabled = s.nudge_sound === "1";
    popupTimeoutSeconds = Number(s.popup_timeout_seconds) || 20;
  } catch (e) { /* defaults are fine */ }
  loadSystemInfo();
  loadRecentNudges();
  refreshStatus();
  setInterval(refreshStatus, 2000);
})();
