/* STELA HUD Engine: 60 FPS Optical Core + Real Telemetry + Selective Click-Through */
(() => {
  const params = new URLSearchParams(window.location.search);
  const token = params.get("token") || sessionStorage.getItem("stela_token") || "";
  if (token) sessionStorage.setItem("stela_token", token);

  const AWAKEN_SPECS = {
    normal:    { name: "Normal",    accent: "#5abeff", rgb: "90,190,255",  focus: "Standby & restrained HUD",     fps: 60 },
    nova:      { name: "Nova",      accent: "#facc15", rgb: "250,204,21",  focus: "Planning the day",             fps: 60 },
    tide:      { name: "Tide",      accent: "#2dd4bf", rgb: "45,212,191",  focus: "Research and reading",         fps: 60 },
    ember:     { name: "Ember",     accent: "#f59e0b", rgb: "245,158,11",  focus: "Coding and building",          fps: 60 },
    frost:     { name: "Frost",     accent: "#a5f3fc", rgb: "165,243,252", focus: "Focus: mute non-urgent alerts",fps: 60 },
    verdant:   { name: "Verdant",   accent: "#10b981", rgb: "16,185,129",  focus: "Breaks & wellbeing reminders", fps: 60 },
    volt:      { name: "Volt",      accent: "#d8b4fe", rgb: "216,180,254", focus: "Computer control & cursor",    fps: 60 },
    eclipse:   { name: "Eclipse",   accent: "#cbd5e1", rgb: "203,213,225", focus: "Recording/gaming: minimal",    fps: 30 },
    celestial: { name: "Celestial", accent: "#a5b4fc", rgb: "165,180,252", focus: "Full overview of commitments", fps: 60 },
  };

  const state = {
    view: "hud", // "hud" | "ambient"
    awakening: "normal",
    deepFocus: false,
    reducedMotion: false,
    quietMode: false,
    telemetry: null,
    coreHistory: [],
    micActive: false,
    micLevel: 0,
    ccTab: "keys",
    gazeX: 0,
    gazeY: 0,
  };

  const $ = (id) => document.getElementById(id);

  // ---------- Procedural Audio Synthesizer (Original, Zero Copyrighted Audio) ----------
  let audioCtx = null;
  function playTone(freq, dur = 0.12, type = "sine", gainVal = 0.06, slideTo = null) {
    if (state.quietMode) return;
    try {
      audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
      if (audioCtx.state === "suspended") audioCtx.resume();
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, audioCtx.currentTime);
      if (slideTo) osc.frequency.exponentialRampToValueAtTime(slideTo, audioCtx.currentTime + dur);
      gain.gain.setValueAtTime(gainVal, audioCtx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + dur);
      osc.connect(gain);
      gain.connect(audioCtx.destination);
      osc.start();
      osc.stop(audioCtx.currentTime + dur);
    } catch (_) {}
  }

  function playCue(kind) {
    if (kind === "awaken") { playTone(320, 0.22, "triangle", 0.05, 640); setTimeout(() => playTone(640, 0.24, "sine", 0.04, 880), 90); }
    else if (kind === "rest") playTone(480, 0.18, "sine", 0.05, 220);
    else if (kind === "ok") playTone(580, 0.11, "sine", 0.045, 760);
    else if (kind === "err") playTone(210, 0.16, "sawtooth", 0.03, 140);
    else playTone(720, 0.05, "sine", 0.025);
  }

  // ---------- Authenticated Local API ----------
  async function api(path, method = "GET", body = null) {
    const headers = { "Content-Type": "application/json" };
    if (token) headers["Authorization"] = `Bearer ${token}`;
    const res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : null });
    return await res.json();
  }

  // ---------- Selective Click-Through Bridge for StelaShell.exe ----------
  let lastHitJson = "";
  function reportInteractiveRects() {
    if (!window.chrome || !window.chrome.webview) return;
    const els = document.querySelectorAll(".interactive");
    const rects = [];
    for (const el of els) {
      if (el.classList.contains("hidden") || el.offsetParent === null) continue;
      if (state.view === "ambient" && el.id !== "ambient-orb") continue;
      if (state.view === "hud" && el.id === "ambient-orb") continue;
      const r = el.getBoundingClientRect();
      if (r.width > 2 && r.height > 2) {
        rects.push({ x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) });
      }
    }
    const payload = JSON.stringify({ type: "hitRects", view: state.view, rects });
    if (payload !== lastHitJson) {
      lastHitJson = payload;
      window.chrome.webview.postMessage(payload);
    }
  }
  setInterval(reportInteractiveRects, 250);
  window.addEventListener("resize", reportInteractiveRects);

  if (window.chrome && window.chrome.webview) {
    window.chrome.webview.addEventListener("message", (ev) => {
      try {
        const msg = typeof ev.data === "string" ? JSON.parse(ev.data) : ev.data;
        if (msg.type === "setView") setView(msg.view);
        else if (msg.type === "runCommand" && msg.command) runCommand(msg.command);
      } catch (_) {}
    });
  }

  // ---------- View & Theme Switching ----------
  function applyTheme(modeKey) {
    const spec = AWAKEN_SPECS[modeKey] || AWAKEN_SPECS.normal;
    state.awakening = modeKey in AWAKEN_SPECS ? modeKey : "normal";
    const accent = state.deepFocus ? "#ff384c" : spec.accent;
    const rgb = state.deepFocus ? "255,56,76" : spec.rgb;
    document.documentElement.style.setProperty("--accent", accent);
    document.documentElement.style.setProperty("--accent-rgb", rgb);
    $("eye-mode-tag").textContent = `${spec.name.toUpperCase()} · ${state.deepFocus ? "DEEP OPTICAL" : spec.focus.toUpperCase()}`;
    document.querySelectorAll(".awaken-chip").forEach((c) => {
      c.classList.toggle("active", c.dataset.mode === state.awakening);
    });
  }

  function setView(view) {
    state.view = view;
    const isAmb = view === "ambient";
    document.body.classList.toggle("mode-ambient", isAmb);
    document.body.classList.toggle("mode-hud", !isAmb);
    $("ambient-orb").classList.toggle("hidden", !isAmb);
    $("hud-chrome").classList.toggle("hidden", isAmb);
    if (isAmb) {
      $("control-center").classList.add("hidden");
      $("panel-awaken").classList.add("hidden");
      playCue("rest");
    } else {
      playCue("awaken");
    }
    reportInteractiveRects();
  }

  // ---------- Build Segmented Bars ----------
  function makeSegBar(el, pct, warnAbove = 88) {
    if (!el.children.length) {
      for (let i = 0; i < 22; i++) {
        const d = document.createElement("div");
        d.className = "seg-cell";
        el.appendChild(d);
      }
    }
    const lit = Math.round((Math.max(0, Math.min(100, pct)) / 100) * 22);
    const isWarn = pct >= warnAbove;
    Array.from(el.children).forEach((c, idx) => {
      c.className = "seg-cell" + (idx < lit ? (isWarn ? " warn" : " on") : "");
    });
  }

  function fmtRate(bps) {
    if (bps >= 1e6) return `${(bps / 1e6).toFixed(1)} MB/s`;
    if (bps >= 1e3) return `${(bps / 1e3).toFixed(0)} KB/s`;
    return "0 KB/s";
  }

  // ---------- Render Real Telemetry ----------
  function applyTelemetry(data) {
    state.telemetry = data;
    const s = data.system || {};
    const settings = data.settings || {};
    state.reducedMotion = !!settings.reduced_motion;
    state.quietMode = !!settings.quiet_mode;

    $("stat-cpu-val").textContent = `${Math.round(s.cpu_percent || 0)}%`;
    makeSegBar($("bar-cpu"), s.cpu_percent || 0);

    $("stat-ram-val").textContent = `${Math.round(s.ram_percent || 0)}% (${s.ram_used_gb || 0}/${s.ram_total_gb || 0}G)`;
    makeSegBar($("bar-ram"), s.ram_percent || 0);

    $("stat-gpu-name").textContent = (s.gpu_name || "Graphics").slice(0, 22);
    makeSegBar($("bar-gpu"), 32);

    const cDrive = (s.drives || []).find((d) => d.letter.startsWith("C")) || (s.drives || [])[0];
    if (cDrive) {
      $("stat-drive-val").textContent = `${cDrive.free_gb} GB free`;
      makeSegBar($("bar-drive"), cDrive.percent, 90);
    }
    $("net-down").textContent = fmtRate(s.down_bps || 0);
    $("net-up").textContent = fmtRate(s.up_bps || 0);

    const cores = s.cores || [];
    $("cores-count").textContent = `${cores.length} threads`;
    if (cores.length) {
      state.coreHistory.unshift(cores);
      if (state.coreHistory.length > 14) state.coreHistory.pop();
    }

    // Core & E-Stop pill
    const estop = settings.emergency_stop;
    $("core-dot").className = "pill-dot " + (estop ? "danger" : "ok");
    $("core-pill-text").textContent = estop
      ? "EMERGENCY STOP ACTIVE"
      : `${settings.autonomy || "Balanced"} · ₹${settings.spending_limit_inr || 0} limit`;

    // Today & Risks
    $("today-window").textContent = (data.routine_window || "").replace("_", " ");
    const tList = $("today-list");
    tList.innerHTML = "";
    const risks = data.risks || [];
    const commits = data.commitments || [];
    if (!risks.length && !commits.length) {
      tList.innerHTML = `<div class="timeline-item"><strong>No urgent blockers</strong><span>Window: ${data.routine_window} · Use "remember: key = val" to add tasks</span></div>`;
    } else {
      for (const r of risks.slice(0, 4)) {
        const div = document.createElement("div");
        div.className = "timeline-item risk";
        div.innerHTML = `<strong>${escapeHtml(r.kind || "Risk")}</strong><span>${escapeHtml(r.evidence || r.proposed_solution || r.affected || "")}</span>`;
        tList.appendChild(div);
      }
      for (const m of commits.slice(0, 4)) {
        const div = document.createElement("div");
        div.className = "timeline-item";
        div.innerHTML = `<strong>${escapeHtml(m.title)}</strong><span>${escapeHtml(m.content)}</span>`;
        tList.appendChild(div);
      }
    }

    // Storage columns
    const sBars = $("storage-bars");
    sBars.innerHTML = "";
    let totalFree = 0;
    for (const d of (s.drives || []).slice(0, 6)) {
      totalFree += d.free_gb || 0;
      const col = document.createElement("div");
      col.className = "drive-col";
      col.innerHTML = `
        <div class="drive-tube"><div class="drive-fill ${d.percent > 88 ? "warn" : ""}" style="height:${d.percent}%"></div></div>
        <div class="drive-letter">${escapeHtml(d.letter)}</div>
        <div class="drive-free num">${d.free_gb}G</div>`;
      sBars.appendChild(col);
    }
    $("storage-total").textContent = `${totalFree.toFixed(0)} GB free`;

    // Connectors
    const cList = $("connectors-list");
    cList.innerHTML = "";
    const labels = {
      gemini: "Gemini",
      gmail: "Gmail",
      google_calendar: "Calendar",
      google_drive_sheets: "Drive/Sheets",
      youtube_studio: "YouTube",
      vidiq: "vidIQ",
      github: "GitHub",
    };
    for (const c of data.connectors || []) {
      const div = document.createElement("div");
      div.className = "conn-pill";
      const ready = c.status === "READY";
      const label = labels[c.name] || c.name;
      div.title = `${label}: ${c.status}`;
      div.innerHTML = `<span class="conn-name">${escapeHtml(label)}</span><span class="conn-status ${ready ? "ready" : ""}">${escapeHtml(c.status)}</span>`;
      cList.appendChild(div);
    }

    if (data.avie && data.avie.awakening_mode && data.avie.awakening_mode !== state.awakening) {
      applyTheme(data.avie.awakening_mode);
    }
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
  }

  // ---------- Commands & Contextual Cards ----------
  async function runCommand(cmd) {
    $("cmd-reply").textContent = "Executing...";
    try {
      const res = await api("/v1/command", "POST", { command: cmd });
      $("route-badge").textContent = res.route || "FAST PATH";
      if (!res.ok) {
        playCue("err");
        $("cmd-reply").textContent = res.error || "Command blocked or failed.";
        return;
      }
      playCue("ok");
      const out = res.output || {};
      if (out.mode && AWAKEN_SPECS[out.mode]) {
        applyTheme(out.mode);
        $("cmd-reply").textContent = out.spoken_line || `Switched to ${out.mode}.`;
        if (out.mode === "normal") setView("ambient");
        return;
      }
      if (out.visual_card) {
        $("ctx-title").textContent = out.visual_card.title || "BRIEFING";
        const items = out.visual_card.items || [];
        $("ctx-body").innerHTML = items.length
          ? items.map((i) => `<div style="margin-bottom:6px"><strong>${escapeHtml(i.title || i.kind || "Item")}</strong>: ${escapeHtml(i.content || i.proposed_solution || i.evidence || "")}</div>`).join("")
          : `<div>${escapeHtml(out.visual_card.subtitle || "No open risks or pending commitments.")}</div>`;
        $("panel-context").classList.remove("hidden");
      }
      $("cmd-reply").textContent = out.response || (out.saved ? `Saved decision '${out.saved.subject_key}'.` : (out.app ? `Launched ${out.app} (PID ${out.spawned_pid}).` : "Completed."));
      const tel = await api("/v1/telemetry");
      applyTelemetry(tel);
    } catch (err) {
      playCue("err");
      $("cmd-reply").textContent = `Error: ${err.message}`;
    }
  }

  $("cmd-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const val = $("cmd-input").value.trim();
    if (!val) return;
    $("cmd-input").value = "";
    runCommand(val);
  });

  // ---------- Awakening Grid & Dock Actions ----------
  const aGrid = $("awaken-grid");
  for (const [key, spec] of Object.entries(AWAKEN_SPECS)) {
    const btn = document.createElement("button");
    btn.className = "awaken-chip";
    btn.dataset.mode = key;
    btn.innerHTML = `<strong>${spec.name}</strong><small>${spec.focus}</small>`;
    btn.addEventListener("click", () => {
      runCommand(key === "normal" ? "stela, rest" : `stela, awaken ${key}`);
      $("panel-awaken").classList.add("hidden");
    });
    aGrid.appendChild(btn);
  }
  const deepBtn = document.createElement("button");
  deepBtn.className = "awaken-chip";
  deepBtn.innerHTML = `<strong>Deep Optical</strong><small>Toggle 3-blade / crimson iris</small>`;
  deepBtn.addEventListener("click", () => {
    state.deepFocus = !state.deepFocus;
    applyTheme(state.awakening);
    playCue("awaken");
    $("panel-awaken").classList.add("hidden");
  });
  aGrid.appendChild(deepBtn);

  document.querySelectorAll(".dock-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.dock;
      if (id === "rest") { setView("ambient"); return; }
      if (id === "type") { $("cmd-input").focus(); playCue("click"); return; }
      if (id === "talk") { toggleMic(); return; }
      if (id === "awaken") { $("panel-awaken").classList.toggle("hidden"); playCue("click"); reportInteractiveRects(); return; }
      if (id === "controls") { openControlCenter(); return; }
      const panel = $(id);
      if (panel) {
        panel.classList.toggle("hidden");
        btn.classList.toggle("lit", !panel.classList.contains("hidden"));
        playCue("click");
        reportInteractiveRects();
      }
    });
  });

  document.querySelectorAll(".panel-close[data-close]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const p = $(btn.dataset.close);
      if (p) p.classList.add("hidden");
      const dockBtn = document.querySelector(`.dock-btn[data-dock="${btn.dataset.close}"]`);
      if (dockBtn) dockBtn.classList.remove("lit");
      reportInteractiveRects();
    });
  });
  $("ctx-close").addEventListener("click", () => { $("panel-context").classList.add("hidden"); reportInteractiveRects(); });
  $("awaken-close").addEventListener("click", () => { $("panel-awaken").classList.add("hidden"); reportInteractiveRects(); });
  $("ambient-orb").addEventListener("click", () => setView("hud"));
  $("eye-stage").addEventListener("click", () => {
    state.deepFocus = !state.deepFocus;
    applyTheme(state.awakening);
    playCue("awaken");
  });

  // ---------- Optional Real Microphone Level Monitor ----------
  let micStream = null, micAnalyser = null;
  async function toggleMic() {
    if (state.micActive) {
      state.micActive = false;
      state.micLevel = 0;
      if (micStream) micStream.getTracks().forEach((t) => t.stop());
      micStream = null;
      $("voice-dot").className = "pill-dot warn";
      $("voice-pill-text").textContent = "Microphone ready";
      document.querySelector('.dock-btn[data-dock="talk"]').classList.remove("lit");
      return;
    }
    try {
      audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
      micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const src = audioCtx.createMediaStreamSource(micStream);
      micAnalyser = audioCtx.createAnalyser();
      micAnalyser.fftSize = 256;
      src.connect(micAnalyser);
      state.micActive = true;
      $("voice-dot").className = "pill-dot ok";
      $("voice-pill-text").textContent = "Listening (local monitor)";
      document.querySelector('.dock-btn[data-dock="talk"]').classList.add("lit");
      playCue("ok");
    } catch (_) {
      $("voice-pill-text").textContent = "Microphone unavailable";
      playCue("err");
    }
  }
  $("pill-voice").addEventListener("click", toggleMic);

  // ---------- Control Center ----------
  async function openControlCenter() {
    $("control-center").classList.remove("hidden");
    playCue("click");
    renderControlCenter();
    reportInteractiveRects();
  }
  $("cc-close").addEventListener("click", () => {
    $("control-center").classList.add("hidden");
    reportInteractiveRects();
  });
  document.querySelectorAll(".cc-tab").forEach((t) => {
    t.addEventListener("click", () => {
      document.querySelectorAll(".cc-tab").forEach((x) => x.classList.remove("active"));
      t.classList.add("active");
      state.ccTab = t.dataset.cc;
      renderControlCenter();
    });
  });

  async function renderControlCenter() {
    const main = $("cc-main");
    const tel = state.telemetry || (await api("/v1/telemetry"));
    const s = tel.settings || {};

    if (state.ccTab === "keys") {
      main.innerHTML = `
        <h2>AI &amp; Credentials</h2>
        <div class="cc-row">
          <div class="cc-row-info"><strong>Gemini API Key</strong><span>Stored encrypted via Windows Credential Manager / DPAPI. Never written to SQLite.</span></div>
          <div style="display:flex;gap:8px"><input id="vault-gemini" class="cc-input" type="password" placeholder="Paste key..." /><button id="save-gemini" class="btn-accent">Save</button></div>
        </div>
        <div class="cc-row">
          <div class="cc-row-info"><strong>GitHub Token</strong><span>Optional token for authenticated GitHub connector operations.</span></div>
          <div style="display:flex;gap:8px"><input id="vault-gh" class="cc-input" type="password" placeholder="Paste token..." /><button id="save-gh" class="btn-accent">Save</button></div>
        </div>
        <div class="cc-row">
          <div class="cc-row-info"><strong>Spending Limit</strong><span>Current active ceiling: ₹${s.spending_limit_inr || 0} (spent ₹${s.spent_inr || 0}).</span></div>
          <span class="num">INR ${s.spending_limit_inr || 0}</span>
        </div>`;
      $("save-gemini").onclick = async () => {
        const val = $("vault-gemini").value.trim();
        if (!val) return;
        await api("/v1/vault", "POST", { name: "GEMINI_API_KEY", value: val });
        $("vault-gemini").value = "";
        playCue("ok");
      };
      $("save-gh").onclick = async () => {
        const val = $("vault-gh").value.trim();
        if (!val) return;
        await api("/v1/vault", "POST", { name: "GITHUB_TOKEN", value: val });
        $("vault-gh").value = "";
        playCue("ok");
      };
    } else if (state.ccTab === "behavior") {
      main.innerHTML = `
        <h2>Behavior &amp; Visual Modes</h2>
        <div class="cc-row">
          <div class="cc-row-info"><strong>Autonomy Mode</strong><span>Observer reads only; Balanced runs reversible local actions; Autonomous runs approved workflows.</span></div>
          <select id="sel-autonomy" class="cc-select">${["Observer", "Balanced", "Autonomous"].map((m) => `<option ${s.autonomy === m ? "selected" : ""}>${m}</option>`).join("")}</select>
        </div>
        <div class="cc-row">
          <div class="cc-row-info"><strong>Discipline Mode</strong><span>Controls focus reminders and reversible distraction interventions.</span></div>
          <select id="sel-disc" class="cc-select">${["Disabled", "Gentle", "Contextual", "Authorized Enforcement"].map((m) => `<option ${s.discipline === m ? "selected" : ""}>${m}</option>`).join("")}</select>
        </div>
        <div class="cc-row">
          <div class="cc-row-info"><strong>Quiet Mode</strong><span>Mutes UI sound cues and non-urgent alerts.</span></div>
          <input id="chk-quiet" type="checkbox" ${s.quiet_mode ? "checked" : ""} />
        </div>
        <div class="cc-row">
          <div class="cc-row-info"><strong>Reduced Motion</strong><span>Freezes background animations and eye rotation.</span></div>
          <input id="chk-motion" type="checkbox" ${s.reduced_motion ? "checked" : ""} />
        </div>`;
      const pushSettings = async () => {
        const r = await api("/v1/settings", "POST", {
          autonomy: $("sel-autonomy").value,
          discipline: $("sel-disc").value,
          quiet_mode: $("chk-quiet").checked,
          reduced_motion: $("chk-motion").checked,
        });
        if (r.telemetry) applyTelemetry(r.telemetry);
      };
      ["sel-autonomy", "sel-disc", "chk-quiet", "chk-motion"].forEach((id) => $(id).addEventListener("change", pushSettings));
    } else if (state.ccTab === "memory") {
      const exp = await api("/v1/memory/export");
      main.innerHTML = `<h2>Durable Memory (${(exp.records || []).length} records)</h2>` +
        (exp.records || []).slice(0, 20).map((r) => `
          <div class="cc-row">
            <div class="cc-row-info"><strong>${escapeHtml(r.title)} (${escapeHtml(r.confirmation_status)})</strong><span>${escapeHtml(r.content)}</span></div>
            <button class="cc-close-btn" data-del="${escapeHtml(r.record_id)}">Delete</button>
          </div>`).join("");
      main.querySelectorAll("[data-del]").forEach((b) => {
        b.onclick = async () => { await api(`/v1/memory/${b.dataset.del}`, "DELETE"); renderControlCenter(); };
      });
    } else if (state.ccTab === "audit") {
      const aud = await api("/v1/audit?limit=15");
      main.innerHTML = `<h2>Security Audit Log</h2>` +
        (aud.audit || []).map((a) => `
          <div class="cc-row">
            <div class="cc-row-info"><strong>${escapeHtml(a.operation)} -> ${escapeHtml(a.permission_decision)} (${escapeHtml(a.result)})</strong><span>${escapeHtml(a.objective)} · ${escapeHtml(a.timestamp)}</span></div>
          </div>`).join("");
    } else {
      main.innerHTML = `
        <h2>System &amp; Safety</h2>
        <div class="cc-row">
          <div class="cc-row-info"><strong>Emergency Stop</strong><span>Immediately cancels active/queued work and halts execution until reset.</span></div>
          <button id="cc-estop" class="btn-accent" style="background:${s.emergency_stop ? "#38e59d" : "#ff4d5e"};color:#07101d">${s.emergency_stop ? "Clear E-Stop" : "Trigger E-Stop"}</button>
        </div>
        <div class="cc-row">
          <div class="cc-row-info"><strong>Version</strong><span>STELA v${escapeHtml(tel.version || "0.2.0")} · Local 127.0.0.1 Authenticated IPC</span></div>
        </div>`;
      $("cc-estop").onclick = async () => {
        await api(s.emergency_stop ? "/v1/emergency-stop/clear" : "/v1/emergency-stop", "POST");
        const t = await api("/v1/telemetry");
        applyTelemetry(t);
        renderControlCenter();
      };
    }
  }

  // ---------- 60 FPS Canvas Renderers (Eye + Dial + 3D Cores + Bg) ----------
  window.addEventListener("mousemove", (e) => {
    state.gazeX = (e.clientX / Math.max(1, window.innerWidth) - 0.5) * 2;
    state.gazeY = (e.clientY / Math.max(1, window.innerHeight) - 0.5) * 2;
  });

  function drawCores3D() {
    const cvs = $("cores-canvas");
    if (!cvs || state.view !== "hud") return;
    const ctx = cvs.getContext("2d");
    const w = cvs.width, h = cvs.height;
    ctx.clearRect(0, 0, w, h);
    const hist = state.coreHistory;
    if (!hist.length) return;

    const accent = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim() || "#5abeff";
    const rows = hist.length;
    const cols = hist[0].length;
    const ox = w * 0.16, oy = h * 0.72;
    const colStep = (w * 0.62) / Math.max(cols, 1);

    for (let r = rows - 1; r >= 0; r--) {
      const depthX = r * 5.0;
      const depthY = -r * 3.8;
      const alpha = Math.max(0.15, 1 - r * 0.068);
      for (let c = 0; c < cols; c++) {
        const val = Math.min(1, Math.max(0.04, (hist[r][c] || 0) / 100));
        const bh = 4 + val * 68;
        const x = ox + c * colStep + depthX;
        const y = oy + depthY - bh;
        ctx.fillStyle = val > 0.85 ? `rgba(245, 184, 92, ${alpha})` : accent;
        ctx.globalAlpha = alpha * (0.45 + 0.55 * val);
        ctx.fillRect(x, y, Math.max(4, colStep * 0.62), bh);
      }
    }
    ctx.globalAlpha = 1;
  }

  function drawWave() {
    const cvs = $("wave-canvas");
    if (!cvs || state.view !== "hud") return;
    const ctx = cvs.getContext("2d");
    const w = cvs.width, h = cvs.height;
    ctx.clearRect(0, 0, w, h);

    let level = 0;
    if (state.micActive && micAnalyser) {
      const arr = new Uint8Array(micAnalyser.frequencyBinCount);
      micAnalyser.getByteTimeDomainData(arr);
      let sum = 0;
      for (const v of arr) { const d = (v - 128) / 128; sum += d * d; }
      level = Math.min(1, Math.sqrt(sum / arr.length) * 4);
    }
    state.micLevel = level;
    const accent = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim() || "#5abeff";
    ctx.strokeStyle = accent;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    const t = performance.now() * 0.004;
    for (let x = 0; x <= w; x += 4) {
      const env = Math.sin((x / w) * Math.PI);
      const y = h / 2 + Math.sin(x * 0.06 + t) * env * (1.2 + level * 13);
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }

  function drawOpticalEye(ctx, cx, cy, R, t, withDial) {
    const spec = AWAKEN_SPECS[state.awakening] || AWAKEN_SPECS.normal;
    const accent = state.deepFocus ? "#ff384c" : spec.accent;
    const rot = state.reducedMotion ? 0 : t;

    // Dark translucent backing disc so light rings stay crisp even on light wallpapers
    const grad = ctx.createRadialGradient(cx, cy, R * 0.1, cx, cy, R * 1.15);
    grad.addColorStop(0, state.deepFocus ? "rgba(42, 4, 10, 0.94)" : "rgba(5, 16, 36, 0.92)");
    grad.addColorStop(0.72, "rgba(4, 10, 22, 0.65)");
    grad.addColorStop(1, "rgba(4, 10, 22, 0)");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(cx, cy, R * 1.15, 0, Math.PI * 2);
    ctx.fill();

    if (withDial) {
      // 12-hour & 60-minute tick dial + corner brackets
      ctx.save();
      ctx.translate(cx + state.gazeX * 4, cy + state.gazeY * 3);
      for (let i = 0; i < 60; i++) {
        const a = (i / 60) * Math.PI * 2 - Math.PI / 2;
        const major = i % 5 === 0;
        const r1 = R * (major ? 0.87 : 0.90);
        const r2 = R * 0.94;
        ctx.strokeStyle = major ? "rgba(241,246,249,0.75)" : accent;
        ctx.globalAlpha = major ? 0.85 : 0.38;
        ctx.lineWidth = major ? 2 : 1;
        ctx.beginPath();
        ctx.moveTo(Math.cos(a) * r1, Math.sin(a) * r1);
        ctx.lineTo(Math.cos(a) * r2, Math.sin(a) * r2);
        ctx.stroke();
      }
      // Minute sweep arc reflecting real local time
      const now = new Date();
      const minFrac = (now.getMinutes() + now.getSeconds() / 60) / 60;
      ctx.globalAlpha = 0.85;
      ctx.strokeStyle = accent;
      ctx.lineWidth = 2.6;
      ctx.beginPath();
      ctx.arc(0, 0, R * 0.83, -Math.PI / 2, -Math.PI / 2 + minFrac * Math.PI * 2);
      ctx.stroke();

      // Corner framing brackets
      ctx.globalAlpha = 0.55;
      ctx.strokeStyle = "#f1f6f9";
      ctx.lineWidth = 1.6;
      const b = R * 0.96, s = R * 0.14;
      for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
        ctx.beginPath();
        ctx.moveTo(sx * (b - s), sy * b);
        ctx.lineTo(sx * b, sy * b);
        ctx.lineTo(sx * b, sy * (b - s));
        ctx.stroke();
      }
      ctx.restore();
    }

    // Segmented outer mechanical titanium rings
    ctx.save();
    ctx.translate(cx + state.gazeX * 7, cy + state.gazeY * 5);
    ctx.strokeStyle = accent;
    const arcs = [
      { r: 0.72, w: 1.6, a0: 0.1, len: 1.3, spd: 0.25, alpha: 0.55 },
      { r: 0.64, w: 3.2, a0: 0.4, len: 1.7, spd: -0.38, alpha: 0.85 },
      { r: 0.56, w: 1.4, a0: 2.3, len: 2.1, spd: 0.48, alpha: 0.65 },
      { r: 0.49, w: 2.2, a0: 4.1, len: 1.2, spd: -0.22, alpha: 0.80 },
    ];
    for (const seg of arcs) {
      ctx.save();
      ctx.rotate(rot * seg.spd);
      ctx.lineWidth = seg.w;
      ctx.globalAlpha = seg.alpha;
      ctx.beginPath();
      ctx.arc(0, 0, R * seg.r, seg.a0, seg.a0 + seg.len);
      ctx.stroke();
      ctx.strokeStyle = "#f1f6f9";
      ctx.lineWidth = 1;
      ctx.globalAlpha = seg.alpha * 0.65;
      ctx.beginPath();
      ctx.arc(0, 0, R * seg.r, seg.a0 + Math.PI, seg.a0 + Math.PI + seg.len * 0.55);
      ctx.stroke();
      ctx.restore();
    }

    // Fine iris radial fibers for depth
    const ir = R * 0.42;
    ctx.save();
    ctx.globalAlpha = 0.28;
    ctx.strokeStyle = accent;
    ctx.lineWidth = 1;
    for (let i = 0; i < 36; i++) {
      const a = (i / 36) * Math.PI * 2 + rot * 0.12;
      ctx.beginPath();
      ctx.moveTo(Math.cos(a) * ir * 0.34, Math.sin(a) * ir * 0.34);
      ctx.lineTo(Math.cos(a) * ir * 0.84, Math.sin(a) * ir * 0.84);
      ctx.stroke();
    }
    ctx.restore();

    // Inner Iris pattern by Awakening Mode or Deep Focus
    ctx.globalAlpha = 0.94;
    if (state.deepFocus) {
      // Three-blade optical pattern
      ctx.rotate(rot * 1.1);
      ctx.fillStyle = "rgba(180, 12, 28, 0.45)";
      ctx.beginPath();
      ctx.arc(0, 0, ir, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "#ff4d5e";
      ctx.lineWidth = 2.2;
      ctx.stroke();
      for (let i = 0; i < 3; i++) {
        ctx.save();
        ctx.rotate((i * Math.PI * 2) / 3);
        ctx.fillStyle = "#090406";
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.quadraticCurveTo(ir * 0.55, -ir * 0.45, ir * 0.86, 0);
        ctx.quadraticCurveTo(ir * 0.45, ir * 0.25, 0, 0);
        ctx.fill();
        ctx.restore();
      }
    } else if (state.awakening === "nova") {
      ctx.rotate(rot * 0.25);
      ctx.strokeStyle = accent;
      ctx.lineWidth = 2;
      for (let i = 0; i < 8; i++) {
        const a = (i * Math.PI) / 4;
        ctx.beginPath();
        ctx.moveTo(Math.cos(a) * ir * 0.25, Math.sin(a) * ir * 0.25);
        ctx.lineTo(Math.cos(a) * ir * (i % 2 === 0 ? 0.98 : 0.72), Math.sin(a) * ir * (i % 2 === 0 ? 0.98 : 0.72));
        ctx.stroke();
      }
    } else if (state.awakening === "tide") {
      ctx.strokeStyle = accent;
      ctx.lineWidth = 2.4;
      for (let i = 0; i < 3; i++) {
        ctx.beginPath();
        ctx.arc(0, 0, ir * (0.42 + i * 0.24), rot + i, rot + i + Math.PI * 1.15);
        ctx.stroke();
      }
    } else if (state.awakening === "ember" || state.awakening === "frost") {
      ctx.rotate(rot * 0.2);
      ctx.strokeStyle = accent;
      ctx.lineWidth = 2;
      ctx.beginPath();
      for (let i = 0; i <= 6; i++) {
        const a = (i * Math.PI) / 3;
        const px = Math.cos(a) * ir * 0.86, py = Math.sin(a) * ir * 0.86;
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      }
      ctx.stroke();
    } else {
      ctx.strokeStyle = accent;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(0, 0, ir * 0.85, 0, Math.PI * 2);
      ctx.stroke();
    }

    // Glowing pupil core responding to real mic level
    const pr = ir * (0.24 + state.micLevel * 0.14);
    ctx.fillStyle = "#f1f6f9";
    ctx.shadowColor = accent;
    ctx.shadowBlur = 16;
    ctx.beginPath();
    ctx.arc(0, 0, pr, 0, Math.PI * 2);
    ctx.fill();
    ctx.shadowBlur = 0;
    ctx.restore();
  }

  let lastFrame = 0;
  function animate(now) {
    requestAnimationFrame(animate);
    const spec = AWAKEN_SPECS[state.awakening] || AWAKEN_SPECS.normal;
    const minDelta = 1000 / (spec.fps || 60);
    if (now - lastFrame < minDelta) return;
    lastFrame = now;

    // Update live clock
    const d = new Date();
    $("hud-clock").textContent = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    $("hud-date").textContent = d.toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" });

    const t = now * 0.001;
    const bgCvs = $("bg-canvas");
    if (bgCvs) {
      if (bgCvs.width !== window.innerWidth || bgCvs.height !== window.innerHeight) {
        bgCvs.width = window.innerWidth;
        bgCvs.height = window.innerHeight;
      }
      const bctx = bgCvs.getContext("2d");
      bctx.clearRect(0, 0, bgCvs.width, bgCvs.height);
      if (state.view === "hud" && state.awakening !== "normal") {
        const g = bctx.createRadialGradient(bgCvs.width * 0.5, bgCvs.height * 0.48, 30, bgCvs.width * 0.5, bgCvs.height * 0.48, Math.max(bgCvs.width, bgCvs.height) * 0.72);
        g.addColorStop(0, `rgba(${spec.rgb}, 0.16)`);
        g.addColorStop(0.65, `rgba(${spec.rgb}, 0.05)`);
        g.addColorStop(1, "rgba(4, 8, 16, 0.45)");
        bctx.fillStyle = g;
        bctx.fillRect(0, 0, bgCvs.width, bgCvs.height);
        if (!state.reducedMotion) {
          bctx.fillStyle = spec.accent;
          for (let i = 0; i < 28; i++) {
            const px = ((i * 197 + Math.sin(t * 0.4 + i) * 40) % bgCvs.width + bgCvs.width) % bgCvs.width;
            const py = ((i * 131 + t * (state.awakening === "ember" ? -26 : 12) * ((i % 3) + 1)) % bgCvs.height + bgCvs.height) % bgCvs.height;
            bctx.globalAlpha = 0.18 + 0.14 * Math.sin(t + i);
            bctx.beginPath();
            bctx.arc(px, py, (i % 3) + 1.2, 0, Math.PI * 2);
            bctx.fill();
          }
          bctx.globalAlpha = 1;
        }
      }
    }
    if (state.view === "hud") {
      const eyeCvs = $("eye-canvas");
      const ectx = eyeCvs.getContext("2d");
      ectx.clearRect(0, 0, eyeCvs.width, eyeCvs.height);
      drawOpticalEye(ectx, eyeCvs.width / 2, eyeCvs.height / 2, 235, t, true);
      drawCores3D();
      drawWave();
    } else {
      const ambCvs = $("ambient-canvas");
      const actx = ambCvs.getContext("2d");
      actx.clearRect(0, 0, ambCvs.width, ambCvs.height);
      drawOpticalEye(actx, 48, 48, 40, t, false);
    }
  }
  requestAnimationFrame(animate);

  // ---------- Live Telemetry Stream (Immediate Fetch + WS + Reliable 1s Polling) ----------
  let wsConnected = false;
  async function pullTelemetry() {
    try {
      const data = await api("/v1/telemetry");
      if (data && data.system) applyTelemetry(data);
    } catch (_) {}
  }

  function connectWs() {
    pullTelemetry();
    if (!token) return;
    try {
      const proto = location.protocol === "https:" ? "wss:" : "ws:";
      const ws = new WebSocket(`${proto}//${location.host}/v1/ws?token=${encodeURIComponent(token)}`);
      ws.onopen = () => { wsConnected = true; };
      ws.onmessage = (ev) => {
        try { applyTelemetry(JSON.parse(ev.data)); } catch (_) {}
      };
      ws.onclose = () => {
        wsConnected = false;
        setTimeout(connectWs, 3000);
      };
      ws.onerror = () => { wsConnected = false; };
    } catch (_) {
      wsConnected = false;
    }
  }
  setInterval(() => { if (!wsConnected) pullTelemetry(); }, 1000);
  connectWs();
  applyTheme("normal");
  reportInteractiveRects();
})();
