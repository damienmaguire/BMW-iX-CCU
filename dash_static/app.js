async function post(url, body) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  const data = await r.json();
  if (!r.ok) showBanner(data.error || ("HTTP " + r.status));
  else hideBanner();
  return data;
}
function showBanner(msg) { const b = document.getElementById("banner"); b.textContent = msg; b.hidden = false; }
function hideBanner() { document.getElementById("banner").hidden = true; }

let latest = null;
function render(s) {
  latest = s;
  if (s.variant) {
    document.getElementById("brandTitle").textContent = "iX " + s.variant.name;
    document.getElementById("brandSub").textContent = s.variant.model_match + " · " + s.variant.swfl + " · P01=" + s.cmd.p01_variant;
    document.getElementById("variantPill").textContent = s.variant.key.toUpperCase();
    document.getElementById("variantSummary").textContent =
      s.variant.name + " (" + s.variant.manufacturer + ") — LV " +
      s.limits.dcdc_v[0].toFixed(2) + "–" + s.limits.dcdc_v[1].toFixed(2) + " V (" + s.limits.dcdc_max_a + " A) | " +
      "OBC " + s.limits.obc_rated_kw + " kW (" + s.limits.obc_ac_a[0] + "–" + s.limits.obc_ac_a[1] + " A) | " +
      "CCS " + s.limits.ccs_max_v + " V / " + s.limits.ccs_cont_a + " A cont / " + s.limits.ccs_max_kw + " kW.";

    const vInput = document.getElementById("dcdcVset");
    vInput.min = s.limits.dcdc_v[0]; vInput.max = s.limits.dcdc_v[1];
    document.getElementById("dcdcVLabel").childNodes[0].textContent =
      "Voltage Setpoint (" + s.limits.dcdc_v[0].toFixed(2) + "–" + s.limits.dcdc_v[1].toFixed(2) + " V): ";

    const acInput = document.getElementById("obcAcA");
    acInput.min = s.limits.obc_ac_a[0]; acInput.max = s.limits.obc_ac_a[1];
    document.getElementById("obcAcLabel").childNodes[0].textContent =
      "AC Limit (" + s.limits.obc_ac_a[0].toFixed(1) + "–" + s.limits.obc_ac_a[1].toFixed(1) + " A): ";
  }

  const mp = document.getElementById("modePill");
  mp.textContent = s.mode_label;
  mp.className = "pill big " + (s.armed ? "warn" : "");

  const ae = s.buses.AE_CAN_FD || {};
  const aeEl = document.getElementById("aeChip");
  aeEl.textContent = "AE_CAN_FD " + (ae.rx || 0) + " rx";
  aeEl.className = "chip bus " + (ae.live ? "ok" : "");

  const sec = s.buses.SEC_CAN || {};
  const secEl = document.getElementById("secChip");
  secEl.textContent = s.sec_can ? ("SEC_CAN " + (sec.rx || 0) + " rx") : "SEC_CAN (off)";
  secEl.className = "chip bus " + (sec.live ? "ok" : "");

  const aw = document.getElementById("awakePill");
  aw.textContent = s.awake ? "CCU AWAKE (0x53A/5BA)" : "CCU ASLEEP";
  aw.className = "pill " + (s.awake ? "ok" : "");

  document.getElementById("armBtn").textContent = s.armed ? "Disarm TX" : "Arm TX (Wake 0x510)";
  document.getElementById("recBtn").textContent = s.recording ? ("■ Stop (" + s.recorded_frames + ")") : "● Record";
  document.getElementById("unlockDcdc").checked = !!s.cmd.allow_dcdc;
  document.getElementById("unlockObc").checked = !!s.cmd.allow_obc;
  document.getElementById("unlockCcs").checked = !!s.cmd.allow_ccs;

  if (s.bus_error) showBanner("Bus error: " + s.bus_error);

  const udsKeys = Object.keys(s.uds || {});
  if (udsKeys.length) {
    document.getElementById("udsBox").textContent = udsKeys.map(k => k + "\n  -> " + s.uds[k]).join("\n");
  }

  const lines = [];
  if (s.tx_08a) {
    const a = s.tx_08a;
    lines.push("0x08A (CRC=" + (a.crc_ok ? "OK" : "BAD") + ", ALIV=" + a.alive + "): u8_b3=" + a.u8_b3 +
      " stat_b4=" + a.stat_b4lo + "/" + a.stat_b4hi + " u8_b5=" + a.u8_b5 +
      " u10=" + a.u10_b6 + "," + a.u10_b7 + " u12=" + a.u12_b8 + "," + a.u12_b10 + " b11hi=" + a.stat_b11hi);
  }
  if (s.tx_32b) {
    const b = s.tx_32b;
    const f = (v, u) => (v === null || v === undefined) ? "--" : v + " " + u;
    lines.push("0x32B (CRC=" + (b.crc_ok ? "OK" : "BAD") + ", ALIV=" + b.alive + "): I1..I6 = " +
      [b.i1_a, b.i2_a, b.i3_a, b.i4_a, b.i5_a, b.i6_a].map(v => f(v, "A")).join(", ") +
      " | U1 = " + f(b.u1_v, "V") + ", U2 = " + f(b.u2_v, "V") +
      (Object.keys(b.flags || {}).length ? " | flags " + JSON.stringify(b.flags) : "") +
      " | u16=" + b.u16_b16 + "," + b.u16_b18 + " | stat=" + b.stat_b12lo + "," + b.stat_b12hi + "," + b.stat_b23lo + "," + b.stat_b23hi);
  }
  if (lines.length) document.getElementById("txDecodedBox").textContent = lines.join("\n");

  if (s.dtcs && s.dtcs.length) {
    document.getElementById("dtcBox").textContent = "Active DTCs (" + s.dtcs.length + "):\n" +
      s.dtcs.map(d => "  " + d.code + " st=0x" + d.status.toString(16).toUpperCase() + "  " + d.group).join("\n");
  }

  const tbody = document.getElementById("rxBody");
  tbody.innerHTML = (s.rx_frames || []).map(f =>
    '<tr class="' + (f.candidate ? "cand" : "") + '"><td>' + f.bus + "</td><td>" + f.id_hex +
    "</td><td>" + f.dlc + "</td><td>" + f.count + "</td><td>" + f.age + "s</td><td>" + f.data_hex + "</td></tr>"
  ).join("");

  const chg = s.byte_changes || [];
  document.getElementById("chgBox").textContent = chg.length
    ? chg.map(c => c.age + "s " + c.bus + " " + c.id_hex + " bytes " + JSON.stringify(c.changed) + " -> " + c.new_hex).join("\n")
    : "No byte changes yet.";

  document.getElementById("evtBox").textContent = (s.events || []).join("\n");
}

async function poll() {
  try {
    const r = await fetch("/api/state");
    if (r.ok) render(await r.json());
  } catch (e) {}
}

document.getElementById("armBtn").onclick = async () => render(await post("/api/arm", { armed: !(latest && latest.armed) }));
document.getElementById("estopBtn").onclick = async () => render(await post("/api/estop", {}));
document.getElementById("recBtn").onclick = async () => render(await post("/api/record", { recording: !(latest && latest.recording) }));
document.getElementById("exportBtn").onclick = () => { window.location = "/api/export.csv"; };
document.getElementById("udsBtn").onclick = async () => {
  const res = await post("/api/uds-id", {});
  if (res.state) render(res.state);
};
document.getElementById("sweepBtn").onclick = async () => {
  const res = await post("/api/uds-sweep", {});
  if (res.state) render(res.state);
};
document.getElementById("unlockDcdc").onchange = async (e) => render(await post("/api/unlock", { allow_dcdc: e.target.checked }));
document.getElementById("unlockObc").onchange = async (e) => render(await post("/api/unlock", { allow_obc: e.target.checked }));
document.getElementById("unlockCcs").onchange = async (e) => render(await post("/api/unlock", { allow_ccs: e.target.checked }));
document.getElementById("dcdcApply").onclick = async () => render(await post("/api/dcdc", {
  vset_v: parseFloat(document.getElementById("dcdcVset").value),
  enable_mode: parseInt(document.getElementById("dcdcMode").value, 10),
  tx_on: true,
}));
document.getElementById("dcdcOff").onclick = async () => render(await post("/api/dcdc", { enable_mode: 0 }));
document.getElementById("obcOn").onclick = async () => render(await post("/api/obc", {
  ac_limit_a: parseFloat(document.getElementById("obcAcA").value),
  mode: parseInt(document.getElementById("obcMode").value, 10),
  pct: parseInt(document.getElementById("obcPct").value, 10),
  active: true,
  tx_on: true,
}));
document.getElementById("obcOff").onclick = async () => render(await post("/api/obc", { active: false }));
document.getElementById("ccsOn").onclick = async () => render(await post("/api/ccs", {
  pack_v: parseFloat(document.getElementById("ccsPackV").value),
  i_lim_a: parseFloat(document.getElementById("ccsILim").value),
  soc_pct: parseFloat(document.getElementById("ccsSoc").value),
  temp_c: parseFloat(document.getElementById("ccsTemp").value),
  active: true,
}));
document.getElementById("ccsOff").onclick = async () => render(await post("/api/ccs", { active: false }));
window.addEventListener("keydown", (e) => { if (e.key === "Escape") post("/api/estop", {}).then(render); });

// ===================== DIAGNOSTICS PANEL =====================
// Small helper: escape text before putting it into the table HTML.
function esc(t) { return String(t === undefined || t === null ? "" : t).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]); }
// One DID result -> the "value" text: ASCII if it is text, else hex, else the error.
function didValue(r) { return r.ok ? (r.ascii || r.hex || "(empty)") : r.error; }

function renderDtcs(dtcs, note) {
  const body = document.getElementById("diagDtcBody");
  body.innerHTML = dtcs.length ? dtcs.map(d =>
    "<tr><td>" + esc(d.code) + "</td><td>" + esc(d.group) + "</td><td>" +
    esc((d.flags || []).join(", ") || "none") + " (0x" + d.status.toString(16).toUpperCase().padStart(2, "0") + ")</td></tr>").join("")
    : '<tr><td colspan="3" class="muted">No active fault codes.</td></tr>';
  document.getElementById("diagDtcNote").textContent = note || "";
}

// Identify ECU
document.getElementById("diagIdBtn").onclick = async () => {
  const res = await post("/api/diag/identify", {});
  if (!res.ok) return;
  document.getElementById("diagIdBody").innerHTML = res.rows.map(r =>
    "<tr><td>" + r.did + "</td><td>" + esc(r.label) + "</td><td" + (r.ok ? "" : ' class="bad"') + ">" + esc(didValue(r)) + "</td></tr>").join("");
};

// Read DTCs
document.getElementById("diagDtcBtn").onclick = async () => {
  const res = await post("/api/diag/dtc-read", {});
  if (res.ok) renderDtcs(res.dtcs, "Read at " + new Date().toLocaleTimeString());
};

// Clear DTCs: first click only shows "Yes, clear all" / "Cancel" so it cannot happen by accident.
function showClearConfirm(on) {
  document.getElementById("diagClearBtn").hidden = on;
  document.getElementById("diagClearYes").hidden = !on;
  document.getElementById("diagClearNo").hidden = !on;
}
document.getElementById("diagClearBtn").onclick = () => showClearConfirm(true);
document.getElementById("diagClearNo").onclick = () => showClearConfirm(false);
document.getElementById("diagClearYes").onclick = async () => {
  showClearConfirm(false);
  const res = await post("/api/diag/dtc-clear", { confirm: true });
  if (res.dtcs) renderDtcs(res.dtcs, (res.ok ? "Cleared. " : "Clear failed: ") + res.message + " (fresh read shown)");
};

// Read a single DID
async function readDid(text) {
  document.getElementById("diagDidIn").value = text;
  const res = await post("/api/diag/did", { did: text });
  const box = document.getElementById("diagDidBox");
  if (!res.ok) { box.textContent = "Error: " + res.error; return; }
  const r = res.row;
  box.textContent = "DID 0x" + r.did + (r.label ? "  (" + r.label + ")" : "") + "\n" +
    (r.ok ? "Hex:   " + (r.hex || "(empty)") + "\nASCII: " + (r.ascii || "(not text)") : "Error: " + r.error);
}
document.getElementById("diagDidBtn").onclick = () => readDid(document.getElementById("diagDidIn").value);
document.getElementById("diagDidIn").onkeydown = (e) => { if (e.key === "Enter") readDid(e.target.value); };
// Quick-pick buttons for common bench DIDs
["F186", "F18C", "F190", "401E", "401F", "E407", "E680"].forEach(d => {
  const b = document.createElement("button");
  b.className = "btn small"; b.textContent = d; b.onclick = () => readDid(d);
  document.getElementById("diagQuick").appendChild(b);
});

// Bench DID sweep with filter, copy and download
let lastSweep = null;
function renderSweep() {
  const body = document.getElementById("diagSweepBody");
  if (!lastSweep) return;
  const f = document.getElementById("diagFilter").value.trim().toLowerCase();
  const rows = lastSweep.rows.filter(r => !f || [r.did, r.label, r.hex, r.ascii, r.error].join(" ").toLowerCase().includes(f));
  body.innerHTML = rows.map(r => "<tr><td>" + r.did + "</td><td>" + esc(r.label) + "</td><td>" + esc(r.hex) +
    "</td><td" + (r.ok ? "" : ' class="bad"') + ">" + esc(r.ok ? r.ascii : r.error) + "</td></tr>").join("") ||
    '<tr><td colspan="4" class="muted">No rows match the filter.</td></tr>';
}
function sweepReport() {
  if (!lastSweep) return "No sweep run yet.";
  const lines = ["BMW iX CCU bench snapshot (" + lastSweep.variant + ") " + lastSweep.time, ""];
  lastSweep.rows.forEach(r => lines.push("22 " + r.did + "  " + (r.ok ? r.hex + (r.ascii ? "  '" + r.ascii + "'" : "") : r.error) + "  [" + r.label + "]"));
  lines.push("", "Active DTCs: " + lastSweep.dtcs.length);
  lastSweep.dtcs.forEach(d => lines.push("  " + d.code + "  " + d.group + "  (" + (d.flags || []).join(", ") + ")"));
  return lines.join("\n");
}
document.getElementById("diagSweepBtn").onclick = async () => {
  const res = await post("/api/diag/sweep", {});
  if (!res.ok) return;
  lastSweep = res;
  renderSweep();
  renderDtcs(res.dtcs, "From sweep at " + res.time);
};
document.getElementById("diagFilter").oninput = renderSweep;
document.getElementById("diagCopyBtn").onclick = async () => {
  try { await navigator.clipboard.writeText(sweepReport()); showBanner("Report copied to clipboard"); setTimeout(hideBanner, 1500); }
  catch (e) { showBanner("Copy failed - use Download JSON instead"); }
};
document.getElementById("diagJsonBtn").onclick = () => {
  if (!lastSweep) return showBanner("Run the sweep first");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(lastSweep, null, 2)], { type: "application/json" }));
  a.download = "ccu_bench_snapshot_" + lastSweep.time.replace(/[: ]/g, "-") + ".json";
  a.click();
};

poll();
setInterval(poll, 500);
