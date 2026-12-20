// Initialize Lucide icons safely (fallback if CDN unavailable)
if (window.lucide && typeof window.lucide.createIcons === 'function') {
  window.lucide.createIcons();
}

// ================= LIVE DATE & TIME =================
function updateClock() {
  const now = new Date();
  const datePart = now.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  const timePart = now.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hour12: true });
  const el = document.getElementById('liveDateTime');
  if (el) el.textContent = `${datePart} • ${timePart}`;
}
updateClock();
setInterval(updateClock, 15000);

// ================= SIDEBAR & MOBILE DRAWER =================
const sidebar = document.getElementById('sidebar');
const backdrop = document.getElementById('sidebarBackdrop');
const mobileMenuBtn = document.getElementById('mobileMenuBtn');
const farmerBtn = document.getElementById('farmerDropdownBtn');
const farmerMenu = document.getElementById('farmerMenu');

function toggleDrawer(open) {
  if (document.body.classList.contains('android-embed')) {
    if (sidebar) sidebar.classList.remove('open');
    if (backdrop) backdrop.classList.remove('show');
    return;
  }
  if (sidebar) sidebar.classList.toggle('open', open);
  if (backdrop) backdrop.classList.toggle('show', open);
}

if (mobileMenuBtn) mobileMenuBtn.addEventListener('click', () => toggleDrawer(true));
if (backdrop) backdrop.addEventListener('click', () => toggleDrawer(false));

function switchView(viewName) {
  let normalized = String(viewName || '').trim().toLowerCase();
  if (normalized === 'requirements') {
    normalized = 'analytics';
  }
  if (activePondRole === 'farmer' && normalized === 'r4-security') {
    normalized = 'dashboard';
  }
  if (document.body.classList.contains('android-embed')) {
    const allowedMobileViews = new Set([
      'dashboard',
      'analytics',
      'recommendations',
      'pond-doctor',
      'alerts',
      'settings',
      'profile',
    ]);
    if (!allowedMobileViews.has(normalized)) {
      normalized = 'dashboard';
    }
  }
  document.querySelectorAll('.subview-section').forEach(sec => sec.classList.remove('active'));
  const target = document.getElementById(`view-${normalized}`);
  if (target) target.classList.add('active');

  document.querySelectorAll('.nav-item-btn[data-nav]').forEach(btn => {
    btn.classList.toggle('active', String(btn.dataset.nav || '').trim().toLowerCase() === normalized);
  });
  try {
    if (window.PondAndroidBridge && window.PondAndroidBridge.onViewChanged) {
      window.PondAndroidBridge.onViewChanged(normalized);
    }
  } catch {
    // Ignore non-Android browser context
  }
  if (normalized === 'analytics') {
    requestAnimationFrame(() => {
      animateAllGauges();
      if (typeof r2DoChartInstance !== 'undefined' && r2DoChartInstance && typeof r2DoChartInstance.resize === 'function') {
        r2DoChartInstance.resize();
      }
    });
    if (typeof runDigitalTwinSimulation === 'function') {
      runDigitalTwinSimulation();
    }
  }
  if (normalized === 'pond-doctor' && typeof loadPondDoctorHistory === 'function') {
    loadPondDoctorHistory();
  }
  toggleDrawer(false);
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

document.querySelectorAll('.nav-item-btn[data-nav]').forEach(btn => {
  btn.addEventListener('click', () => switchView(btn.dataset.nav));
});

let activePondRole = 'farmer';

function setPondRole(role) {
  const raw = String(role || 'farmer').trim().toLowerCase();
  let normalized = raw === 'admin' ? 'admin' : (raw === 'technician' ? 'technician' : 'farmer');
  if (document.body.classList.contains('android-embed')) {
    normalized = 'farmer';
  }
  activePondRole = normalized;
  document.body.dataset.pondRole = normalized;
  try {
    localStorage.setItem('pondproof_role', normalized);
  } catch {
    // Ignore storage restriction
  }
  const titleEl = document.querySelector('.welcome-title');
  const subEl = document.querySelector('.welcome-subtitle');
  const labelEl = document.getElementById('activePondLabel');
  if (normalized === 'admin') {
    if (titleEl) titleEl.textContent = 'Farm Admin Security Console';
    if (subEl) subEl.textContent = 'Full farm thresholds, RBAC governance & critical action audit log';
    if (labelEl) labelEl.textContent = 'Admin';
  } else if (normalized === 'technician') {
    if (titleEl) titleEl.textContent = 'Technician Field Console';
    if (subEl) subEl.textContent = 'Sensor trust (R2), calibration diagnostics & R3 recovery actions';
    if (labelEl) labelEl.textContent = 'Technician';
  } else {
    if (titleEl) titleEl.textContent = 'Welcome, Farmer!';
    if (subEl) subEl.textContent = 'Live pond monitoring, dissolved oxygen alerts & smart controls';
    if (labelEl) labelEl.textContent = 'Farmer';
    if (document.getElementById('view-r4-security')?.classList.contains('active')) {
      switchView('dashboard');
    }
  }
  if (typeof renderR4SecurityView === 'function' && lastBackendState) {
    renderR4SecurityView(lastBackendState);
  }
  requestAnimationFrame(() => {
    if (typeof r2DoChartInstance !== 'undefined' && r2DoChartInstance && typeof r2DoChartInstance.resize === 'function') {
      r2DoChartInstance.resize();
    }
  });
}

window.switchView = switchView;
window.setPondRole = setPondRole;
window.toggleDrawer = toggleDrawer;

(function initEmbedAndQueryParams() {
  const params = new URLSearchParams(window.location.search);
  if (params.get('embed') === 'android') {
    document.body.classList.add('android-embed');
    const loginEmailEl = document.getElementById('loginEmailInput');
    if (loginEmailEl) loginEmailEl.placeholder = 'Farmer Email (farmer@pondproof.ai)';
  }
  const roleParam = params.get('role');
  if (roleParam) {
    setPondRole(roleParam);
  } else {
    try {
      const saved = localStorage.getItem('pondproof_role');
      if (saved) setPondRole(saved);
    } catch {
      // Default
    }
  }
  const viewParam = params.get('view');
  switchView(viewParam || 'dashboard');
})();

document.querySelectorAll('[data-view-jump]').forEach(btn => {
  btn.addEventListener('click', () => {
    switchView(btn.dataset.viewJump);
    if (farmerMenu) farmerMenu.classList.remove('show');
  });
});

// ================= FARMER DROPDOWN =================

farmerBtn.addEventListener('click', (e) => {
  e.stopPropagation();
  const shown = farmerMenu.classList.toggle('show');
  farmerBtn.setAttribute('aria-expanded', String(shown));
});

document.addEventListener('click', (e) => {
  if (!farmerMenu.contains(e.target) && !farmerBtn.contains(e.target)) {
    farmerMenu.classList.remove('show');
    farmerBtn.setAttribute('aria-expanded', 'false');
  }
});

// ================= LOGOUT MODAL =================
const logoutModalEl = document.getElementById('logoutModal');
function openLogoutModal() { logoutModalEl.style.display = 'flex'; }
function closeLogoutModal() { logoutModalEl.style.display = 'none'; }
document.getElementById('logoutNavBtn').addEventListener('click', openLogoutModal);
document.getElementById('dropdownLogoutBtn').addEventListener('click', () => {
  farmerMenu.classList.remove('show');
  openLogoutModal();
});
document.getElementById('cancelLogoutBtn').addEventListener('click', closeLogoutModal);
logoutModalEl.addEventListener('click', (e) => { if (e.target === logoutModalEl) closeLogoutModal(); });
function playAquaAuthTransition(mode, subtitle) {
  const overlay = document.getElementById('aquaAuthTransition');
  const titleEl = document.getElementById('aquaTransTitle');
  const subEl = document.getElementById('aquaTransSub');
  if (!overlay) return Promise.resolve();
  if (titleEl) {
    titleEl.textContent = mode === 'logout'
      ? 'Safely Leaving PondProof AI'
      : 'Connecting to PondProof AI';
  }
  if (subEl && subtitle) {
    subEl.textContent = subtitle;
  }
  overlay.classList.remove('is-active');
  void overlay.offsetWidth;
  overlay.classList.add('is-active');
  return new Promise((resolve) => {
    setTimeout(() => {
      overlay.classList.remove('is-active');
      setTimeout(resolve, 360);
    }, 950);
  });
}

document.getElementById('confirmLogoutBtn').addEventListener('click', async () => {
  closeLogoutModal();
  const anim = playAquaAuthTransition('logout', 'Pond Guard telemetry standing by…');
  try {
    await fetch('/api/auth/logout', { method: 'POST' });
    localStorage.removeItem('pondproof_auth_session');
  } catch {
    // Ignore
  }
  await anim;
  showPondLoginGate();
  switchView('dashboard');
});

// ================= SETTINGS & STATE =================
const STORAGE_KEYS = {
  doMin: 'pondproof_cfg_do_min',
  tempMax: 'pondproof_cfg_temp_max',
  turbMax: 'pondproof_cfg_turb_max',
  tdsMax: 'pondproof_cfg_tds_max',
  apiUrl: 'pondproof_cfg_api_url',
  enableNotifs: 'pondproof_cfg_enable_notifs',
  ruleDoMotor: 'pondproof_rule_do_motor',
  ruleTempFan: 'pondproof_rule_temp_fan',
  ruleTurbPump: 'pondproof_rule_turb_pump',
  ackAlertKey: 'pondproof_ack_alert_key',
  voiceLang: 'pondproof_voice_lang'
};

function loadConfig() {
  const doMinEl = document.getElementById('cfgDoMin');
  const tempMaxEl = document.getElementById('cfgTempMax');
  const turbMaxEl = document.getElementById('cfgTurbMax');
  const tdsMaxEl = document.getElementById('cfgTdsMax');
  const apiUrlEl = document.getElementById('cfgApiUrl');
  const notifsEl = document.getElementById('cfgEnableNotifs');
  const ruleDoEl = document.getElementById('ruleAutoDoMotor');
  const ruleTempEl = document.getElementById('ruleAutoTempFan');
  const ruleTurbEl = document.getElementById('ruleAutoTurbPump');

  const savedDo = localStorage.getItem(STORAGE_KEYS.doMin);
  const savedTemp = localStorage.getItem(STORAGE_KEYS.tempMax);
  const savedTurb = localStorage.getItem(STORAGE_KEYS.turbMax);
  const savedTds = localStorage.getItem(STORAGE_KEYS.tdsMax);
  const savedApi = localStorage.getItem(STORAGE_KEYS.apiUrl);
  const savedNotifs = localStorage.getItem(STORAGE_KEYS.enableNotifs);
  const savedRuleDo = localStorage.getItem(STORAGE_KEYS.ruleDoMotor);
  const savedRuleTemp = localStorage.getItem(STORAGE_KEYS.ruleTempFan);
  const savedRuleTurb = localStorage.getItem(STORAGE_KEYS.ruleTurbPump);

  if (savedDo && doMinEl) doMinEl.value = savedDo;
  if (savedTemp && tempMaxEl) tempMaxEl.value = savedTemp;
  if (savedTurb && turbMaxEl) turbMaxEl.value = savedTurb;
  if (savedTds && tdsMaxEl) tdsMaxEl.value = savedTds;
  if (savedApi && apiUrlEl && savedApi !== '/api/v1/sensors/latest') apiUrlEl.value = savedApi;
  if (savedNotifs !== null && notifsEl) notifsEl.checked = savedNotifs === 'true';
  if (savedRuleDo !== null && ruleDoEl) ruleDoEl.checked = savedRuleDo === 'true';
  if (savedRuleTemp !== null && ruleTempEl) ruleTempEl.checked = savedRuleTemp === 'true';
  if (savedRuleTurb !== null && ruleTurbEl) ruleTurbEl.checked = savedRuleTurb === 'true';

  const savedLang = localStorage.getItem(STORAGE_KEYS.voiceLang) || 'en';
  const vSel = document.getElementById('voiceLangSelect');
  const cfgVSel = document.getElementById('cfgVoiceLang');
  if (vSel) vSel.value = savedLang;
  if (cfgVSel) cfgVSel.value = savedLang;
}

function getConfig() {
  return {
    doMin: parseFloat(document.getElementById('cfgDoMin')?.value || '5.0'),
    tempMax: parseFloat(document.getElementById('cfgTempMax')?.value || '32.0'),
    turbMax: parseFloat(document.getElementById('cfgTurbMax')?.value || '70.0'),
    tdsMax: parseFloat(document.getElementById('cfgTdsMax')?.value || '28.0'),
    apiUrl: (document.getElementById('cfgApiUrl')?.value || '/api/state').trim() || '/api/state',
    enableNotifs: document.getElementById('cfgEnableNotifs')?.checked ?? true,
    ruleDoMotor: document.getElementById('ruleAutoDoMotor')?.checked ?? true,
    ruleTempFan: document.getElementById('ruleAutoTempFan')?.checked ?? true,
    ruleTurbPump: document.getElementById('ruleAutoTurbPump')?.checked ?? false
  };
}

loadConfig();

// ================= LIVE STREAM STATE (NO SYNTHETIC FALLBACK) =================
const EMPTY_CHART = {
  labels: [],
  temp: [],
  phDisplay: [],
  phActual: [],
  tds: [],
  turb: [],
  doDisplay: [],
  doActual: []
};

let currentRange = '6h';
let activeChartPack = { ...EMPTY_CHART };
let lastBackendState = null;
let lastExportRows = [];
let latestAlertKey = '';

// ================= CHART.JS SETUP =================
const ctx = document.getElementById('sensorTrendsChart').getContext('2d');

function makeGradient(r, g, b) {
  const grad = ctx.createLinearGradient(0, 0, 0, 230);
  grad.addColorStop(0, `rgba(${r}, ${g}, ${b}, 0.16)`);
  grad.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0.0)`);
  return grad;
}

const trendsChart = new Chart(ctx, {
  type: 'line',
  data: {
    labels: activeChartPack.labels,
    datasets: [
      {
        label: 'Temperature',
        data: activeChartPack.temp,
        borderColor: '#EF4444',
        backgroundColor: makeGradient(239, 68, 68),
        borderWidth: 2.5,
        tension: 0.44,
        fill: true,
        pointRadius: 3,
        pointHoverRadius: 6,
        pointBackgroundColor: '#EF4444'
      },
      {
        label: 'pH',
        data: activeChartPack.phDisplay,
        borderColor: '#2563EB',
        backgroundColor: makeGradient(37, 99, 235),
        borderWidth: 2.5,
        tension: 0.44,
        fill: true,
        pointRadius: 3,
        pointHoverRadius: 6,
        pointBackgroundColor: '#2563EB'
      },
      {
        label: 'TDS',
        data: activeChartPack.tds,
        borderColor: '#10B981',
        backgroundColor: makeGradient(16, 185, 129),
        borderWidth: 2.5,
        tension: 0.44,
        fill: true,
        pointRadius: 3,
        pointHoverRadius: 6,
        pointBackgroundColor: '#10B981'
      },
      {
        label: 'Turbidity',
        data: activeChartPack.turb,
        borderColor: '#F59E0B',
        backgroundColor: makeGradient(245, 158, 11),
        borderWidth: 2.5,
        tension: 0.44,
        fill: true,
        pointRadius: 3,
        pointHoverRadius: 6,
        pointBackgroundColor: '#F59E0B'
      },
      {
        label: 'Dissolved O₂',
        data: activeChartPack.doDisplay,
        borderColor: '#059669',
        backgroundColor: makeGradient(5, 150, 105),
        borderWidth: 2.5,
        tension: 0.44,
        fill: true,
        pointRadius: 3,
        pointHoverRadius: 6,
        pointBackgroundColor: '#059669'
      }
    ]
  },
  options: {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: 'index', intersect: false },
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: 'rgba(11, 59, 36, 0.94)',
        titleFont: { family: 'Manrope', size: 12, weight: '700' },
        bodyFont: { family: 'Inter', size: 12 },
        padding: 10,
        cornerRadius: 10,
        callbacks: {
          label: function(context) {
            const dsIndex = context.datasetIndex;
            const idx = context.dataIndex;
            if (dsIndex === 0) return ` Temperature: ${Number(context.parsed.y).toFixed(1)} °C`;
            if (dsIndex === 1) return ` pH Level: ${Number(activeChartPack.phActual[idx]).toFixed(2)}`;
            if (dsIndex === 2) return ` Salinity / TDS: ${Number(context.parsed.y).toFixed(1)} ppt`;
            if (dsIndex === 3) return ` Turbidity: ${Number(context.parsed.y).toFixed(1)} NTU`;
            if (dsIndex === 4) return ` Dissolved O₂: ${Number(activeChartPack.doActual[idx]).toFixed(1)} mg/L`;
            return context.formattedValue;
          }
        }
      }
    },
    scales: {
      y: {
        min: 0,
        max: 45,
        ticks: {
          color: '#4B6355',
          font: { family: 'Inter', size: 11, weight: '500' }
        },
        grid: { color: 'rgba(15, 59, 34, 0.07)' },
        border: { display: false }
      },
      x: {
        ticks: {
          color: '#4B6355',
          font: { family: 'Inter', size: 11, weight: '500' }
        },
        grid: { color: 'rgba(15, 59, 34, 0.05)' },
        border: { display: false }
      }
    }
  }
});

function updateChartFromHistory(history) {
  if (!Array.isArray(history) || history.length === 0) {
    activeChartPack = { ...EMPTY_CHART };
    trendsChart.data.labels = [];
    trendsChart.data.datasets.forEach(ds => {
      ds.data = [];
    });
    trendsChart.update('none');
    return;
  }

  const nowMs = Date.now();
  const rangeHours = { '1h': 1, '6h': 6, '24h': 24, '7d': 168 }[currentRange] || 6;
  const cutoffMs = nowMs - rangeHours * 3600 * 1000;

  let filtered = history.filter(item => {
    const t = Date.parse(item.timestamp);
    return Number.isNaN(t) || t >= cutoffMs;
  });
  if (filtered.length === 0) filtered = history.slice(-12);

  if (filtered.length === 1) {
    const only = filtered[0];
    const t0 = new Date(Date.parse(only.timestamp) - 5 * 60 * 1000);
    filtered = [{ ...only, timestamp: t0.toISOString() }, only];
  }

  const labels = filtered.map(item => {
    const d = new Date(item.timestamp);
    if (Number.isNaN(d.getTime())) return '--';
    if (currentRange === '7d') {
      return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
    }
    return d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', hour12: true });
  });

  const temp = filtered.map(item => Number(item.readings.temp_c));
  const phActual = filtered.map(item => Number(item.readings.ph));
  const phDisplay = phActual.map(v => Number((v * 3.0).toFixed(2)));
  const tds = filtered.map(item => Number(item.readings.tds_ppt));
  const turb = filtered.map(item => Number(item.readings.turbidity_ntu));
  const doActual = filtered.map(item => Number(item.readings.do_mg_l));
  const doDisplay = doActual.map(v => Number((v * 2.5).toFixed(2)));

  const maxVal = Math.max(35, ...temp, ...phDisplay, ...tds, ...turb, ...doDisplay);
  trendsChart.options.scales.y.max = Math.ceil((maxVal + 5) / 10) * 10;

  activeChartPack = { labels, temp, phDisplay, phActual, tds, turb, doDisplay, doActual };
  trendsChart.data.labels = labels;
  trendsChart.data.datasets[0].data = temp;
  trendsChart.data.datasets[1].data = phDisplay;
  trendsChart.data.datasets[2].data = tds;
  trendsChart.data.datasets[3].data = turb;
  trendsChart.data.datasets[4].data = doDisplay;
  trendsChart.update('none');
}

// Time filter buttons
document.querySelectorAll('.time-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.time-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentRange = btn.dataset.range;
    if (lastBackendState && Array.isArray(lastBackendState.history)) {
      updateChartFromHistory(lastBackendState.history);
    }
  });
});

// Custom Legend & Sensor Card Click to Toggle Series
function toggleDataset(index) {
  const meta = trendsChart.getDatasetMeta(index);
  meta.hidden = meta.hidden === null ? !trendsChart.data.datasets[index].hidden : null;
  const legendBtn = document.querySelector(`.legend-pill[data-ds="${index}"]`);
  if (legendBtn) legendBtn.classList.toggle('muted', Boolean(meta.hidden));
  trendsChart.update();
}

document.querySelectorAll('.legend-pill').forEach(btn => {
  btn.addEventListener('click', () => toggleDataset(Number(btn.dataset.ds)));
});

document.querySelectorAll('.sensor-card[data-series]').forEach(card => {
  card.addEventListener('click', () => toggleDataset(Number(card.dataset.series)));
});

// ================= HELPERS =================
function formatDelta(curr, prev, decimals) {
  if (prev === null || prev === undefined || Number.isNaN(prev)) {
    return { text: `↑ +${(0).toFixed(decimals)}`, up: true };
  }
  const diff = curr - prev;
  const arrow = diff >= 0 ? '↑' : '↓';
  const sign = diff >= 0 ? '+' : '';
  return { text: `${arrow} ${sign}${diff.toFixed(decimals)}`, up: diff >= 0 };
}

function setTrendElement(elId, deltaObj) {
  const el = document.getElementById(elId);
  if (!el) return;
  el.textContent = deltaObj.text;
  el.className = `sensor-trend ${deltaObj.up ? 'trend-up' : 'trend-down'}`;
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function formatDateTime(isoStr) {
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return isoStr || '--';
  const datePart = d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  const timePart = d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hour12: true });
  return `${datePart} • ${timePart}`;
}

function renderStatusBadge(ledState, overCustomLimit) {
  if (ledState === 'BLINK_RED') {
    return '<span class="table-pill pill-alert">Sensor Fault</span>';
  }
  if (ledState === 'RED' || overCustomLimit) {
    return '<span class="table-pill pill-alert">Alert</span>';
  }
  if (ledState === 'AMBER') {
    return '<span class="table-pill pill-watch">Watch</span>';
  }
  return '<span class="table-pill">Optimal</span>';
}

function updateSensorGauge(index, valueText, rangeText, pct, ledState, overCustomLimit) {
  const cards = document.querySelectorAll('#gaugesGrid .gauge-card');
  const card = cards[index];
  if (!card) return;

  const clamped = Math.max(0.04, Math.min(0.98, pct));
  const arc = card.querySelector('.arc-fill');
  const needle = card.querySelector('.arc-needle');
  const valEl = card.querySelector('.reading-val');
  const rangeEl = card.querySelector('.reading-range');
  const badgeEl = card.querySelector('.optimal-badge');

  if (valEl) valEl.textContent = valueText;
  if (rangeEl && rangeText) rangeEl.textContent = rangeText;
  if (arc) {
    arc.setAttribute('data-pct', String(clamped));
    arc.style.strokeDashoffset = 188.5 - 188.5 * clamped;
    if (ledState === 'BLINK_RED' || ledState === 'RED' || overCustomLimit) {
      arc.style.stroke = '#EF4444';
    } else if (ledState === 'AMBER') {
      arc.style.stroke = '#F59E0B';
    } else if (ledState === 'GREEN') {
      arc.style.stroke = '#16A34A';
    }
  }
  if (needle) {
    needle.setAttribute('transform', `rotate(${-90 + clamped * 180} 80 80)`);
  }
  if (badgeEl) {
    let cls = 'optimal-badge';
    let label = 'Optimal';
    if (ledState === 'BLINK_RED') {
      cls += ' badge-alert';
      label = 'Sensor Fault';
    } else if (ledState === 'RED' || overCustomLimit) {
      cls += ' badge-alert';
      label = 'Alert';
    } else if (ledState === 'AMBER') {
      cls += ' badge-watch';
      label = 'Watch';
    }
    badgeEl.className = cls;
    badgeEl.innerHTML = `<span class="dot"></span> ${label}`;
  }
}

function animateAllGauges() {
  const arcLength = 188.5;
  document.querySelectorAll('#gaugesGrid .gauge-card').forEach((card) => {
    const arc = card.querySelector('.arc-fill');
    const needle = card.querySelector('.arc-needle');
    if (!arc || !needle) return;
    const pct = parseFloat(arc.getAttribute('data-pct')) || 0.5;
    arc.style.strokeDashoffset = arcLength - arcLength * pct;
    needle.setAttribute('transform', `rotate(${-90 + pct * 180} 80 80)`);
  });
}

document.addEventListener('DOMContentLoaded', () => {
  requestAnimationFrame(() => animateAllGauges());
});

function syncSpeciesProfileLabels(speciesProfile, meta) {
  const sp = speciesProfile || {};
  const spName = sp.species_name || 'Whiteleg Shrimp (Vannamei)';
  const shortName = spName.split('(')[0].trim();

  const statLbl = document.getElementById('statCreatureLabel');
  if (statLbl) statLbl.textContent = `Healthy ${shortName}`;

  const pill = document.getElementById('speciesActivePill');
  if (pill) pill.textContent = spName;

  const activePond = document.getElementById('profileActivePond');
  if (activePond) activePond.textContent = `Pond A (${spName})`;

  const ecoDesc = document.getElementById('profileEcosystemDesc');
  if (ecoDesc && sp.ecosystem_label) ecoDesc.textContent = `${sp.ecosystem_label} • Calibrated`;

  if (meta) {
    const cfg = getConfig();
    const tempLow = meta.temp_c?.safe?.[0] ?? 25;
    const phRange = meta.ph?.safe ?? [7.4, 8.6];
    const tdsRange = meta.tds_ppt?.safe ?? [10, 28];
    const turbLow = meta.turbidity_ntu?.safe?.[0] ?? 15;
    const doRange = meta.do_mg_l?.safe ?? [5.0, 9.5];

    const rTemp = document.getElementById('rangeTemp');
    const rPh = document.getElementById('rangePh');
    const rTds = document.getElementById('rangeTds');
    const rTurb = document.getElementById('rangeTurb');
    const rDo = document.getElementById('rangeDo');
    if (rTemp) rTemp.textContent = `Ideal Range: ${tempLow} – ${cfg.tempMax} °C`;
    if (rPh) rPh.textContent = `Ideal Range: ${phRange[0]} – ${phRange[1]}`;
    if (rTds) rTds.textContent = `Ideal Range: ${tdsRange[0]} – ${cfg.tdsMax} ppt`;
    if (rTurb) rTurb.textContent = `Ideal Range: ${turbLow} – ${cfg.turbMax} NTU`;
    if (rDo) rDo.textContent = `Ideal Range: ${cfg.doMin} – ${doRange[1]} mg/L`;
  }
}

function renderAwaitingLiveInput(latest, serverInfo, meta, cfg) {
  syncSpeciesProfileLabels(latest?.species_profile, meta);
  const connLabel = document.getElementById('connectionLabel');
  const connWrap = document.getElementById('connectionBadgeWrap');
  if (connLabel) connLabel.textContent = 'Waiting Input';
  if (connWrap) connWrap.title = 'Ready for ESP32 (Wired COM7 or Wireless Wi-Fi)';

  ['valTemp', 'valPh', 'valTds', 'valTurb', 'valDo'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.textContent = '--';
  });
  ['trendTemp', 'trendPh', 'trendTds', 'trendTurb', 'trendDo'].forEach(id => {
    const el = document.getElementById(id);
    if (el) {
      el.textContent = '--';
      el.className = 'sensor-trend trend-up';
    }
  });

  const banner = document.getElementById('healthBanner');
  if (banner) banner.classList.remove('warning-state');
  const hbTitle = document.getElementById('healthBannerTitle');
  const hbSub = document.getElementById('healthBannerSub');
  if (hbTitle) hbTitle.textContent = 'Waiting for Live Sensor Input';
  if (hbSub) hbSub.textContent = 'Select Wired (COM7) or Wireless (Wi-Fi) in Settings to stream ESP32 readings.';

  const aiTitle = document.getElementById('aiStatusTitle');
  const aiDesc = document.getElementById('aiStatusDesc');
  const proTipsList = document.getElementById('proTipsList');
  if (aiTitle) aiTitle.textContent = 'Waiting for ESP32 Stream';
  if (aiDesc) aiDesc.textContent = latest.analysis?.pond_summary || 'Connect the ESP32 via Wired USB (COM7) or Wi-Fi in Settings to compute live recommendations.';
  if (proTipsList) {
    const tips = Array.isArray(latest.analysis?.suggestions) ? latest.analysis.suggestions : [];
    proTipsList.innerHTML = tips.map(tip => `
      <li class="pro-tip-item">
        <span class="tip-check-icon"><i data-lucide="cpu" style="width:11px;height:11px;"></i></span>
        <span>${escapeHtml(tip)}</span>
      </li>`).join('');
  }

  document.getElementById('recentAlertTitle').textContent = 'Awaiting live telemetry.';
  document.getElementById('recentAlertSub').textContent = 'Connect ESP32 via Wired (COM7) or Wi-Fi in Settings to start streaming.';
  document.getElementById('statFish').textContent = '--';
  document.getElementById('statQuality').textContent = '--';
  document.getElementById('statQuality').className = 'stat-value';
  document.getElementById('statUptime').textContent = '--';

  updateChartFromHistory([]);

  document.querySelectorAll('#gaugesGrid .gauge-card').forEach(card => {
    const valEl = card.querySelector('.reading-val');
    if (valEl) valEl.textContent = '--';
    const badgeEl = card.querySelector('.optimal-badge');
    if (badgeEl) {
      badgeEl.className = 'optimal-badge';
      badgeEl.innerHTML = '<span class="dot"></span> Waiting';
    }
  });

  const tbody = document.getElementById('analyticsTableBody');
  if (tbody) {
    tbody.innerHTML = `
      <tr>
        <td colspan="6" class="text-center text-muted py-3">
          Waiting for live ESP32 sensor input (Wired COM7 or Wireless Wi-Fi in Settings).
        </td>
      </tr>`;
  }
  ['pdMetricTemp', 'pdMetricPh', 'pdMetricTurb', 'pdMetricDo'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.textContent = '--';
  });
  ['pdStatusTemp', 'pdStatusPh', 'pdStatusTurb', 'pdStatusDo'].forEach(id => {
    const el = document.getElementById(id);
    if (el) {
      el.textContent = 'Waiting';
      el.classList.remove('pd-alert');
    }
  });
  const pdBanner = document.getElementById('pdHealthBanner');
  if (pdBanner) {
    pdBanner.classList.remove('warn-state');
    const pdTitle = document.getElementById('pdBannerTitle');
    const pdSub = document.getElementById('pdBannerSub');
    if (pdTitle) pdTitle.textContent = 'Awaiting Live Pond Telemetry';
    if (pdSub) pdSub.textContent = 'Upload or test a fish specimen anytime; water telemetry syncs automatically when sensors stream.';
  }
  lastExportRows = [];
  const badgeEl = document.querySelector('.alert-badge-count');
  if (badgeEl) badgeEl.style.display = 'none';
  if (window.lucide) window.lucide.createIcons();
}

// ================= BACKEND STATE RENDERING =================
function applyBackendState(state) {
  if (!state || !state.latest) return;
  lastBackendState = state;
  if (typeof renderR1DualPondView === 'function') {
    renderR1DualPondView(state);
  }
  if (typeof renderR2View === 'function') {
    renderR2View(state);
  }
  if (typeof renderR3AnalyticsHub === 'function') {
    renderR3AnalyticsHub(state);
  }
  if (typeof syncEmergencyTakeover === 'function') {
    syncEmergencyTakeover(state.emergency_alert);
  }
  if (typeof renderR4SecurityView === 'function') {
    renderR4SecurityView(state);
  }
  if (window.R5I18n) {
    window.R5I18n.maybeAutoSpeakAlert(state);
    requestAnimationFrame(() => window.R5I18n.applyDynamicTranslations());
  }

  const lanHint = document.getElementById('mobileLanHint');
  if (lanHint && state.server_info?.lan_ip) {
    lanHint.textContent = `LAN: ${state.server_info.lan_ip}:${state.server_info.port || 8000}`;
  }

  const latest = state.latest;
  const history = Array.isArray(state.history) ? state.history : [];
  const meta = state.channel_meta || {};
  const cfg = getConfig();

  if (!latest.has_live_data || !latest.readings) {
    renderAwaitingLiveInput(latest, state.server_info, meta, cfg);
    return;
  }

  syncSpeciesProfileLabels(state.species_profile || latest.species_profile, meta);

  const prev = history.length >= 2 ? history[history.length - 2].readings : null;
  const r = latest.readings;
  const an = latest.analysis;
  const tr = latest.trust;
  const mc = latest.manual_context || {};
  const leds = latest.led_states || {};

  // Connection badge
  const connLabel = document.getElementById('connectionLabel');
  const connWrap = document.getElementById('connectionBadgeWrap');
  if (connLabel) {
    if (latest.source_type === 'HIL_5_KNOB_RIG' || String(latest.source_type).startsWith('ESP32')) {
      connLabel.textContent = 'ESP32 Live';
    } else if (String(latest.source_type).startsWith('MOBILE_')) {
      connLabel.textContent = 'Mobile Live';
    } else {
      connLabel.textContent = 'Live';
    }
  }
  if (connWrap) {
    connWrap.title = `Connected to PONDPROOF AI Backend (${latest.source_type})`;
  }

  // 5 Sensor Cards
  document.getElementById('valTemp').textContent = Number(r.temp_c).toFixed(1);
  setTrendElement('trendTemp', formatDelta(r.temp_c, prev ? prev.temp_c : null, 1));

  document.getElementById('valPh').textContent = Number(r.ph).toFixed(2);
  setTrendElement('trendPh', formatDelta(r.ph, prev ? prev.ph : null, 2));

  document.getElementById('valTds').textContent = Number(r.tds_ppt).toFixed(1);
  setTrendElement('trendTds', formatDelta(r.tds_ppt, prev ? prev.tds_ppt : null, 1));

  document.getElementById('valTurb').textContent = Number(r.turbidity_ntu).toFixed(1);
  setTrendElement('trendTurb', formatDelta(r.turbidity_ntu, prev ? prev.turbidity_ntu : null, 1));

  document.getElementById('valDo').textContent = Number(r.do_mg_l).toFixed(1);
  setTrendElement('trendDo', formatDelta(r.do_mg_l, prev ? prev.do_mg_l : null, 1));

  // Ideal range pills synced with backend + user settings
  const tempLow = meta.temp_c?.safe?.[0] ?? 25;
  const phRange = meta.ph?.safe ?? [7.4, 8.6];
  const tdsRange = meta.tds_ppt?.safe ?? [10, 28];
  const turbLow = meta.turbidity_ntu?.safe?.[0] ?? 15;
  const doRange = meta.do_mg_l?.safe ?? [5.0, 9.5];

  document.getElementById('rangeTemp').textContent = `Ideal Range: ${tempLow} – ${cfg.tempMax} °C`;
  document.getElementById('rangePh').textContent = `Ideal Range: ${phRange[0]} – ${phRange[1]}`;
  document.getElementById('rangeTds').textContent = `Ideal Range: ${tdsRange[0]} – ${cfg.tdsMax} ppt`;
  document.getElementById('rangeTurb').textContent = `Ideal Range: ${turbLow} – ${cfg.turbMax} NTU`;
  document.getElementById('rangeDo').textContent = `Ideal Range: ${cfg.doMin} – ${doRange[1]} mg/L`;

  // Hero Health Banner
  const lowDo = r.do_mg_l < cfg.doMin;
  const overTemp = r.temp_c > cfg.tempMax;
  const overTurb = r.turbidity_ntu > cfg.turbMax;
  const overTds = r.tds_ppt > cfg.tdsMax;
  const isHealthy =
    tr.trust_status === 'TRUSTED' &&
    an.risk_level === 'NORMAL' &&
    !lowDo &&
    !overTemp &&
    !overTurb &&
    !overTds;

  // Evaluate threshold notifications & smart pond automations
  evaluateThresholdsAndAutomations(r, mc, cfg, { lowDo, overTemp, overTurb, overTds });

  const banner = document.getElementById('healthBanner');
  const shieldIcon = document.getElementById('healthShieldIcon');
  if (isHealthy) {
    banner.classList.remove('warning-state');
    document.getElementById('healthBannerTitle').textContent = 'Pond Conditions are Healthy';
    document.getElementById('healthBannerSub').textContent = 'All parameters are within optimal range.';
    if (shieldIcon) shieldIcon.innerHTML = '<i data-lucide="shield-check" style="width:24px;height:24px;"></i>';
  } else {
    banner.classList.add('warning-state');
    let titleText = an.pond_title;
    let subText = `${an.risk_level} • Risk ${an.risk_score}/100 • Trust ${tr.trust_score}%`;
    if (an.risk_level === 'NORMAL' && (overTemp || overTurb)) {
      titleText = overTurb ? 'Attention Needed: High Turbidity' : 'Attention Needed: High Temperature';
      subText = overTurb
        ? `Turbidity (${r.turbidity_ntu.toFixed(1)} NTU) exceeds ${cfg.turbMax} NTU threshold.`
        : `Temperature (${r.temp_c.toFixed(1)} °C) exceeds ${cfg.tempMax} °C threshold.`;
    }
    document.getElementById('healthBannerTitle').textContent = titleText;
    document.getElementById('healthBannerSub').textContent = subText;
    if (shieldIcon) shieldIcon.innerHTML = '<i data-lucide="shield-alert" style="width:24px;height:24px;"></i>';
  }

  // AI Suggestions Panel
  const aiTitle = document.getElementById('aiStatusTitle');
  const aiDesc = document.getElementById('aiStatusDesc');
  const aiStatusIcon = document.getElementById('aiStatusIcon');
  const proTipsList = document.getElementById('proTipsList');

  aiTitle.textContent = isHealthy ? 'All Parameters are Optimal!' : an.pond_title;
  aiDesc.textContent = an.pond_summary;
  const aiGeminiBadge = document.getElementById('aiGeminiBadge');
  if (aiGeminiBadge) {
    aiGeminiBadge.classList.toggle('d-none', !an.gemini_enhanced);
  }
  if (aiStatusIcon) {
    aiStatusIcon.className = isHealthy ? 'tip-check-icon ai-main-icon' : 'tip-check-icon tip-warn-icon ai-main-icon';
    aiStatusIcon.innerHTML = isHealthy
      ? '<i data-lucide="check" style="width:13px;height:13px;"></i>'
      : '<i data-lucide="alert-triangle" style="width:13px;height:13px;"></i>';
  }

  const tips = Array.isArray(an.suggestions) ? an.suggestions.slice(0, 3) : [];
  proTipsList.innerHTML = tips
    .map(
      tip => `
      <li class="pro-tip-item">
        <span class="tip-check-icon ${isHealthy ? '' : 'tip-warn-icon'}">
          <i data-lucide="${isHealthy ? 'check' : 'alert-circle'}" style="width:11px;height:11px;"></i>
        </span>
        <span>${escapeHtml(tip)}</span>
      </li>`
    )
    .join('');

  // Recent Alerts preview
  const faults = Array.isArray(tr.faults) ? tr.faults : [];
  const incidents = Array.isArray(state.incidents) ? state.incidents : [];
  const alertTitle = document.getElementById('recentAlertTitle');
  const alertSub = document.getElementById('recentAlertSub');
  const alertIcon = document.getElementById('recentAlertIcon');

  if (faults.length > 0) {
    alertTitle.textContent = faults[0].code.replace(/_/g, ' ');
    alertSub.textContent = faults[0].detail;
    if (alertIcon) {
      alertIcon.style.background = '#EF4444';
      alertIcon.innerHTML = '<i data-lucide="alert-triangle" style="width:18px;height:18px;"></i>';
    }
  } else if (!isHealthy) {
    alertTitle.textContent = an.pond_title;
    alertSub.textContent = `ML Confidence ${an.ml_confidence_pct}% • ${an.first_mover}`;
    if (alertIcon) {
      alertIcon.style.background = '#F59E0B';
      alertIcon.innerHTML = '<i data-lucide="alert-circle" style="width:18px;height:18px;"></i>';
    }
  } else {
    alertTitle.textContent = 'No alerts at the moment.';
    alertSub.textContent = 'Your pond is in a healthy state.';
    if (alertIcon) {
      alertIcon.style.background = '#22A049';
      alertIcon.innerHTML = '<i data-lucide="check" style="width:18px;height:18px;"></i>';
    }
  }

  // Quick Stats
  const fishHealthPct = Math.max(5, Math.min(99, Math.round(100 - an.risk_score)));
  const qualityMap = {
    NORMAL: { text: 'Excellent', cls: 'stat-value excellent' },
    WATCH: { text: 'Good', cls: 'stat-value excellent' },
    ELEVATED: { text: 'Moderate', cls: 'stat-value text-warning' },
    CRITICAL: { text: 'Critical', cls: 'stat-value text-danger' },
    SENSOR_FAULT: { text: 'Unverified', cls: 'stat-value text-warning' }
  };
  const qInfo = qualityMap[an.risk_level] || qualityMap.NORMAL;
  document.getElementById('statFish').textContent = `${fishHealthPct}%`;
  document.getElementById('statQuality').textContent = qInfo.text;
  document.getElementById('statQuality').className = qInfo.cls;
  document.getElementById('statUptime').textContent = `${Number(tr.trust_score).toFixed(1).replace('.0', '')}%`;

  // Aerator Photo Badge
  const aeratorStatusEl = document.getElementById('aeratorPhotoStatus');
  if (aeratorStatusEl) {
    aeratorStatusEl.textContent = mc.aerator_running
      ? 'Aerators Active • Pond #1'
      : 'Aerators OFF • Pond #1';
  }

  // Chart.js Trends
  updateChartFromHistory(history);

  // Analytics Table & CSV snapshot
  const calcBounds = (key) => {
    const vals = history.map(h => Number(h.readings[key])).filter(v => !Number.isNaN(v));
    if (vals.length === 0) return [r[key], r[key]];
    return [Math.min(...vals), Math.max(...vals)];
  };

  const rowsMeta = [
    {
      name: 'Temperature',
      key: 'temp_c',
      unit: '°C',
      dec: 1,
      range: `${tempLow} – ${cfg.tempMax} °C`,
      gaugeMin: meta.temp_c?.min ?? 10,
      gaugeMax: meta.temp_c?.max ?? 38,
      over: overTemp
    },
    {
      name: 'pH Level',
      key: 'ph',
      unit: '',
      dec: 2,
      range: `${phRange[0]} – ${phRange[1]}`,
      gaugeMin: meta.ph?.min ?? 5.5,
      gaugeMax: meta.ph?.max ?? 9.5,
      over: r.ph < phRange[0] || r.ph > phRange[1]
    },
    {
      name: 'Salinity / TDS',
      key: 'tds_ppt',
      unit: 'ppt',
      dec: 1,
      range: `${tdsRange[0]} – ${cfg.tdsMax} ppt`,
      gaugeMin: meta.tds_ppt?.min ?? 0,
      gaugeMax: meta.tds_ppt?.max ?? 36,
      over: overTds
    },
    {
      name: 'Turbidity',
      key: 'turbidity_ntu',
      unit: 'NTU',
      dec: 1,
      range: `${turbLow} – ${cfg.turbMax} NTU`,
      gaugeMin: meta.turbidity_ntu?.min ?? 0,
      gaugeMax: Math.max(100, Number(cfg.turbMax) + 30),
      over: overTurb
    },
    {
      name: 'Dissolved O₂',
      key: 'do_mg_l',
      unit: 'mg/L',
      dec: 1,
      range: `${cfg.doMin} – ${doRange[1]} mg/L`,
      gaugeMin: meta.do_mg_l?.min ?? 0,
      gaugeMax: meta.do_mg_l?.max ?? 12,
      over: lowDo
    }
  ];

  rowsMeta.forEach((row, idx) => {
    const val = Number(r[row.key]);
    const u = row.unit ? ` ${row.unit}` : '';
    const pct = (val - row.gaugeMin) / (row.gaugeMax - row.gaugeMin);
    updateSensorGauge(idx, `${val.toFixed(row.dec)}${u}`, row.range, pct, leds[row.key], row.over);
  });

  const tbody = document.getElementById('analyticsTableBody');
  if (tbody) {
    tbody.innerHTML = rowsMeta
      .map(row => {
        const val = Number(r[row.key]);
        const [minV, maxV] = calcBounds(row.key);
        const u = row.unit ? ` ${row.unit}` : '';
        return `
          <tr>
            <td><strong>${row.name}</strong></td>
            <td>${val.toFixed(row.dec)}${u}</td>
            <td>${minV.toFixed(row.dec)}${u}</td>
            <td>${maxV.toFixed(row.dec)}${u}</td>
            <td>${row.range}</td>
            <td>${renderStatusBadge(leds[row.key], row.over)}</td>
          </tr>`;
      })
      .join('');
  }

  lastExportRows = rowsMeta.map(row => {
    const val = Number(r[row.key]).toFixed(row.dec);
    const st = leds[row.key] === 'BLINK_RED' ? 'Fault' : leds[row.key] === 'RED' || row.over ? 'Alert' : leds[row.key] === 'AMBER' ? 'Watch' : 'Optimal';
    return `${row.name},${val},${row.unit || 'pH'},${row.range},${st}`;
  });

  // Alerts Log & Sidebar Badge
  const alertsContainer = document.getElementById('alertsListContainer');
  const alertItems = [];

  faults.forEach(f => {
    alertItems.push({
      title: `Sensor Fault: ${f.code.replace(/_/g, ' ')}`,
      detail: f.detail,
      time: formatDateTime(latest.timestamp),
      badge: 'Fault',
      cardCls: 'bg-danger-subtle bg-opacity-25',
      badgeCls: 'bg-danger text-white'
    });
  });

  incidents.forEach(inc => {
    const isCrit = inc.severity === 'CRITICAL' || inc.severity === 'SENSOR_FAULT';
    alertItems.push({
      title: inc.title,
      detail: `${inc.summary} (${inc.first_mover})`,
      time: formatDateTime(inc.timestamp),
      badge: inc.severity,
      cardCls: isCrit ? 'bg-danger-subtle bg-opacity-25' : 'bg-warning-subtle bg-opacity-25',
      badgeCls: isCrit ? 'bg-danger text-white' : 'bg-warning text-dark'
    });
  });

  if (alertsContainer) {
    if (alertItems.length === 0) {
      alertsContainer.innerHTML = `
        <div class="p-3 rounded-3 border bg-success-subtle bg-opacity-25 d-flex justify-content-between align-items-start gap-3">
          <div>
            <div class="fw-bold text-dark">All Systems Normal</div>
            <div class="small text-secondary">No active pond incidents or sensor faults recorded.</div>
            <div class="small text-muted mt-1">${formatDateTime(latest.timestamp)}</div>
          </div>
          <span class="badge bg-success text-white rounded-pill">Healthy</span>
        </div>`;
    } else {
      alertsContainer.innerHTML = alertItems
        .map(
          item => `
          <div class="p-3 rounded-3 border ${item.cardCls} d-flex justify-content-between align-items-start gap-3">
            <div>
              <div class="fw-bold text-dark">${escapeHtml(item.title)}</div>
              <div class="small text-secondary">${escapeHtml(item.detail)}</div>
              <div class="small text-muted mt-1">${escapeHtml(item.time)}</div>
            </div>
            <span class="badge ${item.badgeCls} rounded-pill">${escapeHtml(item.badge)}</span>
          </div>`
        )
        .join('');
    }
  }

  latestAlertKey = `${faults.length}:${incidents[0]?.id ?? 0}:${incidents[0]?.timestamp ?? ''}`;
  const ackedKey = localStorage.getItem(STORAGE_KEYS.ackAlertKey);
  const badgeEl = document.querySelector('.alert-badge-count');
  if (badgeEl) {
    if (alertItems.length > 0 && ackedKey !== latestAlertKey) {
      badgeEl.textContent = String(alertItems.length);
      badgeEl.style.display = 'inline-flex';
    } else {
      badgeEl.style.display = 'none';
    }
  }

  // Profile View metadata
  const profileSub = document.getElementById('profileSubtitle');
  if (profileSub) {
    profileSub.textContent = `PondProof AI Smart Aquaculture • Source: ${latest.source_type}`;
  }
  const cfgPhRange = document.getElementById('cfgPhRange');
  if (cfgPhRange) {
    cfgPhRange.value = `${phRange[0]} – ${phRange[1]}`;
  }

  // AI Recommendations View sync
  syncRecommendationsView(latest, r, an, tr, mc, isHealthy, meta);

  // Frontier integrations sync
  if (typeof renderSoftSensingUI === 'function') {
    renderSoftSensingUI(latest.soft_sensing, meta);
  }
  if (typeof renderBioAcousticUI === 'function' && state.bio_acoustic) {
    renderBioAcousticUI(state.bio_acoustic);
  }
  if (typeof renderRadarUI === 'function' && state.radar) {
    renderRadarUI(state.radar);
  }
  if (typeof syncPondDoctorMetrics === 'function') {
    syncPondDoctorMetrics(r, an, isHealthy, meta, cfg);
  }
  if (typeof syncPondDoctorLatest === 'function' && state.pond_doctor_latest) {
    syncPondDoctorLatest(state.pond_doctor_latest);
  }

  if (window.lucide) window.lucide.createIcons();
}

function syncRecommendationsView(latest, r, an, tr, mc, isHealthy, meta) {
  const doSafe = meta?.do_mg_l?.safe ?? [5.0, 9.5];
  const tempSafe = meta?.temp_c?.safe ?? [25.0, 32.0];
  const phSafe = meta?.ph?.safe ?? [7.4, 8.6];
  const tdsSafe = meta?.tds_ppt?.safe ?? [10.0, 28.0];
  const turbSafe = meta?.turbidity_ntu?.safe ?? [15.0, 70.0];

  const healthPill = document.getElementById('recHealthPill');
  const healthIcon = document.getElementById('recHealthIcon');
  const healthText = document.getElementById('recHealthText');
  if (healthPill && healthText && healthIcon) {
    healthPill.classList.toggle('warn-banner', !isHealthy);
    healthIcon.textContent = isHealthy ? '✓' : '!';
    const statusLabel = isHealthy ? 'Optimal' : an.risk_level;
    const gemTag = an.gemini_enhanced ? ' • ✨ Pond Doctor Confirmed' : '';
    healthText.innerHTML = `Pond Conditions: <strong>${escapeHtml(statusLabel)}</strong> • 4 AI Recommendations Active${gemTag}`;
  }

  const scoreTitle = document.getElementById('recKpiScoreTitle');
  const scoreSub = document.getElementById('recKpiScoreSub');
  if (scoreTitle) scoreTitle.textContent = `AI Prediction Score: ${Math.round(an.ml_confidence_pct)}%`;
  if (scoreSub) scoreSub.textContent = isHealthy ? '48h stable forecast' : an.pond_title;

  const warnTitle = document.getElementById('recKpiWarnTitle');
  const warnSub = document.getElementById('recKpiWarnSub');
  if (warnTitle && warnSub) {
    if (r.do_mg_l < doSafe[0]) {
      warnTitle.textContent = 'Immediate O₂ Alert';
      warnSub.textContent = `Current DO at ${r.do_mg_l.toFixed(1)} mg/L (below ${doSafe[0]} mg/L)`;
    } else {
      warnTitle.textContent = 'Pre-Dawn O₂ Warning';
      const predDip = Math.max(2.5, r.do_mg_l - 1.6).toFixed(1);
      warnSub.textContent = `Predicted 04:15 AM dip to ${predDip} mg/L`;
    }
  }

  const cardInsights = an.card_insights || {};
  const r1Src = document.getElementById('rec1Source');
  const r1Desc = document.getElementById('rec1Desc');
  if (r1Src) r1Src.textContent = `⚡ Based on Dissolved O₂ (${r.do_mg_l.toFixed(1)} mg/L) & Temp (${r.temp_c.toFixed(1)} °C)`;
  if (r1Desc && cardInsights.aeration) {
    r1Desc.textContent = cardInsights.aeration;
  }

  const r2Src = document.getElementById('rec2Source');
  const r2Desc = document.getElementById('rec2Desc');
  const r2Fill = document.getElementById('rec2RationFill');
  const r2Label = document.getElementById('rec2RationLabel');
  if (r2Src) r2Src.textContent = `🌾 Based on Turbidity (${r.turbidity_ntu.toFixed(1)} NTU) & Temp (${r.temp_c.toFixed(1)} °C)`;
  if (r2Desc && r2Fill && r2Label) {
    if (r.turbidity_ntu > turbSafe[1]) {
      r2Desc.textContent = cardInsights.feeding || `Turbidity elevated at ${r.turbidity_ntu.toFixed(1)} NTU (>${turbSafe[1]} NTU). Reduce feeding ration to 75% (9.4 kg) and inspect pond bottom for uneaten feed.`;
      r2Fill.style.width = '75%';
      r2Label.textContent = '75% reduced';
    } else {
      r2Desc.textContent = cardInsights.feeding || `Turbidity at ${r.turbidity_ntu.toFixed(1)} NTU indicates good water clarity. Maintain morning feed at 100% standard ration (12.5 kg). Monitor feed tray 2 hours post-feeding.`;
      r2Fill.style.width = '100%';
      r2Label.textContent = '100% standard';
    }
  }

  const r3Src = document.getElementById('rec3Source');
  const r3Desc = document.getElementById('rec3Desc');
  if (r3Src) r3Src.textContent = `≈ Based on Salinity (${r.tds_ppt.toFixed(1)} ppt • Target ${tdsSafe[0]}–${tdsSafe[1]} ppt)`;
  if (r3Desc) {
    r3Desc.textContent = cardInsights.salinity || `Salinity measured at ${r.tds_ppt.toFixed(1)} ppt (target ${tdsSafe[0]}–${tdsSafe[1]} ppt). Local temperature is ${r.temp_c.toFixed(1)} °C (safe ${tempSafe[0]}–${tempSafe[1]} °C).`;
  }

  const r4Src = document.getElementById('rec4Source');
  const r4Desc = document.getElementById('rec4Desc');
  const r4PhNum = document.getElementById('rec4PhNum');
  const r4PhMarker = document.getElementById('rec4PhMarker');
  if (r4Src) r4Src.textContent = `💧 Based on pH Level (${r.ph.toFixed(2)})`;
  if (r4PhNum) r4PhNum.textContent = r.ph.toFixed(2);
  if (r4PhMarker) {
    const pct = Math.max(5, Math.min(95, ((r.ph - 6.0) / 3.5) * 100));
    r4PhMarker.style.left = `${pct.toFixed(1)}%`;
  }
  if (r4Desc) {
    r4Desc.textContent =
      cardInsights.ph ||
      (r.ph >= phSafe[0] && r.ph <= phSafe[1]
        ? `pH level is stable at ${r.ph.toFixed(2)} within ideal ${phSafe[0]}–${phSafe[1]} range. Water buffering capacity remains healthy.`
        : `pH level at ${r.ph.toFixed(2)} is outside optimal ${phSafe[0]}–${phSafe[1]} range. Check pond alkalinity and perform a controlled partial water exchange before buffering.`);
  }

  const aerationStat = document.getElementById('recStatusAeration');
  if (aerationStat) {
    aerationStat.textContent = mc.aerator_running ? 'Enabled' : 'Standby';
  }

  // Dynamic High-to-Low Priority Scoring & Alignment
  const leds = latest.led_states || {};
  const aerationScore =
    r.do_mg_l < doSafe[0] || leds.do_mg_l === 'RED' || (!mc.aerator_running && r.do_mg_l < doSafe[0] + 0.8)
      ? 100
      : r.do_mg_l < doSafe[0] + 1.0 || r.temp_c > tempSafe[1] - 1.0
        ? 90
        : 85;
  const feedingScore =
    r.turbidity_ntu > turbSafe[1] || leds.turbidity_ntu === 'RED'
      ? 95
      : r.turbidity_ntu > turbSafe[1] * 0.8 || leds.turbidity_ntu === 'AMBER'
        ? 70
        : 60;
  const salinityScore =
    r.tds_ppt < tdsSafe[0] || r.tds_ppt > tdsSafe[1] || leds.tds_ppt === 'RED'
      ? 92
      : leds.tds_ppt === 'AMBER' || r.temp_c > tempSafe[1]
        ? 45
        : 40;
  const phScore =
    r.ph < phSafe[0] || r.ph > phSafe[1] || leds.ph === 'RED'
      ? 94
      : leds.ph === 'AMBER'
        ? 50
        : 20;

  alignRecommendationsByPriority({
    recCardAeration: { score: aerationScore, softId: 'rec1SoftTag', solidId: 'rec1SolidTag', defaultLabel: 'Medium - Routine' },
    recCardFeeding: { score: feedingScore, softId: 'rec2SoftTag', solidId: 'rec2SolidTag', defaultLabel: 'Medium - Routine' },
    recCardSalinity: { score: salinityScore, softId: 'rec3SoftTag', solidId: 'rec3SolidTag', defaultLabel: 'Monitoring' },
    recCardPh: { score: phScore, softId: 'rec4SoftTag', solidId: 'rec4SolidTag', defaultLabel: 'Optimal - Low' }
  });

  // 3D Bio-Core Telemetry Sync
  const stabilityPct = Math.max(5, Math.min(99, Math.round(100 - an.risk_score)));
  const el3dHealth = document.getElementById('rec3dHealthVal');
  const el3dDo = document.getElementById('rec3dDo');
  const el3dTemp = document.getElementById('rec3dTemp');
  const el3dPh = document.getElementById('rec3dPh');
  const el3dTds = document.getElementById('rec3dTds');
  if (el3dHealth) el3dHealth.textContent = `${stabilityPct}%`;
  if (el3dDo) el3dDo.textContent = r.do_mg_l.toFixed(1);
  if (el3dTemp) el3dTemp.textContent = r.temp_c.toFixed(1);
  if (el3dPh) el3dPh.textContent = r.ph.toFixed(2);
  if (el3dTds) el3dTds.textContent = r.tds_ppt.toFixed(1);
}

function alignRecommendationsByPriority(cardConfigs) {
  const grid = document.getElementById('advisoryCardsGrid');
  if (!grid) return;

  const entries = Object.entries(cardConfigs)
    .map(([id, cfg]) => ({ id, cfg, el: document.getElementById(id) }))
    .filter(item => item.el);

  let highCount = 0;
  let otherCount = 0;

  entries.forEach(item => {
    const { el, cfg } = item;
    const isDismissed = el.dataset.dismissed === '1';
    const softEl = document.getElementById(cfg.softId);
    const solidEl = document.getElementById(cfg.solidId);

    let tier = 4;
    if (cfg.score >= 80) tier = 1;
    else if (cfg.score >= 55) tier = 2;
    else if (cfg.score >= 35) tier = 3;

    if (!isDismissed && tier === 1) highCount++;
    else if (!isDismissed) otherCount++;

    el.classList.toggle('rec-high-priority', tier === 1 && !isDismissed);

    if (softEl && solidEl) {
      if (tier === 1) {
        softEl.className = 'tag-soft tag-red';
        softEl.textContent = 'High Priority';
        solidEl.className = 'tag-solid tag-red-solid';
        solidEl.textContent = '● High Priority';
      } else if (tier === 2) {
        softEl.className = 'tag-soft tag-amber';
        softEl.textContent = cfg.defaultLabel;
        solidEl.className = 'tag-solid tag-amber-solid';
        solidEl.textContent = '● Medium';
      } else if (tier === 3) {
        softEl.className = 'tag-soft tag-blue';
        softEl.textContent = 'Monitoring';
        solidEl.className = 'tag-solid tag-blue-solid';
        solidEl.textContent = '● Monitoring';
      } else {
        softEl.className = 'tag-soft tag-green';
        softEl.textContent = 'Low - Optimal';
        solidEl.className = 'tag-solid tag-green-solid';
        solidEl.textContent = '● Low Priority';
      }
    }

    item.effectiveScore = isDismissed ? cfg.score - 1000 : cfg.score;
    el.dataset.priorityScore = String(item.effectiveScore);
  });

  // Sort strictly from High Priority to Low Priority
  entries.sort((a, b) => b.effectiveScore - a.effectiveScore);

  const currentOrder = Array.from(grid.children).map(c => c.id).join(',');
  const nextOrder = entries.map(e => e.id).join(',');
  if (currentOrder !== nextOrder) {
    entries.forEach((item, idx) => {
      item.el.classList.remove('float-delay-1', 'float-delay-2', 'float-delay-3', 'float-delay-4');
      item.el.classList.add(`float-delay-${(idx % 4) + 1}`);
      grid.appendChild(item.el);
    });
  }

  const kpiLegend = document.getElementById('recKpiActiveLegend');
  if (kpiLegend) {
    kpiLegend.innerHTML = `
      <li><span class="dot red"></span> ${highCount} High Priority</li>
      <li><span class="dot teal"></span> ${otherCount} Medium / Low</li>
    `;
  }
  const applyAllBtn = document.getElementById('recApplyAllBtn');
  if (applyAllBtn) {
    applyAllBtn.textContent = `✓ Apply All Recommended (${highCount})`;
  }
}

// ================= BACKEND POLLING & ACTIONS =================
let isFetchingState = false;
async function fetchBackendState() {
  if (isFetchingState) return;
  isFetchingState = true;
  const { apiUrl } = getConfig();
  try {
    const res = await fetch(apiUrl, { cache: 'no-store' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const state = await res.json();
    applyBackendState(state);
  } catch (_err) {
    const connLabel = document.getElementById('connectionLabel');
    if (connLabel) connLabel.textContent = 'Offline';
  } finally {
    isFetchingState = false;
  }
}

async function resetLiveReadings() {
  if (farmerMenu) farmerMenu.classList.remove('show');
  try {
    await fetch('/api/reset-readings', { method: 'POST' });
    activeAlertFlags.clear();
    await fetchBackendState();
    showPondNotification('Live Data Cleared', 'Waiting for fresh ESP32 readings.', 'info');
  } catch (_e) {}
}

document.getElementById('resetReadingsMenuBtn')?.addEventListener('click', resetLiveReadings);

// ================= SETTINGS & ALERTS INTERACTIONS =================
document.getElementById('ackAllAlertsBtn').addEventListener('click', () => {
  if (latestAlertKey) {
    localStorage.setItem(STORAGE_KEYS.ackAlertKey, latestAlertKey);
  }
  const badgeEl = document.querySelector('.alert-badge-count');
  if (badgeEl) badgeEl.style.display = 'none';
});

function applySensorConnectionUI(data) {
  const modeEl = document.getElementById('cfgSensorMode');
  const portEl = document.getElementById('cfgComPort');
  const portGroup = document.getElementById('cfgComPortGroup');
  const hintEl = document.getElementById('sensorConnStatusHint');
  if (!data) return;

  const mode = data.mode === 'wired' ? 'wired' : 'wireless';
  if (modeEl) modeEl.value = mode;
  if (portEl && data.port) portEl.value = data.port;
  if (portGroup) portGroup.style.display = mode === 'wired' ? '' : 'none';

  if (hintEl) {
    if (mode === 'wired') {
      if (data.running) {
        hintEl.innerHTML = `<strong>Wired Active:</strong> Serial bridge running on <code>${escapeHtml(data.port || 'COM7')}</code> (PID ${data.pid}).`;
      } else if (data.last_error) {
        hintEl.innerHTML = `<span class="text-danger"><strong>Wired Error (${escapeHtml(data.port || 'COM7')}):</strong> ${escapeHtml(data.last_error)}</span>`;
      } else {
        hintEl.innerHTML = `<strong>Wired Selected:</strong> Will start USB serial bridge on <code>${escapeHtml(data.port || 'COM7')}</code>.`;
      }
    } else {
      hintEl.innerHTML = `<strong>Wireless (Wi-Fi) Active:</strong> Listening for ESP32 HTTP POSTs at <code>${escapeHtml(data.telemetry_url || '/api/telemetry')}</code>.`;
    }
  }
}

async function loadSensorConnection() {
  try {
    const res = await fetch('/api/sensor-connection', { cache: 'no-store' });
    if (!res.ok) return;
    const data = await res.json();
    applySensorConnectionUI(data);
  } catch (_err) {}
}

async function saveSensorConnection(mode, port) {
  try {
    const res = await fetch('/api/sensor-connection', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode, port })
    });
    const data = await res.json();
    if (res.ok && data.ok) {
      applySensorConnectionUI(data);
      const label = mode === 'wired' ? `Wired (${data.port})` : 'Wireless (Wi-Fi ESP32)';
      showPondNotification('Sensor Connection Updated', `Switched to ${label}.`, 'info');
    } else if (data.error) {
      showPondNotification('Sensor Connection Error', data.error, 'warn');
    }
  } catch (_err) {
    showPondNotification('Sensor Connection Error', 'Could not reach backend.', 'warn');
  }
}

document.getElementById('cfgSensorMode')?.addEventListener('change', () => {
  const mode = document.getElementById('cfgSensorMode')?.value || 'wireless';
  const port = (document.getElementById('cfgComPort')?.value || 'COM7').trim() || 'COM7';
  const portGroup = document.getElementById('cfgComPortGroup');
  if (portGroup) portGroup.style.display = mode === 'wired' ? '' : 'none';
  saveSensorConnection(mode, port);
});

document.getElementById('settingsForm').addEventListener('submit', (e) => {
  e.preventDefault();
  const cfg = getConfig();
  localStorage.setItem(STORAGE_KEYS.doMin, String(cfg.doMin));
  localStorage.setItem(STORAGE_KEYS.tempMax, String(cfg.tempMax));
  localStorage.setItem(STORAGE_KEYS.turbMax, String(cfg.turbMax));
  localStorage.setItem(STORAGE_KEYS.tdsMax, String(cfg.tdsMax));
  localStorage.setItem(STORAGE_KEYS.apiUrl, cfg.apiUrl);

  const sensorMode = document.getElementById('cfgSensorMode')?.value || 'wireless';
  const comPort = (document.getElementById('cfgComPort')?.value || 'COM7').trim() || 'COM7';
  saveSensorConnection(sensorMode, comPort);

  const chosenVoiceLang = document.getElementById('cfgVoiceLang')?.value || 'en';
  localStorage.setItem(STORAGE_KEYS.voiceLang, chosenVoiceLang);
  const dashVoiceSel = document.getElementById('voiceLangSelect');
  if (dashVoiceSel) dashVoiceSel.value = chosenVoiceLang;
  if (window.R5I18n && typeof window.R5I18n.setGlobalLanguage === 'function') {
    window.R5I18n.setGlobalLanguage(chosenVoiceLang);
  }

  // Sync configured thresholds with backend engine (for physical/UI LEDs) and WhatsApp notifier
  const thresholdPayload = {
    do_min: cfg.doMin,
    temp_max: cfg.tempMax,
    turb_max: cfg.turbMax,
    tds_max: cfg.tdsMax
  };
  fetch('/api/thresholds', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ thresholds: thresholdPayload })
  })
    .then(r => r.json())
    .then(data => {
      if (data && data.ok && data.state) applyBackendState(data.state);
    })
    .catch(() => {});

  fetch('/api/whatsapp/config', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ thresholds: thresholdPayload })
  }).catch(() => {});

  fetch('/api/telegram/config', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ thresholds: thresholdPayload })
  }).catch(() => {});
  // Reset active alert state so newly configured thresholds re-evaluate immediately
  activeAlertFlags.clear();
  updateRuleSubtitles(cfg);

  if (lastBackendState) {
    applyBackendState(lastBackendState);
  } else {
    fetchBackendState();
  }

  const msg = document.getElementById('settingsSavedMsg');
  msg.classList.remove('d-none');
  setTimeout(() => msg.classList.add('d-none'), 2500);
});

// ================= THRESHOLD NOTIFICATIONS & HOME-STYLE AUTOMATIONS =================
const activeAlertFlags = new Set();
let lastManualMotorTs = 0;

function showPondNotification(title, message, level = 'info') {
  const cfg = getConfig();
  if (!cfg.enableNotifs) return;

  const container = document.getElementById('pondToastContainer');
  if (container) {
    const toast = document.createElement('div');
    toast.className = `pond-toast ${level === 'alert' ? 'toast-alert' : level === 'warn' ? 'toast-warn' : ''}`;
    toast.innerHTML = `
      <div>
        <strong>${escapeHtml(title)}</strong>
        <span>${escapeHtml(message)}</span>
      </div>
      <button type="button" class="pond-toast-close" aria-label="Dismiss notification">×</button>
    `;
    const dismissToast = () => {
      if (toast.dataset.closing === '1') return;
      toast.dataset.closing = '1';
      toast.classList.add('toast-leaving');
      setTimeout(() => {
        if (toast.parentNode) toast.remove();
      }, 250);
    };

    toast.querySelector('.pond-toast-close').addEventListener('click', dismissToast);
    container.appendChild(toast);
    while (container.children.length > 3) {
      container.firstElementChild.remove();
    }
    setTimeout(dismissToast, 2200);
  }

  if (typeof Notification !== 'undefined' && Notification.permission === 'granted') {
    try {
      new Notification(title, { body: message });
    } catch (_e) {}
  }
}

const DEVICE_MAP = {
  motor: { switchId: 'autoMotorSwitch', tileId: 'tileAeratorMotor', stateId: 'aeratorMotorState', onLabel: 'RUNNING' },
  fan: { switchId: 'autoFanSwitch', tileId: 'tileCoolingFan', stateId: 'coolingFanState', onLabel: 'ROTATING' },
  pump: { switchId: 'autoPumpSwitch', tileId: 'tileWaterPump', stateId: 'waterPumpState', onLabel: 'PUMPING' },
  feeder: { switchId: 'autoFeederSwitch', tileId: 'tileAutoFeeder', stateId: 'autoFeederState', onLabel: 'DISPENSING' }
};

function setDeviceVisualState(deviceKey, isOn) {
  const d = DEVICE_MAP[deviceKey];
  if (!d) return;
  const sw = document.getElementById(d.switchId);
  const tile = document.getElementById(d.tileId);
  const stateEl = document.getElementById(d.stateId);
  if (sw && sw.checked !== isOn) sw.checked = isOn;
  if (tile) tile.classList.toggle('device-active', isOn);
  if (stateEl) stateEl.textContent = isOn ? d.onLabel : 'OFF';
}

function updateRuleSubtitles(cfg) {
  const rDo = document.getElementById('ruleDoSub');
  const rTemp = document.getElementById('ruleTempSub');
  const rTurb = document.getElementById('ruleTurbSub');
  if (rDo) rDo.textContent = `When Dissolved O₂ < ${cfg.doMin.toFixed(1)} mg/L → Turn Motor ON automatically`;
  if (rTemp) rTemp.textContent = `When Temperature > ${cfg.tempMax.toFixed(1)} °C → Turn Cooling Fan ON automatically`;
  if (rTurb) rTurb.textContent = `When Turbidity > ${cfg.turbMax.toFixed(1)} NTU → Turn Exchange Pump ON automatically`;
}

async function syncBackendAerator(running) {
  try {
    await fetch('/api/manual-controls', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ aerator_running: running })
    });
  } catch (_e) {}
}

function evaluateThresholdsAndAutomations(r, mc, cfg, flags) {
  updateRuleSubtitles(cfg);

  // Sync motor UI with backend unless user just toggled manually
  if (Date.now() - lastManualMotorTs > 3000) {
    setDeviceVisualState('motor', Boolean(mc.aerator_running));
  }

  // 1. Threshold notifications
  const checks = [
    {
      id: 'do_low',
      active: flags.lowDo,
      title: 'Threshold Reached: Low Dissolved O₂',
      msg: `Dissolved O₂ dropped to ${r.do_mg_l.toFixed(1)} mg/L (limit < ${cfg.doMin.toFixed(1)} mg/L).`,
      level: 'alert'
    },
    {
      id: 'temp_high',
      active: flags.overTemp,
      title: 'Threshold Reached: High Water Temp',
      msg: `Temperature reached ${r.temp_c.toFixed(1)} °C (limit > ${cfg.tempMax.toFixed(1)} °C).`,
      level: 'warn'
    },
    {
      id: 'turb_high',
      active: flags.overTurb,
      title: 'Threshold Reached: High Turbidity',
      msg: `Turbidity reached ${r.turbidity_ntu.toFixed(1)} NTU (limit > ${cfg.turbMax.toFixed(1)} NTU).`,
      level: 'warn'
    },
    {
      id: 'tds_high',
      active: flags.overTds,
      title: 'Threshold Reached: High Salinity / TDS',
      msg: `Salinity reached ${r.tds_ppt.toFixed(1)} ppt (limit > ${cfg.tdsMax.toFixed(1)} ppt).`,
      level: 'warn'
    }
  ];

  checks.forEach(c => {
    if (c.active) {
      if (!activeAlertFlags.has(c.id)) {
        activeAlertFlags.add(c.id);
        showPondNotification(c.title, c.msg, c.level);
      }
    } else {
      activeAlertFlags.delete(c.id);
    }
  });

  // 2. Auto-Start Aerator Motor when DO is low
  if (cfg.ruleDoMotor && flags.lowDo) {
    const sw = document.getElementById('autoMotorSwitch');
    if ((sw && !sw.checked) || !mc.aerator_running) {
      lastManualMotorTs = Date.now();
      setDeviceVisualState('motor', true);
      syncBackendAerator(true);
      showPondNotification(
        'Automation: Aerator Motor Started',
        `DO fell to ${r.do_mg_l.toFixed(1)} mg/L (< ${cfg.doMin.toFixed(1)} mg/L). Motor turned ON automatically.`,
        'info'
      );
    }
  }

  // 3. Auto-Start Cooling Fan when Temperature is high
  if (cfg.ruleTempFan && flags.overTemp) {
    const fanSw = document.getElementById('autoFanSwitch');
    if (fanSw && !fanSw.checked) {
      setDeviceVisualState('fan', true);
      showPondNotification(
        'Automation: Cooling Fan Started',
        `Water temperature hit ${r.temp_c.toFixed(1)} °C (> ${cfg.tempMax.toFixed(1)} °C). Fan rotating.`,
        'info'
      );
    }
  }

  // 4. Auto-Start Exchange Pump when Turbidity is high
  if (cfg.ruleTurbPump && flags.overTurb) {
    const pumpSw = document.getElementById('autoPumpSwitch');
    if (pumpSw && !pumpSw.checked) {
      setDeviceVisualState('pump', true);
      showPondNotification(
        'Automation: Exchange Pump Started',
        `Turbidity hit ${r.turbidity_ntu.toFixed(1)} NTU (> ${cfg.turbMax.toFixed(1)} NTU). Pump activated.`,
        'info'
      );
    }
  }
}

function bindAutomationControls() {
  Object.entries(DEVICE_MAP).forEach(([key, d]) => {
    const sw = document.getElementById(d.switchId);
    if (!sw) return;
    setDeviceVisualState(key, sw.checked);
    sw.addEventListener('change', () => {
      setDeviceVisualState(key, sw.checked);
      if (key === 'motor') {
        lastManualMotorTs = Date.now();
        syncBackendAerator(sw.checked);
      }
      const label = sw.closest('.auto-device-tile')?.querySelector('strong')?.textContent || key;
      showPondNotification(
        `${label} ${sw.checked ? 'Turned ON' : 'Turned OFF'}`,
        sw.checked ? `${label} is now ${d.onLabel.toLowerCase()}.` : `${label} stopped.`,
        'info'
      );
    });
  });

  [
    ['cfgEnableNotifs', STORAGE_KEYS.enableNotifs],
    ['ruleAutoDoMotor', STORAGE_KEYS.ruleDoMotor],
    ['ruleAutoTempFan', STORAGE_KEYS.ruleTempFan],
    ['ruleAutoTurbPump', STORAGE_KEYS.ruleTurbPump]
  ].forEach(([elId, storeKey]) => {
    const el = document.getElementById(elId);
    if (!el) return;
    el.addEventListener('change', () => {
      localStorage.setItem(storeKey, String(el.checked));
      if (lastBackendState) applyBackendState(lastBackendState);
    });
  });

  ['cfgDoMin', 'cfgTempMax', 'cfgTurbMax', 'cfgTdsMax'].forEach(id => {
    document.getElementById(id)?.addEventListener('input', () => {
      updateRuleSubtitles(getConfig());
    });
  });

  const testBtn = document.getElementById('testThresholdAlertBtn');
  if (testBtn) {
    testBtn.addEventListener('click', () => {
      const cfg = getConfig();
      showPondNotification(
        'Threshold Alert Preview',
        `Alerts active for DO < ${cfg.doMin} mg/L, Temp > ${cfg.tempMax} °C, Turbidity > ${cfg.turbMax} NTU.`,
        'warn'
      );
    });
  }

  const desktopBtn = document.getElementById('enableBrowserNotifBtn');
  if (desktopBtn) {
    desktopBtn.addEventListener('click', async () => {
      if (typeof Notification === 'undefined') {
        showPondNotification('Desktop Notifications', 'Browser notifications are not supported here.', 'warn');
        return;
      }
      const perm = await Notification.requestPermission();
      desktopBtn.textContent = perm === 'granted' ? 'Desktop Notify ✓' : 'Desktop Notify';
      showPondNotification(
        'Desktop Notifications',
        perm === 'granted' ? 'Browser notifications enabled.' : `Permission status: ${perm}`,
        'info'
      );
    });
  }

  updateRuleSubtitles(getConfig());
}

bindAutomationControls();

document.getElementById('exportCsvBtn').addEventListener('click', () => {
  if (lastExportRows.length === 0) {
    showPondNotification('No Live Data Yet', 'Connect the ESP32 (Wired COM7 or Wi-Fi) first.', 'warn');
    return;
  }
  const csv = ['Parameter,Value,Unit,OptimalRange,Status', ...lastExportRows].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'pondproof_live_snapshot.csv';
  a.click();
  URL.revokeObjectURL(url);
});

// ================= AI RECOMMENDATIONS INTERACTIONS =================
function filterAdvisories(category, btnEl) {
  document.querySelectorAll('#view-recommendations .tab-btn').forEach(btn => btn.classList.remove('active'));
  if (btnEl) btnEl.classList.add('active');

  document.querySelectorAll('#view-recommendations .rec-card').forEach(card => {
    const cats = card.getAttribute('data-category') || '';
    if (category === 'all' || cats.includes(category)) {
      card.style.display = 'flex';
    } else {
      card.style.display = 'none';
    }
  });
}

function triggerAction(btn, confirmedLabel) {
  btn.textContent = '✓ ' + confirmedLabel;
  btn.style.background = '#15803d';
  btn.style.color = '#ffffff';
  btn.disabled = true;
  const card = btn.closest('.rec-card');
  if (card) {
    const cats = card.getAttribute('data-category') || '';
    if (!cats.includes('history')) card.setAttribute('data-category', `${cats} history`.trim());
  }
}

function dismissCard(btn) {
  const card = btn.closest('.rec-card');
  if (card) {
    card.dataset.dismissed = '1';
    card.style.opacity = '0.45';
    btn.textContent = 'Dismissed';
    btn.disabled = true;
    const cats = card.getAttribute('data-category') || '';
    if (!cats.includes('history')) card.setAttribute('data-category', `${cats} history`.trim());
    if (lastBackendState) applyBackendState(lastBackendState);
  }
}

function applyAllRecommended() {
  document.querySelectorAll('#view-recommendations .rec-high-priority .btn-primary-teal').forEach(btn => {
    if (!btn.disabled) {
      const card = btn.closest('.rec-card');
      const label = card?.id === 'recCardAeration' ? 'Scheduled 04:00 AM Aeration' : 'Applied ✓';
      triggerAction(btn, label);
    }
  });
  fetch('/api/manual-controls', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ aerator_running: true })
  }).then(() => fetchBackendState()).catch(() => {});
}

async function refreshInsights(btn) {
  const original = btn.textContent;
  btn.disabled = true;
  btn.textContent = '✨ Pond Doctor Analyzing...';
  try {
    const res = await fetch('/api/recommendations/enhance', { method: 'POST' });
    const data = await res.json();
    if (res.ok && data.ok) {
      if (data.state) applyBackendState(data.state);
      showPondNotification(
        'Pond Doctor Confirms',
        'Clinical pond guidance updated for your active species and readings.',
        'info'
      );
    } else {
      await fetchBackendState();
      showPondNotification('AI Baseline Active', data.error || 'Using calibrated ML baseline advice.', 'warn');
    }
  } catch (_e) {
    await fetchBackendState();
  } finally {
    btn.disabled = false;
    btn.textContent = original;
  }
}

window.filterAdvisories = filterAdvisories;
window.triggerAction = triggerAction;
window.dismissCard = dismissCard;
window.applyAllRecommended = applyAllRecommended;
window.refreshInsights = refreshInsights;
window.resetLiveReadings = resetLiveReadings;
window.shareWhatsappReport = shareWhatsappReport;
window.switchView = switchView;

// ================= WHATSAPP ALERTS SETTINGS (CALLMEBOT 24/7 + META CLOUD) =================
function toggleWhatsappProviderFields(provider) {
  const isCmb = provider === 'callmebot';
  const cmbGroup = document.getElementById('cfgWaCallMeBotGroup');
  const metaGroup = document.getElementById('cfgWaMetaGroup');
  if (cmbGroup) cmbGroup.classList.toggle('d-none', !isCmb);
  if (metaGroup) metaGroup.classList.toggle('d-none', isCmb);
}

document.getElementById('cfgWaProvider')?.addEventListener('change', (e) => {
  toggleWhatsappProviderFields(e.target.value);
});

async function loadWhatsappConfig() {
  try {
    const res = await fetch('/api/whatsapp/config', { cache: 'no-store' });
    if (!res.ok) return;
    const data = await res.json();
    const cfg = data.config;
    if (!cfg) return;
    const en = document.getElementById('cfgWaEnabled');
    const prov = document.getElementById('cfgWaProvider');
    const phId = document.getElementById('cfgWaPhoneId');
    const to = document.getElementById('cfgWaTo');
    const cool = document.getElementById('cfgWaCooldown');
    const mode = document.getElementById('cfgWaMode');
    const tok = document.getElementById('cfgWaToken');
    const cmbTok = document.getElementById('cfgWaCallMeBotKey');
    const stat = document.getElementById('waDeliveryStatus');
    const activeProv = cfg.provider || 'meta';
    if (en) en.checked = Boolean(cfg.enabled);
    if (prov) prov.value = activeProv;
    toggleWhatsappProviderFields(activeProv);
    if (phId) phId.value = cfg.phone_number_id || '';
    if (to) to.value = cfg.recipient_phone || '';
    if (cool) cool.value = String(cfg.cooldown_sec || 60);
    if (mode) mode.value = cfg.message_mode || 'text';
    if (tok && cfg.has_token) tok.placeholder = `Saved (${cfg.access_token_masked}) — leave blank to keep`;
    if (cmbTok && cfg.has_callmebot_key) cmbTok.placeholder = `Saved (${cfg.callmebot_apikey_masked}) — leave blank to keep`;
    if (stat && cfg.last_delivery) {
      const ld = cfg.last_delivery;
      const ready = activeProv === 'callmebot' ? cfg.has_callmebot_key : cfg.has_token;
      if (ld.status === 'sent') stat.textContent = `✓ Last sent (${ld.message_id || 'OK'})`;
      else if (ld.status === 'error') stat.textContent = `✗ ${ld.error}`;
      else if (cfg.enabled && ready) stat.textContent = 'Ready — Auto-alerts armed';
    }
  } catch (_e) {}
}

function readWhatsappFormPayload() {
  const cfg = getConfig();
  const payload = {
    enabled: Boolean(document.getElementById('cfgWaEnabled')?.checked),
    provider: document.getElementById('cfgWaProvider')?.value || 'meta',
    phone_number_id: (document.getElementById('cfgWaPhoneId')?.value || '').trim(),
    recipient_phone: (document.getElementById('cfgWaTo')?.value || '').trim(),
    cooldown_sec: Number(document.getElementById('cfgWaCooldown')?.value || 60),
    message_mode: document.getElementById('cfgWaMode')?.value || 'text',
    thresholds: {
      do_min: cfg.doMin,
      temp_max: cfg.tempMax,
      turb_max: cfg.turbMax,
      tds_max: cfg.tdsMax
    }
  };
  const rawTok = (document.getElementById('cfgWaToken')?.value || '').trim();
  if (rawTok) payload.access_token = rawTok;
  const rawCmb = (document.getElementById('cfgWaCallMeBotKey')?.value || '').trim();
  if (rawCmb) payload.callmebot_apikey = rawCmb;
  return payload;
}

document.getElementById('whatsappForm')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const stat = document.getElementById('waDeliveryStatus');
  try {
    const res = await fetch('/api/whatsapp/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(readWhatsappFormPayload())
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || 'Failed to save');
    const tokInput = document.getElementById('cfgWaToken');
    const cmbInput = document.getElementById('cfgWaCallMeBotKey');
    if (tokInput) tokInput.value = '';
    if (cmbInput) cmbInput.value = '';
    await loadWhatsappConfig();
    if (stat) stat.textContent = '✓ WhatsApp configuration saved!';
    const provLabel = data.config?.provider === 'callmebot' ? 'CallMeBot Free 24/7' : 'Official Meta Cloud API';
    showPondNotification('WhatsApp Config Saved', `${provLabel} settings updated.`, 'info');
  } catch (err) {
    if (stat) stat.textContent = `✗ ${err.message}`;
    showPondNotification('WhatsApp Save Error', err.message, 'alert');
  }
});

document.getElementById('testWaBtn')?.addEventListener('click', async () => {
  const stat = document.getElementById('waDeliveryStatus');
  const prov = document.getElementById('cfgWaProvider')?.value || 'meta';
  if (stat) stat.textContent = prov === 'callmebot' ? 'Sending via CallMeBot...' : 'Sending via Meta Cloud API...';
  try {
    const res = await fetch('/api/whatsapp/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(readWhatsappFormPayload())
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      if (stat) stat.textContent = `✗ ${data.error || 'Send failed'}`;
      showPondNotification('WhatsApp Test Failed', data.error || 'Check WhatsApp API settings', 'alert');
      return;
    }
    if (stat) stat.textContent = `✓ Sent! (${data.message_id || 'OK'})`;
    showPondNotification('WhatsApp Test Sent', 'Check your WhatsApp for the PONDPROOF AI alert!', 'info');
  } catch (err) {
    if (stat) stat.textContent = `✗ ${err.message}`;
    showPondNotification('WhatsApp Test Error', err.message, 'alert');
  }
});

function shareWhatsappReport() {
  const latest = lastBackendState?.latest;
  let text = 'PONDPROOF AI — Waiting for live sensor readings.';
  if (latest && latest.has_live_data && latest.readings) {
    const r = latest.readings;
    const an = latest.analysis || {};
    const sugs = (an.suggestions || []).slice(0, 2).map(s => `- ${s}`).join('\n');
    text = `*PONDPROOF AI Report*\nCondition: ${an.pond_title} (${an.risk_level})\nDO: ${r.do_mg_l} mg/L | Temp: ${r.temp_c} C | pH: ${r.ph} | TDS: ${r.tds_ppt} ppt | Turb: ${r.turbidity_ntu} NTU\n${sugs}`;
  }
  window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank', 'noopener');
}

// ================= AQUATIC CREATURE & GEMINI API CALIBRATION =================
function applySpeciesConfigUI(cfg, syncThresholds = false) {
  if (!cfg) return;
  const sel = document.getElementById('cfgSpeciesId');
  const customGroup = document.getElementById('cfgCustomSpeciesGroup');
  const customInput = document.getElementById('cfgCustomSpecies');
  const keyInput = document.getElementById('cfgGeminiApiKey');
  const modelSel = document.getElementById('cfgGeminiModel');
  const srcLabel = document.getElementById('speciesCalibSourceLabel');
  const summaryEl = document.getElementById('speciesCalibSummary');
  const promptEl = document.getElementById('speciesCalibPromptInfo');

  const isCustom = String(cfg.species_id || '').startsWith('custom_');
  if (sel) {
    sel.value = isCustom ? 'custom' : (cfg.species_id || 'shrimp');
  }
  if (customGroup) customGroup.classList.toggle('d-none', !isCustom);
  if (customInput && isCustom) customInput.value = cfg.custom_species || cfg.species_name || '';
  if (modelSel && cfg.gemini_model) {
    const hasOpt = Array.from(modelSel.options).some(o => o.value === cfg.gemini_model);
    modelSel.value = hasOpt ? cfg.gemini_model : 'gemini-3.5-flash-lite';
  }
  if (keyInput && cfg.has_api_key) {
    keyInput.placeholder = `Saved (${cfg.gemini_api_key_masked}) — leave blank to keep`;
  }

  const sr = cfg.safe_ranges || {};
  const doR = sr.do_mg_l || [5, 9.5];
  const tR = sr.temp_c || [25, 32];
  const phR = sr.ph || [7.4, 8.6];
  const tdsR = sr.tds_ppt || [10, 28];
  const turbR = sr.turbidity_ntu || [15, 70];

  if (srcLabel) {
    if (cfg.calibration_source === 'gemini_api') {
      srcLabel.textContent = `Calibration: Pond Doctor Confirmed (${cfg.species_name})`;
      srcLabel.className = 'text-success';
    } else if (cfg.calibration_source === 'builtin_fallback') {
      srcLabel.textContent = `Calibration: Built-in Fallback (${cfg.species_name})`;
      srcLabel.className = 'text-warning-emphasis';
    } else {
      srcLabel.textContent = `Calibration: Built-in Profile (${cfg.species_name})`;
      srcLabel.className = 'text-dark';
    }
  }
  if (summaryEl) {
    const note = cfg.advisory_notes ? ` — ${cfg.advisory_notes}` : '';
    summaryEl.textContent = `DO ${doR[0]}–${doR[1]} mg/L • Temp ${tR[0]}–${tR[1]} °C • pH ${phR[0]}–${phR[1]} • TDS ${tdsR[0]}–${tdsR[1]} ppt • Turb ${turbR[0]}–${turbR[1]} NTU${note}`;
  }
  if (promptEl) {
    promptEl.textContent = cfg.calibration_error && cfg.calibration_source !== 'gemini_api'
      ? cfg.calibration_error
      : (cfg.last_prompt_summary || '');
  }

  if (syncThresholds && cfg.recommended_thresholds) {
    const rt = cfg.recommended_thresholds;
    const doMinEl = document.getElementById('cfgDoMin');
    const tempMaxEl = document.getElementById('cfgTempMax');
    const turbMaxEl = document.getElementById('cfgTurbMax');
    const tdsMaxEl = document.getElementById('cfgTdsMax');
    const phRangeEl = document.getElementById('cfgPhRange');

    if (doMinEl && rt.do_min !== undefined) {
      doMinEl.value = String(rt.do_min);
      localStorage.setItem(STORAGE_KEYS.doMin, String(rt.do_min));
    }
    if (tempMaxEl && rt.temp_max !== undefined) {
      tempMaxEl.value = String(rt.temp_max);
      localStorage.setItem(STORAGE_KEYS.tempMax, String(rt.temp_max));
    }
    if (turbMaxEl && rt.turb_max !== undefined) {
      turbMaxEl.value = String(rt.turb_max);
      localStorage.setItem(STORAGE_KEYS.turbMax, String(rt.turb_max));
    }
    if (tdsMaxEl && rt.tds_max !== undefined) {
      tdsMaxEl.value = String(rt.tds_max);
      localStorage.setItem(STORAGE_KEYS.tdsMax, String(rt.tds_max));
    }
    if (phRangeEl) phRangeEl.value = `${phR[0]} – ${phR[1]}`;

    activeAlertFlags.clear();
    updateRuleSubtitles(getConfig());
  }
  syncSpeciesProfileLabels(cfg, lastBackendState?.channel_meta);
}

async function loadSpeciesConfig() {
  try {
    const res = await fetch('/api/species/config', { cache: 'no-store' });
    if (!res.ok) return;
    const data = await res.json();
    if (data.config) {
      const hasLocalCustom = localStorage.getItem(STORAGE_KEYS.doMin) !== null;
      applySpeciesConfigUI(data.config, !hasLocalCustom);
    }
  } catch (_e) {}
}

async function runSpeciesCalibration() {
  const speciesId = document.getElementById('cfgSpeciesId')?.value || 'shrimp';
  const customSpecies = (document.getElementById('cfgCustomSpecies')?.value || '').trim();
  const geminiKey = (document.getElementById('cfgGeminiApiKey')?.value || '').trim();
  const geminiModel = document.getElementById('cfgGeminiModel')?.value || 'gemini-3.5-flash-lite';
  const btn = document.getElementById('calibrateSpeciesBtn');
  const srcLabel = document.getElementById('speciesCalibSourceLabel');

  if (speciesId === 'custom' && !customSpecies) {
    showPondNotification('Creature Name Needed', 'Enter a custom aquatic creature name before calibrating.', 'warn');
    document.getElementById('cfgCustomSpecies')?.focus();
    return;
  }

  if (btn) {
    btn.disabled = true;
    btn.textContent = 'Calibrating...';
  }
  if (srcLabel) srcLabel.textContent = 'Pond Doctor is calibrating species thresholds...';

  try {
    const payload = {
      species_id: speciesId,
      custom_species: customSpecies,
      gemini_model: geminiModel,
      use_gemini: true
    };
    if (geminiKey) payload.gemini_api_key = geminiKey;

    const res = await fetch('/api/species/calibrate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || 'Calibration failed');

    const keyInput = document.getElementById('cfgGeminiApiKey');
    if (keyInput && geminiKey) keyInput.value = '';

    applySpeciesConfigUI(data.config, true);
    if (data.state) applyBackendState(data.state);

    const via = data.config.calibration_source === 'gemini_api' ? 'Pond Doctor confirmed' : 'using built-in baseline';
    showPondNotification(
      'Species Calibrated',
      `All thresholds & ML mapping calibrated for ${data.config.species_name} (${via}).`,
      'info'
    );
  } catch (err) {
    showPondNotification('Calibration Error', err.message, 'alert');
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = 'Calibrate with Pond Doctor AI';
    }
  }
}

document.getElementById('cfgSpeciesId')?.addEventListener('change', () => {
  const val = document.getElementById('cfgSpeciesId')?.value || 'shrimp';
  const customGroup = document.getElementById('cfgCustomSpeciesGroup');
  if (customGroup) customGroup.classList.toggle('d-none', val !== 'custom');
  if (val === 'custom') {
    document.getElementById('cfgCustomSpecies')?.focus();
  } else {
    runSpeciesCalibration();
  }
});

document.getElementById('speciesCalibrationForm')?.addEventListener('submit', (e) => {
  e.preventDefault();
  runSpeciesCalibration();
});

// ================= TELEGRAM BOT ALERTS (FREE 24/7) =================
async function loadTelegramConfig() {
  try {
    const res = await fetch('/api/telegram/config', { cache: 'no-store' });
    if (!res.ok) return;
    const data = await res.json();
    const cfg = data.config;
    if (!cfg) return;
    const en = document.getElementById('cfgTgEnabled');
    const tok = document.getElementById('cfgTgBotToken');
    const chat = document.getElementById('cfgTgChatId');
    const cool = document.getElementById('cfgTgCooldown');
    const stat = document.getElementById('tgDeliveryStatus');
    if (en) en.checked = Boolean(cfg.enabled);
    if (chat) chat.value = cfg.chat_id || '';
    if (cool) cool.value = String(cfg.cooldown_sec || 60);
    if (tok && cfg.has_token) tok.placeholder = `Saved (${cfg.bot_token_masked}) — leave blank to keep`;
    if (stat && cfg.last_delivery) {
      const ld = cfg.last_delivery;
      if (ld.status === 'sent') stat.textContent = `✓ Last sent (#${ld.message_id || 'OK'})`;
      else if (ld.status === 'error') stat.textContent = `✗ ${ld.error}`;
      else if (cfg.enabled && cfg.has_token && cfg.chat_id) stat.textContent = 'Ready — 24/7 alerts armed';
    }
  } catch (_e) {}
}

function readTelegramFormPayload() {
  const cfg = getConfig();
  const payload = {
    enabled: Boolean(document.getElementById('cfgTgEnabled')?.checked),
    chat_id: (document.getElementById('cfgTgChatId')?.value || '').trim(),
    cooldown_sec: Number(document.getElementById('cfgTgCooldown')?.value || 60),
    thresholds: {
      do_min: cfg.doMin,
      temp_max: cfg.tempMax,
      turb_max: cfg.turbMax,
      tds_max: cfg.tdsMax
    }
  };
  const rawTok = (document.getElementById('cfgTgBotToken')?.value || '').trim();
  if (rawTok) payload.bot_token = rawTok;
  return payload;
}

document.getElementById('detectTgChatBtn')?.addEventListener('click', async () => {
  const stat = document.getElementById('tgDeliveryStatus');
  const rawTok = (document.getElementById('cfgTgBotToken')?.value || '').trim();
  if (stat) stat.textContent = 'Checking Telegram updates...';
  try {
    const res = await fetch('/api/telegram/detect-chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(rawTok ? { bot_token: rawTok } : {})
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      if (stat) stat.textContent = `✗ ${data.error || 'Could not detect Chat ID'}`;
      showPondNotification('Telegram Chat Detect', data.error || 'Send a message to your bot first.', 'warn');
      return;
    }
    const chatEl = document.getElementById('cfgTgChatId');
    if (chatEl) chatEl.value = data.chat_id;
    const tokEl = document.getElementById('cfgTgBotToken');
    if (tokEl && rawTok) tokEl.value = '';
    await loadTelegramConfig();
    if (stat) stat.textContent = `✓ Detected Chat ID: ${data.chat_id}${data.label ? ` (${data.label})` : ''}`;
    showPondNotification('Telegram Chat Detected', `Found Chat ID ${data.chat_id}`, 'info');
  } catch (err) {
    if (stat) stat.textContent = `✗ ${err.message}`;
  }
});

document.getElementById('telegramForm')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const stat = document.getElementById('tgDeliveryStatus');
  try {
    const res = await fetch('/api/telegram/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(readTelegramFormPayload())
    });
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || 'Failed to save');
    const tokEl = document.getElementById('cfgTgBotToken');
    if (tokEl) tokEl.value = '';
    await loadTelegramConfig();
    if (stat) stat.textContent = '✓ Telegram configuration saved!';
    showPondNotification('Telegram Config Saved', 'Free 24/7 Telegram pond alerts updated.', 'info');
  } catch (err) {
    if (stat) stat.textContent = `✗ ${err.message}`;
    showPondNotification('Telegram Save Error', err.message, 'alert');
  }
});

document.getElementById('testTgBtn')?.addEventListener('click', async () => {
  const stat = document.getElementById('tgDeliveryStatus');
  if (stat) stat.textContent = 'Sending via Telegram Bot API...';
  try {
    const res = await fetch('/api/telegram/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(readTelegramFormPayload())
    });
    const data = await res.json();
    if (!res.ok || !data.ok) {
      if (stat) stat.textContent = `✗ ${data.error || 'Send failed'}`;
      showPondNotification('Telegram Test Failed', data.error || 'Check Bot Token & Chat ID', 'alert');
      return;
    }
    if (stat) stat.textContent = `✓ Sent! (#${data.message_id || 'OK'})`;
    showPondNotification('Telegram Test Sent', 'Check your Telegram for the PONDPROOF AI alert!', 'info');
  } catch (err) {
    if (stat) stat.textContent = `✗ ${err.message}`;
    showPondNotification('Telegram Test Error', err.message, 'alert');
  }
});

loadSpeciesConfig();
loadWhatsappConfig();
loadTelegramConfig();
loadSensorConnection();

// Initial load & fast 200ms live polling
fetchBackendState();
setInterval(fetchBackendState, 200);


// ================= FRONTIER FEATURES UI CONTROLLERS =================

// 1. Self-Healing Virtual Soft-Sensing UI
function renderSoftSensingUI(softSensing, meta) {
  const badgeMap = {
    temp_c: { badge: 'softBadgeTemp', val: 'valTemp', dec: 1 },
    ph: { badge: 'softBadgePh', val: 'valPh', dec: 2 },
    tds_ppt: { badge: 'softBadgeTds', val: 'valTds', dec: 1 },
    turbidity_ntu: { badge: 'softBadgeTurb', val: 'valTurb', dec: 1 },
    do_mg_l: { badge: 'softBadgeDo', val: 'valDo', dec: 1 }
  };
  const active = Boolean(softSensing && softSensing.active);
  const estimates = (softSensing && softSensing.estimates) || {};

  Object.entries(badgeMap).forEach(([ch, ids]) => {
    const bEl = document.getElementById(ids.badge);
    if (!bEl) return;
    const est = estimates[ch];
    if (active && est) {
      bEl.classList.remove('d-none');
      bEl.title = `Virtual Soft-Sensed: ${est.value} (90% CI: ${est.ci_low}–${est.ci_high}, Conf ${est.confidence_pct}%)`;
      const vEl = document.getElementById(ids.val);
      if (vEl) {
        vEl.textContent = `≈${Number(est.value).toFixed(ids.dec)}`;
      }
    } else {
      bEl.classList.add('d-none');
    }
  });

  const box = document.getElementById('softSensingStatusBox');
  const txt = document.getElementById('softSensingPanelText');
  if (box && txt) {
    box.classList.toggle('soft-active', active);
    txt.textContent = active
      ? (softSensing.summary || 'Virtual Soft-Sensor reconstructing faulty channel(s).')
      : 'Standing by — all active physical probes trusted.';
  }
}

// 2. Causal Counterfactual Digital Twin
let digitalTwinChart = null;
let lastOptimalTwinInputs = null;
let twinDebounceTimer = null;

function readTwinSliderInputs() {
  const extraAer = Number(document.getElementById('twinExtraAerators')?.value ?? 1);
  const feedRed = Number(document.getElementById('twinFeedReduction')?.value ?? 25);
  const waterExch = Number(document.getElementById('twinWaterExchange')?.value ?? 10);
  const tempShift = Number(document.getElementById('twinTempShift')?.value ?? 0);

  const aerLbl = document.getElementById('twinAerVal');
  const feedLbl = document.getElementById('twinFeedVal');
  const exchLbl = document.getElementById('twinExchVal');
  const tempLbl = document.getElementById('twinTempVal');
  if (aerLbl) aerLbl.textContent = String(extraAer);
  if (feedLbl) feedLbl.textContent = `${feedRed}%`;
  if (exchLbl) exchLbl.textContent = `${waterExch}%`;
  if (tempLbl) tempLbl.textContent = `${tempShift.toFixed(1)} °C`;

  return {
    extra_aerators: extraAer,
    feed_reduction_pct: feedRed,
    water_exchange_pct: waterExch,
    temp_shift_c: tempShift
  };
}

async function runDigitalTwinSimulation() {
  const canvas = document.getElementById('digitalTwinChart');
  if (!canvas) return;
  const payload = readTwinSliderInputs();
  try {
    const res = await fetch('/api/digital-twin/simulate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok || !data.ok) return;

    const sum = data.summary || {};
    const opt = data.counterfactuals?.optimal_power_saving || {};
    const doNothing = data.counterfactuals?.do_nothing || {};
    lastOptimalTwinInputs = opt.inputs || null;

    const elProj = document.getElementById('twinProjDo');
    const elOpt = document.getElementById('twinOptDo');
    const elKwh = document.getElementById('twinKwhSaved');
    const elInr = document.getElementById('twinInrSaved');
    const elTxt = document.getElementById('twinOptSummaryText');

    if (elProj) elProj.textContent = `${sum.projected_6h_do_mg_l} mg/L`;
    if (elOpt) elOpt.textContent = `${opt.projected_6h_do_mg_l ?? '--'} mg/L`;
    if (elKwh) elKwh.textContent = `${sum.optimal_energy_kwh_saved ?? 0} kWh`;
    if (elInr) elInr.textContent = `₹${sum.optimal_inr_saved ?? 0}`;
    if (elTxt) elTxt.textContent = sum.optimal_plan_summary || data.badge;

    const labels = (data.trajectory || []).map(p => `+${p.hour}h`);
    const baseSeries = (doNothing.trajectory || data.trajectory || []).map(p => p.do_baseline_mg_l);
    const optSeries = (opt.trajectory || []).map(p => p.do_modelled_mg_l);
    const userSeries = (data.trajectory || []).map(p => p.do_modelled_mg_l);

    if (!digitalTwinChart) {
      digitalTwinChart = new Chart(canvas.getContext('2d'), {
        type: 'line',
        data: {
          labels,
          datasets: [
            {
              label: 'Do Nothing',
              data: baseSeries,
              borderColor: '#ef4444',
              borderDash: [5, 5],
              borderWidth: 2,
              tension: 0.35,
              pointRadius: 2
            },
            {
              label: 'Optimal Power-Saving',
              data: optSeries,
              borderColor: '#10b981',
              borderWidth: 2.5,
              tension: 0.35,
              pointRadius: 2.5
            },
            {
              label: 'Your Plan',
              data: userSeries,
              borderColor: '#0284c7',
              borderWidth: 2.5,
              tension: 0.35,
              pointRadius: 3
            }
          ]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: 'bottom', labels: { boxWidth: 12, font: { size: 11 } } }
          },
          scales: {
            y: {
              title: { display: true, text: 'DO (mg/L)', font: { size: 11 } },
              suggestedMin: 1,
              suggestedMax: 10
            }
          }
        }
      });
    } else {
      digitalTwinChart.data.labels = labels;
      digitalTwinChart.data.datasets[0].data = baseSeries;
      digitalTwinChart.data.datasets[1].data = optSeries;
      digitalTwinChart.data.datasets[2].data = userSeries;
      digitalTwinChart.update('none');
    }
  } catch (_err) {}
}

['twinExtraAerators', 'twinFeedReduction', 'twinWaterExchange', 'twinTempShift'].forEach(id => {
  document.getElementById(id)?.addEventListener('input', () => {
    readTwinSliderInputs();
    clearTimeout(twinDebounceTimer);
    twinDebounceTimer = setTimeout(runDigitalTwinSimulation, 140);
  });
});

document.getElementById('applyOptimalTwinBtn')?.addEventListener('click', () => {
  if (!lastOptimalTwinInputs) {
    runDigitalTwinSimulation();
    return;
  }
  const aer = document.getElementById('twinExtraAerators');
  const feed = document.getElementById('twinFeedReduction');
  const exch = document.getElementById('twinWaterExchange');
  if (aer) aer.value = String(lastOptimalTwinInputs.extra_aerators ?? 1);
  if (feed) feed.value = String(lastOptimalTwinInputs.feed_reduction_pct ?? 25);
  if (exch) exch.value = String(lastOptimalTwinInputs.water_exchange_pct ?? 10);
  runDigitalTwinSimulation();
  showPondNotification('Optimal Schedule Applied', 'Counterfactual power-saving schedule loaded in Digital Twin.', 'info');
});

// 3. Bio-Acoustic Edge AI
function renderBioAcousticUI(ac) {
  if (!ac) return;
  const badge = document.getElementById('acousticStatusBadge');
  const title = document.getElementById('acousticResultTitle');
  const sum = document.getElementById('acousticResultSummary');
  if (badge) {
    badge.textContent = ac.status || 'STANDBY';
    badge.className = 'badge rounded-pill ' + (
      ac.status === 'CRITICAL' ? 'bg-danger text-white' :
      ac.status === 'ELEVATED' || ac.status === 'WATCH' ? 'bg-warning text-dark' :
      'bg-success-subtle text-success border border-success-subtle'
    );
  }
  if (title) title.textContent = ac.title || 'Bio-Acoustic Edge AI Ready';
  if (sum) sum.textContent = ac.summary || '';
}

function updateAcousticSliderLabels() {
  const g = document.getElementById('acGaspSlider')?.value ?? 12;
  const c = document.getElementById('acClickSlider')?.value ?? 44;
  const v = document.getElementById('acVibSlider')?.value ?? 1.8;
  const gEl = document.getElementById('acGaspVal');
  const cEl = document.getElementById('acClickVal');
  const vEl = document.getElementById('acVibVal');
  if (gEl) gEl.textContent = String(g);
  if (cEl) cEl.textContent = String(c);
  if (vEl) vEl.textContent = Number(v).toFixed(1);
}

['acGaspSlider', 'acClickSlider', 'acVibSlider'].forEach(id => {
  document.getElementById(id)?.addEventListener('input', updateAcousticSliderLabels);
});

async function submitAcousticPayload(payload) {
  try {
    const res = await fetch('/api/bio-acoustic', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (res.ok && data.ok) {
      renderBioAcousticUI(data.bio_acoustic);
      showPondNotification('Bio-Acoustic Edge AI', data.bio_acoustic.title, data.bio_acoustic.status === 'CRITICAL' ? 'alert' : 'info');
    }
  } catch (_err) {}
}

document.getElementById('runAcousticBtn')?.addEventListener('click', () => {
  submitAcousticPayload({
    source: 'EDGE_PIEZO_SIM',
    surface_gasp_index: Number(document.getElementById('acGaspSlider')?.value ?? 12),
    feed_click_rate_hz: Number(document.getElementById('acClickSlider')?.value ?? 44),
    aerator_vib_rms: Number(document.getElementById('acVibSlider')?.value ?? 1.8)
  });
});

document.getElementById('sampleMicBtn')?.addEventListener('click', async () => {
  const btn = document.getElementById('sampleMicBtn');
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    showPondNotification('Microphone Unavailable', 'Browser microphone API unavailable — using slider telemetry.', 'warn');
    return;
  }
  const orig = btn.textContent;
  btn.disabled = true;
  btn.textContent = 'Listening (2.5s)...';
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    const ctxAudio = new AudioCtx();
    const src = ctxAudio.createMediaStreamSource(stream);
    const analyser = ctxAudio.createAnalyser();
    analyser.fftSize = 512;
    src.connect(analyser);
    const freqBins = new Uint8Array(analyser.frequencyBinCount);

    let lowSum = 0;
    let highSum = 0;
    let samples = 0;
    await new Promise(resolve => {
      const iv = setInterval(() => {
        analyser.getByteFrequencyData(freqBins);
        for (let i = 1; i < 18; i++) lowSum += freqBins[i];
        for (let i = 45; i < 140; i++) highSum += freqBins[i];
        samples++;
      }, 120);
      setTimeout(() => {
        clearInterval(iv);
        resolve();
      }, 2400);
    });

    stream.getTracks().forEach(t => t.stop());
    ctxAudio.close();

    const avgLow = samples ? lowSum / (samples * 17) : 10;
    const avgHigh = samples ? highSum / (samples * 95) : 15;
    const gaspIdx = Math.min(100, Math.round(avgLow * 0.72));
    const clickHz = Math.min(120, Math.round(15 + avgHigh * 0.65));
    const vibRms = Number((1.2 + (avgLow / 85) * 4.5).toFixed(2));

    const gaspSlider = document.getElementById('acGaspSlider');
    const clickSlider = document.getElementById('acClickSlider');
    const vibSlider = document.getElementById('acVibSlider');
    if (gaspSlider) gaspSlider.value = String(gaspIdx);
    if (clickSlider) clickSlider.value = String(clickHz);
    if (vibSlider) vibSlider.value = String(vibRms);
    updateAcousticSliderLabels();
    await submitAcousticPayload({
      source: 'LIVE_MIC_FFT',
      surface_gasp_index: gaspIdx,
      feed_click_rate_hz: clickHz,
      aerator_vib_rms: vibRms
    });
  } catch (err) {
    showPondNotification('Mic Permission Denied', 'Allow mic access or use acoustic sliders.', 'warn');
  } finally {
    btn.disabled = false;
    btn.textContent = orig;
  }
});

// 4. Pond Doctor (Spatial-Spectral Patch Tokenization)
let lastPondDoctorTs = '';
let lastPondDoctorResult = null;
let pendingPondDoctorImageDataUrl = null;

function syncPondDoctorMetrics(r, an, isHealthy, meta, cfg) {
  const tempLow = meta?.temp_c?.safe?.[0] ?? 25;
  const tempMax = cfg?.tempMax ?? meta?.temp_c?.safe?.[1] ?? 32;
  const phRange = meta?.ph?.safe ?? [7.4, 8.6];
  const turbLow = meta?.turbidity_ntu?.safe?.[0] ?? 15;
  const turbMax = cfg?.turbMax ?? meta?.turbidity_ntu?.safe?.[1] ?? 45;
  const doMin = cfg?.doMin ?? meta?.do_mg_l?.safe?.[0] ?? 5.0;

  const tempVal = Number(r.temp_c);
  const phVal = Number(r.ph);
  const turbVal = Number(r.turbidity_ntu);
  const doVal = Number(r.do_mg_l);

  const setMetric = (valId, statusId, text, ok, warnLabel = 'Alert') => {
    const valEl = document.getElementById(valId);
    const stEl = document.getElementById(statusId);
    if (valEl) valEl.textContent = text;
    if (stEl) {
      stEl.textContent = ok ? 'Normal' : warnLabel;
      stEl.classList.toggle('pd-alert', !ok);
    }
  };

  setMetric('pdMetricTemp', 'pdStatusTemp', `${tempVal.toFixed(1)} °C`, tempVal >= tempLow && tempVal <= tempMax);
  setMetric('pdMetricPh', 'pdStatusPh', phVal.toFixed(2), phVal >= phRange[0] && phVal <= phRange[1]);
  setMetric('pdMetricTurb', 'pdStatusTurb', `${turbVal.toFixed(1)} NTU`, turbVal >= turbLow && turbVal <= turbMax);
  setMetric('pdMetricDo', 'pdStatusDo', `${doVal.toFixed(1)} mg/L`, doVal >= doMin, 'Low DO');

  const pdBanner = document.getElementById('pdHealthBanner');
  const pdIcon = document.getElementById('pdBannerIcon');
  const pdTitle = document.getElementById('pdBannerTitle');
  const pdSub = document.getElementById('pdBannerSub');
  if (pdBanner) {
    pdBanner.classList.toggle('warn-state', !isHealthy);
    if (pdTitle) pdTitle.textContent = isHealthy ? 'Pond Conditions are Healthy' : (an?.pond_title || 'Attention Needed: Water Stress');
    if (pdSub) {
      pdSub.textContent = isHealthy
        ? 'All parameters are within optimal range for visual & water health fusion.'
        : (an?.pond_summary || 'Elevated water stress may accelerate secondary pathogen risk.');
    }
    if (pdIcon) {
      pdIcon.innerHTML = isHealthy
        ? '<i data-lucide="shield-check" style="width:20px;height:20px;"></i>'
        : '<i data-lucide="shield-alert" style="width:20px;height:20px;"></i>';
    }
  }
}

function resetPondDoctorUpload() {
  pendingPondDoctorImageDataUrl = null;
  const input = document.getElementById('pondDoctorFileInput');
  const preview = document.getElementById('docPreview');
  const previewImg = document.getElementById('docPreviewImg');
  const analyzeBtn = document.getElementById('docAnalyzeBtn');
  if (input) input.value = '';
  if (previewImg) previewImg.removeAttribute('src');
  if (preview) preview.classList.add('d-none');
  if (analyzeBtn) analyzeBtn.disabled = true;
}

function stagePondDoctorFile(file) {
  if (!file) return;
  const allowed = ['image/jpeg', 'image/png', 'image/webp'];
  if (file.type && !allowed.includes(file.type)) {
    showPondNotification('Unsupported Image', 'Please choose a JPG, PNG, or WEBP image.', 'alert');
    return;
  }
  if (file.size > 8 * 1024 * 1024) {
    showPondNotification('File Too Large', 'Please choose a fish image smaller than 8 MB.', 'alert');
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    const img = new Image();
    img.onload = () => {
      const maxDim = 768;
      const scale = Math.min(1, maxDim / Math.max(img.width || maxDim, img.height || maxDim));
      const w = Math.max(128, Math.round((img.width || 512) * scale));
      const h = Math.max(128, Math.round((img.height || 512) * scale));
      const canvas = document.createElement('canvas');
      canvas.width = w;
      canvas.height = h;
      canvas.getContext('2d').drawImage(img, 0, 0, w, h);
      pendingPondDoctorImageDataUrl = canvas.toDataURL('image/jpeg', 0.90);
      const preview = document.getElementById('docPreview');
      const previewImg = document.getElementById('docPreviewImg');
      const analyzeBtn = document.getElementById('docAnalyzeBtn');
      if (previewImg) previewImg.src = pendingPondDoctorImageDataUrl;
      if (preview) preview.classList.remove('d-none');
      if (analyzeBtn) analyzeBtn.disabled = false;
      analyzePondDoctorPayload({ image_base64: pendingPondDoctorImageDataUrl });
    };
    img.src = reader.result;
  };
  reader.readAsDataURL(file);
}

function renderPondDoctorResult(res) {
  if (!res) return;
  lastPondDoctorResult = res;
  lastPondDoctorTs = res.timestamp || '';
  const gem = res.gemini_analysis || {};
  const usedGemini = Boolean(gem.used);

  const emptyEl = document.getElementById('docEmptyFish');
  const imgEl = document.getElementById('pondDoctorPreviewImg');
  const grid = document.getElementById('pondDoctorHeatmapGrid');
  const toggleEl = document.getElementById('toggleHeatmapOverlay');

  if (emptyEl) emptyEl.classList.add('d-none');
  if (imgEl && res.thumbnail_data_uri) {
    imgEl.src = res.thumbnail_data_uri;
    imgEl.classList.remove('d-none');
  }

  if (grid && Array.isArray(res.token_heatmap)) {
    grid.classList.remove('d-none');
    if (toggleEl) grid.classList.toggle('hidden-grid', !toggleEl.checked);
    grid.innerHTML = res.token_heatmap
      .map(t => {
        const bg = t.is_background
          ? 'rgba(15, 23, 42, 0.08)'
          : t.is_lesion
            ? `${t.color_hex}77`
            : 'rgba(22, 163, 74, 0.22)';
        const tip = `Token (${t.row},${t.col}): ${t.label} (${t.confidence_pct}%)`;
        return `<div class="doctor-heatmap-cell" style="background:${bg};" title="${escapeHtml(tip)}"></div>`;
      })
      .join('');
  }

  const timeEl = document.getElementById('docAnalysisTime');
  if (timeEl) {
    let timeText = 'Just now';
    if (res.timestamp) {
      const dt = new Date(res.timestamp);
      if (!Number.isNaN(dt.getTime())) {
        timeText = dt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
      }
    }
    const sourceLbl = usedGemini ? 'Pond Doctor Confirmed' : 'Pond Doctor Scan';
    timeEl.textContent = `${sourceLbl} • ${timeText} • ${res.fish_species || 'Stock'}`;
  }

  const fusedRisk = Number(res.fused_risk_score ?? 0);
  const healthScore = Math.max(5, Math.min(100, Math.round(100 - fusedRisk)));
  const severity = res.fused_severity || 'LOW';
  const isCrit = severity === 'CRITICAL' || severity === 'HIGH';
  const isWarn = severity === 'MODERATE';
  const ringColor = isCrit ? '#dc2626' : isWarn ? '#d97706' : '#27ad59';

  const ring = document.getElementById('docScoreRing');
  const scoreVal = document.getElementById('docScoreVal');
  const scoreLabel = document.getElementById('docScoreLabel');
  const scoreDesc = document.getElementById('docScoreDescription');
  const condPill = document.getElementById('docConditionPill');

  if (ring && scoreVal) {
    animatePondDoctorScoreRing(ring, scoreVal, healthScore, ringColor);
  }
  if (scoreLabel) {
    scoreLabel.textContent = isCrit
      ? 'Critical Health Risk'
      : isWarn
        ? 'Moderate Health Watch'
        : 'Good Health Score';
  }
  if (scoreDesc) {
    let desc = res.summary || 'Pond Doctor visual fish diagnosis and water-stress fusion complete.';
    if (!usedGemini && gem.error) {
      desc += ` (${gem.error})`;
    }
    scoreDesc.textContent = desc;
  }
  if (condPill) {
    condPill.className = 'pd-condition' + (isCrit ? ' cond-alert' : isWarn ? ' cond-warn' : '');
    condPill.textContent = `Species: ${res.fish_species || 'Aquaculture Stock'} • Disease: ${res.diagnosis_label || 'Healthy Tissue'} (${severity})`;
  }

  const diseaseImg = document.getElementById('docDiseaseImg');
  const diseaseStatus = document.getElementById('docDiseaseStatus');
  const diseaseText = document.getElementById('docDiseaseText');
  if (diseaseImg && res.thumbnail_data_uri) diseaseImg.src = res.thumbnail_data_uri;
  if (diseaseStatus) {
    diseaseStatus.textContent = `${res.fish_species || 'Stock'} — ${res.diagnosis_label || 'Healthy Tissue'} (${severity})`;
  }
  if (diseaseText) {
    if (usedGemini) {
      const conf = gem.confidence_pct ? `${gem.confidence_pct}% conf • ` : '';
      const obs = gem.observations || gem.reply || res.summary || '';
      diseaseText.textContent = `Pond Doctor says (${conf}Visual ${res.visual_disease_score ?? 0}/100 • Water ${res.water_stress_score ?? 0}/100): ${obs}`;
    } else {
      const affected = res.model_info?.affected_tokens ?? 0;
      const subject = res.model_info?.subject_tokens ?? 64;
      const gridLbl = res.model_info?.grid || '8x8';
      diseaseText.textContent = `${affected}/${subject} ${gridLbl} patch tokens flagged • Visual ${res.visual_disease_score ?? 0}/100 • Water Stress ${res.water_stress_score ?? 0}/100 • Fused Risk ${fusedRisk}/100.`;
    }
  }

  const suggList = document.getElementById('docSuggestionList');
  if (suggList) {
    const links = Array.isArray(res.causal_water_links) && res.causal_water_links.length > 0
      ? res.causal_water_links
      : ['Visual and water-quality signatures are balanced within safe aquaculture limits.'];
    suggList.innerHTML = links
      .map(item => `
        <div class="pd-suggestion">
          <i data-lucide="${isCrit ? 'alert-triangle' : isWarn ? 'alert-circle' : 'check-circle-2'}" style="width:16px;height:16px;flex-shrink:0;color:${ringColor};"></i>
          <span>${escapeHtml(item)}</span>
        </div>`)
      .join('');
  }

  const treatList = document.getElementById('docTreatmentList');
  if (treatList) {
    const trts = Array.isArray(res.treatments) && res.treatments.length > 0
      ? res.treatments
      : ['Continue routine observation and scheduled feeding.'];
    treatList.innerHTML = trts
      .map((step, idx) => `
        <div class="pd-step">
          <span class="pd-step-num">${idx + 1}</span>
          <span>${escapeHtml(step)}</span>
        </div>`)
      .join('');
  }

  if (window.lucide) window.lucide.createIcons();
}

function syncPondDoctorLatest(latestScan) {
  if (!latestScan || latestScan.timestamp === lastPondDoctorTs) return;
  renderPondDoctorResult(latestScan);
}

async function loadPondDoctorHistory() {
  try {
    const res = await fetch('/api/pond-doctor/history', { cache: 'no-store' });
    if (!res.ok) return;
    const data = await res.json();
    if (data.latest) renderPondDoctorResult(data.latest);
  } catch (_err) {}
}

let pdScanTimers = [];
let pdScoreAnimRaf = 0;

function animatePondDoctorScoreRing(ring, scoreVal, targetPct, ringColor) {
  if (pdScoreAnimRaf) cancelAnimationFrame(pdScoreAnimRaf);
  const start = performance.now();
  const duration = 560;
  ring.style.setProperty('--ring-color', ringColor);

  const step = (now) => {
    const t = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    const cur = Math.round(targetPct * eased);
    ring.style.setProperty('--score', String(cur));
    ring.style.background = `conic-gradient(${ringColor} ${cur}%, #e7edf0 0)`;
    scoreVal.textContent = `${cur}%`;
    if (t < 1) {
      pdScoreAnimRaf = requestAnimationFrame(step);
    } else {
      pdScoreAnimRaf = 0;
    }
  };
  pdScoreAnimRaf = requestAnimationFrame(step);
}

function startPondDoctorScanShowcase(previewSrc, isPhotoUpload) {
  pdScanTimers.forEach(clearTimeout);
  pdScanTimers = [];

  const frame = document.getElementById('docFishResult');
  const previewCard = document.getElementById('docPreview');
  const emptyEl = document.getElementById('docEmptyFish');
  const imgEl = document.getElementById('pondDoctorPreviewImg');
  const grid = document.getElementById('pondDoctorHeatmapGrid');
  const overlay = document.getElementById('docScanOverlay');
  const phaseEl = document.getElementById('docScanPhase');
  const fillEl = document.getElementById('docScanFill');
  const timeEl = document.getElementById('docAnalysisTime');
  const scoreLabel = document.getElementById('docScoreLabel');
  const scoreDesc = document.getElementById('docScoreDescription');
  const scoreVal = document.getElementById('docScoreVal');

  if (emptyEl) emptyEl.classList.add('d-none');
  if (imgEl && previewSrc) {
    imgEl.src = previewSrc;
    imgEl.classList.remove('d-none');
  }
  if (grid) grid.classList.add('d-none');
  if (frame) frame.classList.add('is-scanning');
  if (previewCard && isPhotoUpload) previewCard.classList.add('is-scanning');
  if (overlay) overlay.classList.remove('d-none');
  if (timeEl) timeEl.textContent = 'AI Scanning...';
  if (scoreLabel) scoreLabel.textContent = 'Pond Doctor is Scanning...';
  if (scoreDesc) scoreDesc.textContent = 'Pond Doctor is inspecting fish patterns and identifying species & disease.';
  if (scoreVal) scoreVal.textContent = '...';

  const stages = isPhotoUpload
    ? [
        { at: 0, pct: '26%', text: 'Pond Doctor: Mapping spatial-spectral regions...' },
        { at: 850, pct: '64%', text: 'Pond Doctor: Identifying fish species & disease...' },
        { at: 1700, pct: '94%', text: 'Pond Doctor: Confirming with live water telemetry...' }
      ]
    : [
        { at: 0, pct: '38%', text: 'Pond Doctor: Sampling 8x8 patch grid...' },
        { at: 600, pct: '88%', text: 'Pond Doctor: Confirming lesion & water stress...' }
      ];

  stages.forEach(st => {
    const tid = setTimeout(() => {
      if (phaseEl) phaseEl.textContent = st.text;
      if (fillEl) fillEl.style.width = st.pct;
      if (scoreDesc) scoreDesc.textContent = st.text;
    }, st.at);
    pdScanTimers.push(tid);
  });
}

function stopPondDoctorScanShowcase() {
  pdScanTimers.forEach(clearTimeout);
  pdScanTimers = [];
  const frame = document.getElementById('docFishResult');
  const previewCard = document.getElementById('docPreview');
  const overlay = document.getElementById('docScanOverlay');
  const fillEl = document.getElementById('docScanFill');
  if (frame) frame.classList.remove('is-scanning');
  if (previewCard) previewCard.classList.remove('is-scanning');
  if (overlay) overlay.classList.add('d-none');
  if (fillEl) fillEl.style.width = '15%';
}

async function analyzePondDoctorPayload(payload) {
  const analyzeBtn = document.getElementById('docAnalyzeBtn');
  const isPhotoUpload = Boolean(payload?.image_base64);
  const showcaseMs = isPhotoUpload ? 2500 : 1200;

  if (analyzeBtn) {
    analyzeBtn.disabled = true;
    analyzeBtn.dataset.prevText = analyzeBtn.textContent;
    analyzeBtn.textContent = isPhotoUpload ? 'Pond Doctor Scanning...' : 'Scanning...';
  }
  startPondDoctorScanShowcase(payload?.image_base64 || null, isPhotoUpload);

  try {
    const fetchPromise = fetch('/api/pond-doctor/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    }).then(async res => {
      const data = await res.json();
      if (!res.ok || !data.ok) throw new Error(data.error || 'Analysis failed');
      return data.result;
    });

    const minDelayPromise = new Promise(resolve => setTimeout(resolve, showcaseMs));
    const [r] = await Promise.all([fetchPromise, minDelayPromise]);
    stopPondDoctorScanShowcase();
    renderPondDoctorResult(r);
    if (isPhotoUpload && !r.gemini_analysis?.used && r.gemini_analysis?.error) {
      showPondNotification('Pond Doctor Local Scan', r.gemini_analysis.error, 'alert');
    } else {
      const prefix = r.gemini_analysis?.used ? 'Pond Doctor Confirms' : 'Pond Doctor Scan Complete';
      showPondNotification(
        prefix,
        `${r.fish_species}: ${r.diagnosis_label} (${r.fused_severity})`,
        r.fused_severity === 'CRITICAL' || r.fused_severity === 'HIGH' ? 'alert' : 'info'
      );
    }
  } catch (err) {
    stopPondDoctorScanShowcase();
    showPondNotification('Pond Doctor Error', err.message, 'alert');
  } finally {
    if (analyzeBtn) {
      analyzeBtn.textContent = analyzeBtn.dataset.prevText || 'Analyze Fish';
      analyzeBtn.disabled = !pendingPondDoctorImageDataUrl;
    }
  }
}

document.getElementById('toggleHeatmapOverlay')?.addEventListener('change', (e) => {
  const grid = document.getElementById('pondDoctorHeatmapGrid');
  if (grid) grid.classList.toggle('hidden-grid', !e.target.checked);
});

document.querySelectorAll('[data-specimen]').forEach(btn => {
  btn.addEventListener('click', () => {
    analyzePondDoctorPayload({ specimen_type: btn.dataset.specimen });
  });
});

document.getElementById('docChooseBtn')?.addEventListener('click', (e) => {
  e.stopPropagation();
  document.getElementById('pondDoctorFileInput')?.click();
});

document.getElementById('docDropzone')?.addEventListener('click', () => {
  document.getElementById('pondDoctorFileInput')?.click();
});

const docDropzone = document.getElementById('docDropzone');
if (docDropzone) {
  ['dragenter', 'dragover'].forEach(evtName => {
    docDropzone.addEventListener(evtName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      docDropzone.classList.add('drag-over');
    });
  });
  ['dragleave', 'drop'].forEach(evtName => {
    docDropzone.addEventListener(evtName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      docDropzone.classList.remove('drag-over');
    });
  });
  docDropzone.addEventListener('drop', (e) => {
    const file = e.dataTransfer?.files?.[0];
    if (file) stagePondDoctorFile(file);
  });
}

document.getElementById('pondDoctorFileInput')?.addEventListener('change', (e) => {
  const file = e.target.files?.[0];
  if (file) stagePondDoctorFile(file);
});

document.getElementById('docRemoveBtn')?.addEventListener('click', (e) => {
  e.stopPropagation();
  resetPondDoctorUpload();
});

document.getElementById('docResetBtn')?.addEventListener('click', () => {
  resetPondDoctorUpload();
});

document.getElementById('docAnalyzeBtn')?.addEventListener('click', () => {
  if (pendingPondDoctorImageDataUrl) {
    analyzePondDoctorPayload({ image_base64: pendingPondDoctorImageDataUrl });
  }
});

document.getElementById('docDetailsBtn')?.addEventListener('click', () => {
  if (!lastPondDoctorResult) {
    showPondNotification('No Scan Yet', 'Upload a fish photo or run a Quick Specimen first.', 'info');
    return;
  }
  const r = lastPondDoctorResult;
  const affected = r.model_info?.affected_tokens ?? 0;
  const subject = r.model_info?.subject_tokens ?? 64;
  showPondNotification(
    `Token Diagnostics • ${r.diagnosis_label}`,
    `${affected}/${subject} lesion tokens • Visual ${r.visual_disease_score}/100 • Water ${r.water_stress_score}/100 • Fused ${r.fused_risk_score}/100 (${r.fused_severity})`,
    r.fused_severity === 'CRITICAL' || r.fused_severity === 'HIGH' ? 'alert' : 'info'
  );
});

// 5. Federated Pond-to-Pond Outbreak Radar
function renderRadarUI(radar) {
  if (!radar) return;
  const badge = document.getElementById('radarStatusBadge');
  const warnBox = document.getElementById('radarWarningsBox');
  const list = document.getElementById('radarNodesList');
  if (badge) {
    badge.textContent = radar.status || 'CLEAR';
    badge.className = `badge rounded-pill ${radar.status === 'WARNING' ? 'bg-danger text-white' : 'bg-success text-white'}`;
  }
  if (warnBox) {
    if (Array.isArray(radar.warnings) && radar.warnings.length > 0) {
      warnBox.innerHTML = radar.warnings.map(w => `<div class="text-danger">⚠ ${escapeHtml(w)}</div>`).join('');
    } else {
      warnBox.textContent = `No upstream canal outbreak warnings. Regional risk index: ${radar.regional_outbreak_risk_pct ?? 15}%.`;
    }
  }
  if (list && Array.isArray(radar.nodes)) {
    list.innerHTML = radar.nodes.map(n => {
      const isWarn = Number(n.risk_score) >= 55 || (n.disease_alert && n.disease_alert !== 'NONE');
      return `
        <div class="radar-node-tile ${isWarn ? 'radar-warn' : ''}">
          <div class="d-flex justify-content-between align-items-center mb-1">
            <strong>${escapeHtml(n.node_alias)}</strong>
            <span class="badge ${isWarn ? 'bg-danger' : 'bg-success'} text-white">${Math.round(n.risk_score)}%</span>
          </div>
          <div class="text-muted">${escapeHtml(n.canal_zone)} • ${n.distance_km} km</div>
          <div class="mt-1">State: <strong>${escapeHtml(String(n.pond_nature).replace(/_/g, ' '))}</strong></div>
          <div class="text-muted">Hash: <code>${escapeHtml(n.anomaly_vector_hash)}</code></div>
        </div>
      `;
    }).join('');
  }
}

document.getElementById('radarBroadcastBtn')?.addEventListener('click', async () => {
  const res = await fetch('/api/radar/broadcast', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
  const data = await res.json();
  if (data.ok) {
    renderRadarUI(data.radar);
    showPondNotification('Radar Broadcast Sent', 'Anonymized pond risk vector shared with canal peers.', 'info');
  }
});

document.getElementById('radarSimBloomBtn')?.addEventListener('click', async () => {
  const res = await fetch('/api/radar/simulate-peer', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scenario: 'upstream_bloom_crash' })
  });
  const data = await res.json();
  if (data.ok) {
    renderRadarUI(data.radar);
    showPondNotification('Upstream Canal Alert', 'Upstream peer flagged Bloom Crash — hold intake water!', 'alert');
  }
});

document.getElementById('radarClearBtn')?.addEventListener('click', async () => {
  const res = await fetch('/api/radar/simulate-peer', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scenario: 'clear' })
  });
  const data = await res.json();
  if (data.ok) renderRadarUI(data.radar);
});

// 6. Vernacular Voice-First Co-Pilot
document.getElementById('voiceLangSelect')?.addEventListener('change', (e) => {
  const lang = e.target.value || 'en';
  localStorage.setItem(STORAGE_KEYS.voiceLang, lang);
  const cfgSel = document.getElementById('cfgVoiceLang');
  if (cfgSel) cfgSel.value = lang;
});

document.getElementById('speakAdvisoryBtn')?.addEventListener('click', async () => {
  if (window.R5I18n) {
    await window.R5I18n.speakLiveBriefing();
    return;
  }
  const lang = document.getElementById('cfgVoiceLang')?.value || localStorage.getItem(STORAGE_KEYS.voiceLang) || 'en';
  try {
    const res = await fetch(`/api/voice-advisory?lang=${encodeURIComponent(lang)}`, { cache: 'no-store' });
    const data = await res.json();
    if (!res.ok || !data.ok) return;
    showPondNotification(`Voice Co-Pilot (${data.language_name})`, data.script, 'info');
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(data.script);
      utter.lang = data.speech_lang || 'en-IN';
      utter.rate = 0.95;
      const voices = window.speechSynthesis.getVoices();
      const match = voices.find(v => v.lang.toLowerCase().startsWith(lang)) ||
                    voices.find(v => v.lang === utter.lang);
      if (match) utter.voice = match;
      window.speechSynthesis.speak(utter);
    }
  } catch (_err) {}
});

loadPondDoctorHistory();

// ================= REQUIREMENTS HUB (R1 - R5) =================
document.querySelectorAll('#view-requirements .req-tab-btn[data-req-tab]').forEach(btn => {
  btn.addEventListener('click', () => {
    const tab = btn.dataset.reqTab;
    document.querySelectorAll('#view-requirements .req-tab-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    document.querySelectorAll('#view-requirements .req-panel').forEach(panel => panel.classList.remove('active'));
    const targetPanel = document.getElementById(`reqPanel-${tab}`);
    if (targetPanel) targetPanel.classList.add('active');
  });
});

function formatR1Timestamp(isoStr) {
  if (!isoStr) return { text: '--', ago: 'Waiting…' };
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return { text: String(isoStr), ago: 'Live' };
  const diffSec = Math.max(0, Math.round((Date.now() - d.getTime()) / 1000));
  const ago = diffSec < 2 ? 'Just now' : (diffSec < 60 ? `${diffSec}s ago` : `${Math.floor(diffSec / 60)}m ago`);
  return {
    text: d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: true }),
    ago,
  };
}

function renderR1PondCardSet(prefix, pond, meta) {
  if (!pond) return;
  const r = pond.readings || null;
  const alerts = Array.isArray(pond.alerts) ? pond.alerts : [];
  const alertMap = {};
  alerts.forEach(a => { alertMap[a.channel] = a; });

  const sourceEl = document.getElementById(`${prefix}Source`);
  if (sourceEl) sourceEl.textContent = pond.declared_type || pond.source_type || '--';

  const tInfo = formatR1Timestamp(pond.timestamp);
  const agoEl = document.getElementById(`${prefix}Ago`);
  const tsEl = document.getElementById(`${prefix}Timestamp`);
  if (agoEl) agoEl.textContent = pond.has_live_data ? `Synced ${tInfo.ago}` : 'Awaiting Live';
  if (tsEl) tsEl.textContent = tInfo.text;

  const bannerEl = document.getElementById(`${prefix}Banner`);
  const titleEl = document.getElementById(`${prefix}BannerTitle`);
  const subEl = document.getElementById(`${prefix}BannerSub`);
  const pillEl = document.getElementById(`${prefix}StatusPill`);
  const shieldEl = document.getElementById(`${prefix}Shield`);
  const isAlert = pond.status === 'ALERT' || pond.status === 'FAULT';
  const isWait = pond.status === 'WAITING';

  if (bannerEl) bannerEl.classList.toggle('warning-state', isAlert);
  if (titleEl) titleEl.textContent = pond.status_title || 'Status';
  if (subEl) subEl.textContent = pond.status_summary || '';
  if (pillEl) {
    pillEl.textContent = pond.status || 'WAITING';
    pillEl.className = `r1-status-pill ${isAlert ? 'status-alert' : (isWait ? 'status-wait' : 'status-ok')}`;
  }
  if (shieldEl) {
    const iconName = isAlert ? 'shield-alert' : (isWait ? 'cpu' : 'shield-check');
    shieldEl.innerHTML = `<i data-lucide="${iconName}" style="width:22px;height:22px;"></i>`;
  }

  const chSpecs = [
    { key: 'temp_c', suffix: 'Temp', digits: 1, unit: '°C' },
    { key: 'ph', suffix: 'Ph', digits: 2, unit: '' },
    { key: 'tds_ppt', suffix: 'Tds', digits: 1, unit: 'ppt' },
    { key: 'turbidity_ntu', suffix: 'Turb', digits: 1, unit: 'NTU' },
    { key: 'do_mg_l', suffix: 'Do', digits: 1, unit: 'mg/L' },
  ];

  chSpecs.forEach(spec => {
    const valEl = document.getElementById(`${prefix}Val${spec.suffix}`);
    const rangeEl = document.getElementById(`${prefix}Range${spec.suffix}`);
    const badgeEl = document.getElementById(`${prefix}Badge${spec.suffix}`);
    const cardEl = document.getElementById(`${prefix}Card${spec.suffix}`);

    const safe = meta?.[spec.key]?.safe;
    if (rangeEl && Array.isArray(safe) && safe.length === 2) {
      rangeEl.textContent = `Safe: ${safe[0]} – ${safe[1]}${spec.unit ? ' ' + spec.unit : ''}`;
    }
    if (!r || r[spec.key] === undefined || r[spec.key] === null) {
      if (valEl) valEl.textContent = '--';
      if (badgeEl) {
        badgeEl.textContent = 'WAIT';
        badgeEl.className = 'r1-ch-badge';
      }
      if (cardEl) cardEl.classList.remove('is-alert');
      return;
    }

    if (valEl) valEl.textContent = Number(r[spec.key]).toFixed(spec.digits);
    const chAlert = alertMap[spec.key];
    if (badgeEl) {
      badgeEl.textContent = chAlert ? chAlert.direction : 'OK';
      badgeEl.className = `r1-ch-badge ${chAlert ? 'alert' : 'ok'}`;
    }
    if (cardEl) cardEl.classList.toggle('is-alert', Boolean(chAlert));
  });
}

function renderR1DualPondView(state) {
  const r1 = state?.r1_ponds;
  if (!r1) return;
  const meta = r1.channel_meta || state.channel_meta || {};

  const spLabel = document.getElementById('r1SpeciesLabel');
  if (spLabel) spLabel.textContent = r1.species_name || state.species_profile?.species_name || 'Whiteleg Shrimp';

  const phSafe = meta?.ph?.safe || [7.4, 8.6];
  const phCheckEl = document.getElementById('r1PhCheckPill');
  const p1Alerts = Array.isArray(r1.pond_1?.alerts) ? r1.pond_1.alerts : [];
  const phAlert = p1Alerts.find(a => a.channel === 'ph');
  if (phCheckEl) {
    if (!r1.pond_1?.has_live_data) {
      phCheckEl.textContent = `Safe Band: ${phSafe[0]} – ${phSafe[1]} (Waiting)`;
      phCheckEl.style.color = '';
    } else if (phAlert) {
      phCheckEl.textContent = `pH ALERT (${phAlert.value} • ${phAlert.direction})`;
      phCheckEl.style.color = '#b91c1c';
    } else {
      phCheckEl.textContent = `pH Normal (${Number(r1.pond_1.readings.ph).toFixed(2)} in ${phSafe[0]}–${phSafe[1]})`;
      phCheckEl.style.color = '#166534';
    }
  }

  renderR1PondCardSet('r1P1', r1.pond_1, meta);
  renderR1PondCardSet('r1P2', r1.pond_2, meta);

  const log = Array.isArray(r1.alert_log) ? r1.alert_log : [];
  const countBadge = document.getElementById('r1AlertCountBadge');
  if (countBadge) countBadge.textContent = `${log.length} alert${log.length === 1 ? '' : 's'}`;

  const logEl = document.getElementById('r1P1AlertLog');
  if (logEl) {
    if (log.length === 0) {
      logEl.innerHTML = '<div class="text-muted small">No safe-limit breaches recorded yet. Twist the pH knob below or above safe bounds to test an instant alert.</div>';
    } else {
      logEl.innerHTML = log.map(item => {
        const t = formatR1Timestamp(item.timestamp);
        return `
          <div class="r1-alert-row">
            <div class="d-flex justify-content-between align-items-center">
              <strong style="color:#991b1b;">${escapeHtml((item.channels || []).join(', '))}</strong>
              <span class="text-muted" style="font-size:0.7rem;">${escapeHtml(t.text)}</span>
            </div>
            <div>${escapeHtml(item.summary || '')}</div>
          </div>`;
      }).join('');
    }
  }
  if (window.lucide) window.lucide.createIcons();
}

// ================= R2: FAULT VS REAL ANOMALY & DO PREDICTION =================
let r2DoChartInstance = null;
let r2LastBenchTs = '';

function renderR2BenchmarkResult(bench) {
  if (!bench) return;
  if (bench.generated_at && bench.generated_at === r2LastBenchTs) return;
  r2LastBenchTs = bench.generated_at || '';
  const binAccEl = document.getElementById('r2BinAcc');
  const detAccEl = document.getElementById('r2DetAcc');
  const passEl = document.getElementById('r2Pass80');
  const areaEl = document.getElementById('r2BenchReportArea');

  if (binAccEl) binAccEl.textContent = `${bench.binary_accuracy_pct}%`;
  if (detAccEl) detAccEl.textContent = `${bench.detailed_accuracy_pct}%`;
  if (passEl) {
    passEl.textContent = bench.all_classes_pass_80 ? 'PASS (>=80%)' : 'CHECK';
    passEl.style.color = bench.all_classes_pass_80 ? '#166534' : '#b91c1c';
  }
  if (!areaEl) return;

  const detLabels = bench.detailed_labels || [];
  const detRep = bench.detailed_report || {};
  const detAcc = bench.detailed_per_class_accuracy || {};
  const binCm = bench.binary_confusion_matrix || [[0, 0], [0, 0]];

  const rowsHtml = detLabels.map(lbl => {
    const m = detRep[lbl] || {};
    const acc = detAcc[lbl] ?? 0;
    const prec = ((m.precision || 0) * 100).toFixed(1);
    const rec = ((m.recall || 0) * 100).toFixed(1);
    const f1 = ((m['f1-score'] || 0) * 100).toFixed(1);
    const sup = m.support || 0;
    return `
      <tr>
        <td><strong>${escapeHtml(lbl.replace(/_/g, ' '))}</strong></td>
        <td>${sup}</td>
        <td>
          <div class="r2-acc-bar-wrap">
            <strong style="color:${acc >= 80 ? '#166534' : '#b91c1c'};">${acc}%</strong>
            <span class="r2-acc-bar"><span style="width:${Math.min(100, Math.max(0, acc))}%;"></span></span>
          </div>
        </td>
        <td>${prec}%</td>
        <td>${rec}%</td>
        <td>${f1}%</td>
      </tr>`;
  }).join('');

  areaEl.innerHTML = `
    <div class="r2-section-label">▤ Classification Report</div>
    <div class="table-responsive">
      <table class="r2-report-table">
        <thead>
          <tr><th>Class</th><th>N</th><th>Accuracy</th><th>Precision</th><th>Recall</th><th>F1</th></tr>
        </thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>
    <div class="r2-matrix">
      <div class="r2-matrix-title">▦ 2×2 Binary Confusion Matrix (20 Faults / 20 Anomalies)</div>
      <div class="r2-matrix-grid">
        <div class="r2-matrix-cell is-hit">Fault → Fault<b>${binCm[0]?.[0] ?? 0}</b></div>
        <div class="r2-matrix-cell ${(binCm[0]?.[1] ?? 0) > 0 ? 'is-miss' : ''}">Fault → Pond<b>${binCm[0]?.[1] ?? 0}</b></div>
        <div class="r2-matrix-cell ${(binCm[1]?.[0] ?? 0) > 0 ? 'is-miss' : ''}">Pond → Fault<b>${binCm[1]?.[0] ?? 0}</b></div>
        <div class="r2-matrix-cell is-hit">Pond → Pond<b>${binCm[1]?.[1] ?? 0}</b></div>
      </div>
    </div>
  `;
}

function renderR2DoPrediction(pred) {
  const leadEl = document.getElementById('r2LeadTimeVal');
  const curEl = document.getElementById('r2LeadCurrentDo');
  const safeEl = document.getElementById('r2LeadSafeDo');
  const sumEl = document.getElementById('r2LeadSummary');
  const canvas = document.getElementById('r2DoChart');

  if (!pred) {
    if (leadEl) leadEl.textContent = '--';
    if (curEl) curEl.textContent = '--';
    if (safeEl) safeEl.textContent = '--';
    if (sumEl) sumEl.textContent = 'Waiting for live DO telemetry from ESP32 or Mobile Controller…';
    if (r2DoChartInstance) {
      r2DoChartInstance.data.labels = [];
      r2DoChartInstance.data.datasets[0].data = [];
      r2DoChartInstance.data.datasets[1].data = [];
      r2DoChartInstance.update('none');
    }
    return;
  }

  if (leadEl) {
    if (pred.lead_time_hours === 0) {
      leadEl.textContent = '0.00 hrs (CRITICAL NOW)';
      leadEl.style.color = '#be123c';
    } else if (!pred.crash_predicted) {
      leadEl.textContent = `${pred.lead_time_hours} hrs+ (Safe)`;
      leadEl.style.color = '#065f46';
    } else {
      leadEl.textContent = `${pred.lead_time_hours} hrs (${pred.lead_time_minutes} min)`;
      leadEl.style.color = '#042f2e';
    }
  }
  if (curEl) curEl.textContent = `${pred.current_do_mg_l} mg/L`;
  if (safeEl) safeEl.textContent = `${pred.safe_floor_mg_l} mg/L`;
  if (sumEl) sumEl.textContent = pred.summary || '';

  if (!canvas || typeof Chart === 'undefined' || !Array.isArray(pred.trajectory)) return;
  const labels = pred.trajectory.map(p => p.label);
  const doSeries = pred.trajectory.map(p => p.do_mg_l);
  const floorSeries = pred.trajectory.map(p => p.safe_floor_mg_l);
  const safeFloor = Number(pred.safe_floor_mg_l || 5.0);
  const pointColors = doSeries.map(v => (Number(v) < safeFloor ? '#e11d48' : '#0891b2'));
  const maxY = Math.max(8.5, Math.ceil((Math.max(...doSeries, safeFloor) + 0.6) * 2) / 2);

  if (r2DoChartInstance) {
    r2DoChartInstance.data.labels = labels;
    r2DoChartInstance.data.datasets[0].data = doSeries;
    r2DoChartInstance.data.datasets[0].pointBackgroundColor = pointColors;
    r2DoChartInstance.data.datasets[1].data = floorSeries;
    r2DoChartInstance.options.scales.y.suggestedMax = maxY;
    r2DoChartInstance.update('none');
    return;
  }

  const chartCtx = canvas.getContext('2d');
  const liquidGrad = chartCtx.createLinearGradient(0, 0, 0, 200);
  liquidGrad.addColorStop(0, 'rgba(6, 182, 212, 0.44)');
  liquidGrad.addColorStop(0.55, 'rgba(13, 148, 136, 0.22)');
  liquidGrad.addColorStop(1, 'rgba(16, 185, 129, 0.05)');

  r2DoChartInstance = new Chart(chartCtx, {
    type: 'line',
    data: {
      labels,
      datasets: [
        {
          label: 'Live / Projected DO (mg/L)',
          data: doSeries,
          borderColor: '#0284c7',
          backgroundColor: liquidGrad,
          borderWidth: 3,
          tension: 0.35,
          fill: true,
          pointRadius: 4,
          pointHoverRadius: 6,
          pointBackgroundColor: pointColors,
          pointBorderColor: '#ffffff',
          pointBorderWidth: 1.5,
        },
        {
          label: 'Safe Floor',
          data: floorSeries,
          borderColor: '#e11d48',
          borderDash: [6, 5],
          borderWidth: 2,
          pointRadius: 0,
          fill: false,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      plugins: {
        legend: {
          display: true,
          position: 'bottom',
          labels: { color: '#064b39', font: { weight: 'bold', size: 11 } },
        },
      },
      scales: {
        x: {
          grid: { color: 'rgba(13, 148, 136, 0.12)' },
          ticks: { color: '#134e4a', font: { size: 10, weight: '600' } },
        },
        y: {
          beginAtZero: false,
          suggestedMin: 2.0,
          suggestedMax: maxY,
          grid: { color: 'rgba(13, 148, 136, 0.14)' },
          ticks: { color: '#134e4a', font: { size: 10, weight: '600' } },
        },
      },
    },
  });
}

function renderR2View(state) {
  const r2 = state?.r2_state;
  if (!r2) return;
  const cls = r2.classification || {};
  const cat = cls.category || 'WAITING';

  const badgeEl = document.getElementById('r2LiveBadge');
  const heroTsEl = document.getElementById('r2HeroTimestamp');
  const boxEl = document.getElementById('r2StatusBox');
  const iconEl = document.getElementById('r2BannerIcon');
  const labelEl = document.getElementById('r2StatusLabel');
  const reasonEl = document.getElementById('r2StatusReason');
  const metaEl = document.getElementById('r2BannerMeta');
  const subEl = document.getElementById('r2StatusSubtype');
  const trustEl = document.getElementById('r2TrustScore');
  const gaugeEl = document.getElementById('r2TrustGauge');

  if (badgeEl) {
    badgeEl.textContent = cls.label || cat;
    badgeEl.className = `r2-live-badge ${cat === 'SENSOR_FAULT' ? 'badge-fault' : (cat === 'POND_PROBLEM' ? 'badge-pond' : 'badge-normal')}`;
  }
  if (heroTsEl) {
    const ht = formatR1Timestamp(r2.timestamp);
    heroTsEl.textContent = ht.text;
  }
  if (boxEl) {
    boxEl.className = `r2-fault-banner ${cat === 'SENSOR_FAULT' ? 'is-fault' : (cat === 'POND_PROBLEM' ? 'is-pond' : '')}`;
  }
  if (iconEl) {
    iconEl.textContent = cat === 'SENSOR_FAULT' ? '⚠️' : (cat === 'POND_PROBLEM' ? '🚨' : (cat === 'NORMAL' ? '✅' : '🛡️'));
  }
  if (labelEl) labelEl.textContent = cls.label ? `${cls.label} — ${String(cls.subtype || '').replace(/_/g, ' ')}` : 'Waiting';
  if (reasonEl) reasonEl.textContent = cls.reason || '';
  if (metaEl) {
    const sLbl = cls.sensor_label || '--';
    const rSum = cls.reading_summary || '--';
    metaEl.textContent = `Sensor: ${sLbl} • Current: ${rSum}`;
  }
  if (subEl) subEl.textContent = String(cls.subtype || '--').replace(/_/g, ' ');
  const tScore = r2.trust?.trust_score;
  if (trustEl) trustEl.textContent = tScore !== undefined ? `${Math.round(tScore)}%` : '--';
  if (gaugeEl) gaugeEl.style.setProperty('--trust-pct', String(tScore !== undefined ? Math.max(0, Math.min(100, Number(tScore))) : 0));

  if (r2.last_benchmark) renderR2BenchmarkResult(r2.last_benchmark);
  renderR2DoPrediction(r2.live_do_prediction || r2.last_do_prediction || null);

  const liveDoEl = document.getElementById('r2LiveLeftDo');
  const liveMlEl = document.getElementById('r2LiveLeftMl');
  const liveRiskEl = document.getElementById('r2LiveLeftRisk');
  const la = r2.live_analysis || {};
  if (liveDoEl) {
    if (r2.has_live_data && r2.readings && r2.readings.do_mg_l !== undefined) {
      const doVal = Number(r2.readings.do_mg_l).toFixed(2);
      const safeFloor = Number(state.channel_meta?.do_mg_l?.safe?.[0] ?? 5.0);
      liveDoEl.textContent = `${doVal} mg/L`;
      liveDoEl.style.color = Number(doVal) < safeFloor ? '#be123c' : '#065f46';
    } else {
      liveDoEl.textContent = '--';
      liveDoEl.style.color = '';
    }
  }
  if (liveMlEl) {
    const nature = String(la.pond_title || la.pond_nature || 'Waiting…');
    const conf = la.ml_confidence_pct ? ` (${la.ml_confidence_pct}%)` : '';
    liveMlEl.textContent = r2.has_live_data ? `${nature}${conf}` : 'Waiting for live input…';
  }
  if (liveRiskEl) {
    liveRiskEl.textContent = r2.has_live_data
      ? `${la.risk_level || 'NORMAL'} • ${la.risk_score ?? 0}/100`
      : '--';
  }

  const logs = Array.isArray(r2.alert_log) ? r2.alert_log : [];
  const cntEl = document.getElementById('r2AlertLogCount');
  const listEl = document.getElementById('r2AlertLogList');
  if (cntEl) cntEl.textContent = `${logs.length} logged`;
  if (listEl) {
    if (logs.length === 0) {
      listEl.innerHTML = '<div class="text-muted small p-3">No faults or pond anomalies logged yet. Inject a fault or anomaly above to see explicit classification reasons.</div>';
    } else {
      listEl.innerHTML = logs.map(item => {
        const isFault = item.category === 'SENSOR_FAULT';
        const sev = String(item.severity || (isFault ? 'Medium' : 'High'));
        const sevCls = sev.toLowerCase() === 'high' ? 'high' : (sev.toLowerCase() === 'low' ? 'low' : '');
        const t = formatR1Timestamp(item.timestamp);
        return `
          <div class="r2-alert-row ${isFault ? '' : 'critical'}">
            <div class="r2-alert-title">
              <span class="r2-alert-symbol">${isFault ? '⚠' : '❗'}</span>
              <div>
                <b>[${escapeHtml(item.label || item.category)}] — ${escapeHtml(String(item.subtype || '').replace(/_/g, ' '))}</b>
                <p>${escapeHtml(item.reason || '')}</p>
              </div>
            </div>
            <div class="r2-alert-cell">◷ ${escapeHtml(t.text)}</div>
            <div><span class="r2-severity ${sevCls}">${escapeHtml(sev)}</span></div>
            <div class="r2-alert-cell">${escapeHtml(item.reading_summary || item.sensor_label || '--')}</div>
            <div class="r2-alert-cell r2-action-cell">${escapeHtml(item.suggested_action || 'Inspect pond & sensor.')}</div>
          </div>`;
      }).join('');
    }
  }
}

document.querySelectorAll('#reqPanel-R2 [data-r2-inject]').forEach(btn => {
  btn.addEventListener('click', async () => {
    const eventType = btn.dataset.r2Inject;
    try {
      const res = await fetch('/api/requirements/r2/inject', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ event_type: eventType }),
      });
      const data = await res.json();
      if (data.ok) {
        await pollBackend();
        const label = data.r2_state?.classification?.label || 'Updated';
        const reason = data.r2_state?.classification?.reason || '';
        showPondNotification(`R2 • ${label}`, reason, label === 'NORMAL' ? 'info' : 'alert');
      }
    } catch (_err) {}
  });
});

document.getElementById('r2RunBenchmarkBtn')?.addEventListener('click', async () => {
  const btn = document.getElementById('r2RunBenchmarkBtn');
  if (btn) btn.disabled = true;
  try {
    const res = await fetch('/api/requirements/r2/benchmark', { method: 'POST' });
    const data = await res.json();
    if (data.ok && data.benchmark) {
      renderR2BenchmarkResult(data.benchmark);
      showPondNotification(
        'R2 20+20 Benchmark Complete',
        `Binary Acc: ${data.benchmark.binary_accuracy_pct}% • 4-Class Acc: ${data.benchmark.detailed_accuracy_pct}%`,
        'info'
      );
    }
  } finally {
    if (btn) btn.disabled = false;
  }
});

document.getElementById('r2PredictDoBtn')?.addEventListener('click', async () => {
  const btn = document.getElementById('r2PredictDoBtn');
  if (btn) btn.disabled = true;
  try {
    const res = await fetch('/api/requirements/r2/predict-do', { method: 'POST' });
    const data = await res.json();
    if (data.ok && data.prediction) {
      renderR2DoPrediction(data.prediction);
      showPondNotification('R2 DO Crash Forecast', data.prediction.summary, 'alert');
    }
  } finally {
    if (btn) btn.disabled = false;
  }
});

// ================= ANALYTICS R3: GUIDED INVESTIGATION, +30M RECOVERY & TELUGU =================
let r3Lang = 'en';
let r3UserPickedAnomaly = false;
let r3ActiveAnomalyKey = 'nighttime_respiration_depletion';
const r3CheckedSteps = new Set();
let r3LastCatalog = null;
let r3LastSignature = '';

function renderR3ChecklistSteps() {
  const catalog = r3LastCatalog;
  if (!catalog) return;
  const tpl = catalog[r3ActiveAnomalyKey] || Object.values(catalog)[0];
  if (!tpl) return;

  const isTe = r3Lang === 'te';
  const hEl = document.getElementById('r3ChecklistHeading');
  const sEl = document.getElementById('r3ChecklistSub');
  const recH = document.getElementById('r3RecoveryHeading');
  if (hEl) hEl.textContent = isTe ? '4-దశల మార్గదర్శక చర్యల జాబితా' : '4-Step Guided Action Checklist';
  if (sEl) sEl.textContent = isTe ? 'ఏరేటర్ • మేత • నీటి మార్పిడి • తిరిగి తనిఖీ' : 'Aerator • Feeding • Water Exchange • Verification';
  if (recH) recH.textContent = isTe ? '+30 నిమిషాల తర్వాత ఫలితం & వారపు నివేదిక' : '+30 Min Follow-Up & Weekly Report';

  const titleEl = document.getElementById('r3AlertTitle');
  const descEl = document.getElementById('r3AlertDesc');
  if (titleEl) titleEl.textContent = isTe ? tpl.title_te : tpl.title_en;
  if (descEl) descEl.textContent = isTe ? tpl.alert_te : tpl.alert_en;

  const steps = Array.isArray(tpl.steps) ? tpl.steps : [];
  const total = steps.length || 4;
  const doneCount = steps.filter(st => r3CheckedSteps.has(st.id)).length;

  const pillEl = document.getElementById('r3ProgressPill');
  const fillEl = document.getElementById('r3ProgressFill');
  if (pillEl) pillEl.textContent = isTe ? `${doneCount} / ${total} పూర్తి` : `${doneCount} / ${total} Steps`;
  if (fillEl) fillEl.style.width = `${Math.round((doneCount / total) * 100)}%`;

  const listEl = document.getElementById('r3StepsList');
  if (!listEl) return;
  const stepIcons = { aerator: '⚙️', feeding: '🍤', water_exchange: '💧', verify: '✅' };
  listEl.innerHTML = steps.map((st, idx) => {
    const checked = r3CheckedSteps.has(st.id);
    const tagTxt = isTe ? (st.tag_te || st.tag) : st.tag;
    const bodyTxt = isTe ? st.te : st.en;
    const icon = stepIcons[st.id] || '🔹';
    return `
      <label class="r3-step-card ${checked ? 'is-checked' : ''}" data-r3-step-card="${escapeHtml(st.id)}">
        <input type="checkbox" value="${escapeHtml(st.id)}" ${checked ? 'checked' : ''} />
        <span class="r3-step-icon-badge" aria-hidden="true">${icon}</span>
        <div>
          <span class="r3-step-tag">${idx + 1}. ${escapeHtml(tagTxt)}</span>
          <div class="small fw-semibold text-dark">${escapeHtml(bodyTxt)}</div>
        </div>
      </label>`;
  }).join('');

  listEl.querySelectorAll('input[type="checkbox"]').forEach(cb => {
    cb.addEventListener('change', () => {
      if (cb.checked) r3CheckedSteps.add(cb.value);
      else r3CheckedSteps.delete(cb.value);
      renderR3ChecklistSteps();
    });
  });
}

function renderR3AnalyticsHub(state) {
  const r3 = state?.r3_state;
  if (!r3) return;
  r3LastCatalog = r3.checklists || r3LastCatalog;

  if (r3.active_live_alert && !r3UserPickedAnomaly && r3.recommended_anomaly) {
    r3ActiveAnomalyKey = r3.recommended_anomaly;
    const sel = document.getElementById('r3AnomalySelect');
    if (sel && sel.value !== r3ActiveAnomalyKey) sel.value = r3ActiveAnomalyKey;
  }

  const bannerEl = document.getElementById('r3AlertBanner');
  const chipEl = document.getElementById('r3LiveAlertChip');
  if (bannerEl) bannerEl.classList.toggle('is-normal', !r3.active_live_alert);
  if (chipEl) {
    if (r3.active_live_alert) {
      chipEl.textContent = r3Lang === 'te' ? 'లైవ్ హెచ్చరిక (ESP32)' : 'LIVE ESP32 ALERT';
    } else {
      chipEl.textContent = r3Lang === 'te' ? 'మార్గదర్శక జాబితా సిద్ధం' : 'GUIDE READY';
    }
  }

  const miniEl = document.getElementById('r3LiveReadingMini');
  if (miniEl) {
    const lr = r3.live_readings;
    miniEl.textContent = lr
      ? `Live DO: ${Number(lr.do_mg_l).toFixed(2)} mg/L • pH: ${Number(lr.ph).toFixed(2)} • Temp: ${Number(lr.temp_c).toFixed(1)} °C`
      : 'Live DO: Waiting for ESP32 / Mobile stream';
  }

  // Only re-render checklist DOM when anomaly, language, or checklist structure changes
  const sig = `${r3Lang}|${r3ActiveAnomalyKey}|${r3.active_live_alert}`;
  if (sig !== r3LastSignature) {
    r3LastSignature = sig;
    renderR3ChecklistSteps();
  }

  // Recovery flow + weekly summary + history
  const invs = Array.isArray(r3.investigations) ? r3.investigations : [];
  const latestInv = invs[0] || null;
  const initValEl = document.getElementById('r3FlowInitVal');
  const initTimeEl = document.getElementById('r3FlowInitTime');
  const actStepsEl = document.getElementById('r3FlowActionSteps');
  const pondTagEl = document.getElementById('r3FlowPondTag');
  const postValEl = document.getElementById('r3FlowPostVal');
  const recTimeEl = document.getElementById('r3FlowRecTime');
  const afterNode = document.querySelector('#r3RecoveryFlowCard .r3-flow-node.is-after');

  if (!latestInv) {
    if (initValEl) initValEl.textContent = '--';
    if (initTimeEl) initTimeEl.textContent = 'Not logged';
    if (actStepsEl) actStepsEl.textContent = '--';
    if (pondTagEl) pondTagEl.textContent = 'Pond 1';
    if (postValEl) postValEl.textContent = 'Pending';
    if (recTimeEl) recTimeEl.textContent = '--';
    if (afterNode) afterNode.classList.remove('is-recovered');
  } else {
    const ir = latestInv.initial_readings || {};
    const pr = latestInv.reading_30m_later || null;
    const tAct = formatR1Timestamp(latestInv.action_timestamp);
    if (initValEl) initValEl.textContent = `DO ${ir.do_mg_l ?? '--'} • pH ${ir.ph ?? '--'}`;
    if (initTimeEl) initTimeEl.textContent = tAct.text;
    if (actStepsEl) actStepsEl.textContent = `${(latestInv.steps_completed || []).length}/${latestInv.steps_total} steps`;
    if (pondTagEl) pondTagEl.textContent = latestInv.pond_id === 'pond_2' ? 'Pond 2' : 'Pond 1';
    if (pr) {
      if (postValEl) postValEl.textContent = `DO ${pr.do_mg_l ?? '--'} • pH ${pr.ph ?? '--'}`;
      if (recTimeEl) recTimeEl.textContent = `${latestInv.status} (${latestInv.recovery_minutes ?? 30}m)`;
      if (afterNode) afterNode.classList.toggle('is-recovered', latestInv.status === 'RECOVERED');
    } else {
      if (postValEl) postValEl.textContent = 'Click +30m';
      if (recTimeEl) recTimeEl.textContent = 'Awaiting +30m check';
      if (afterNode) afterNode.classList.remove('is-recovered');
    }
  }

  const wGrid = document.getElementById('r3WeeklySummaryGrid');
  if (wGrid && Array.isArray(r3.weekly_summary)) {
    wGrid.innerHTML = r3.weekly_summary.map(p => `
      <div class="r3-pond-sum-card">
        <strong>${escapeHtml(p.pond_name)}</strong>
        <span>Alerts: ${p.total_alerts} • Actions: ${p.actions_logged} • Avg: ${p.avg_recovery_min !== null ? p.avg_recovery_min + 'm' : '--'}</span>
      </div>`).join('');
  }

  const hList = document.getElementById('r3InvestigationsList');
  if (hList) {
    if (invs.length === 0) {
      hList.innerHTML = '<div class="text-muted small p-2">Check off the 4 steps on the left and click <strong>Log Actions Taken</strong>, then adjust DO back to safe range and click <strong>Capture +30m Reading</strong>.</div>';
    } else {
      const isTe = r3Lang === 'te';
      hList.innerHTML = invs.slice(0, 20).map(inv => {
        const ir = inv.initial_readings || {};
        const pr = inv.reading_30m_later || null;
        const dtObj = inv.action_timestamp ? new Date(inv.action_timestamp) : null;
        const actDateTime = dtObj && !Number.isNaN(dtObj.getTime())
          ? dtObj.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: true })
          : formatR1Timestamp(inv.action_timestamp).text;
        const title = isTe ? inv.alert_title_te : inv.alert_title_en;
        const postTxt = pr ? `DO ${pr.do_mg_l} mg/L (${inv.recovery_minutes ?? 30} min)` : 'Pending +30m follow-up';
        return `
          <div class="r3-inv-row ${inv.status === 'RECOVERED' ? 'is-recovered' : ''}">
            <div class="d-flex justify-content-between align-items-center">
              <strong>[${escapeHtml(inv.pond_id.toUpperCase())}] ${escapeHtml(title)}</strong>
              <span class="badge ${inv.status === 'RECOVERED' ? 'bg-success' : 'bg-warning text-dark'}">${escapeHtml(inv.status)}</span>
            </div>
            <div class="text-muted mt-1">${escapeHtml(inv.action_taken_summary)} • ${escapeHtml(actDateTime)}</div>
            <div class="mt-1">Initial DO: <strong>${ir.do_mg_l ?? '--'}</strong> → +30m: <strong>${escapeHtml(postTxt)}</strong></div>
          </div>`;
      }).join('');
    }
  }
}

document.querySelectorAll('#r3AnalyticsHub [data-r3-lang]').forEach(btn => {
  btn.addEventListener('click', () => {
    r3Lang = btn.dataset.r3Lang || 'en';
    document.querySelectorAll('#r3AnalyticsHub [data-r3-lang]').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    const activePdfLang = (window.R5I18n && typeof window.R5I18n.getLang === 'function' && window.R5I18n.getLang() === 'te')
      ? 'te'
      : r3Lang;
    const pdfHref = `/api/requirements/r3/weekly-pdf?lang=${encodeURIComponent(activePdfLang)}`;
    const r3PdfBtn = document.getElementById('r3DownloadPdfBtn');
    if (r3PdfBtn) r3PdfBtn.setAttribute('href', pdfHref);
    const analyticsPdfBtn = document.getElementById('analyticsWeeklyPdfBtn');
    if (analyticsPdfBtn) analyticsPdfBtn.setAttribute('href', pdfHref);
    r3LastSignature = '';
    renderR3ChecklistSteps();
    if (lastBackendState) renderR3AnalyticsHub(lastBackendState);
  });
});

['r3DownloadPdfBtn', 'analyticsWeeklyPdfBtn'].forEach(btnId => {
  document.getElementById(btnId)?.addEventListener('click', (e) => {
    const el = e.currentTarget;
    const settingsLang = document.getElementById('cfgVoiceLang')?.value;
    const uiLang = (window.R5I18n && typeof window.R5I18n.getLang === 'function') ? window.R5I18n.getLang() : null;
    const activeLang = (uiLang === 'te' || settingsLang === 'te' || r3Lang === 'te') ? 'te' : (uiLang || settingsLang || r3Lang || 'en');
    el.setAttribute('href', `/api/requirements/r3/weekly-pdf?lang=${encodeURIComponent(activeLang)}`);
  });
});

document.getElementById('r3AnomalySelect')?.addEventListener('change', (e) => {
  r3UserPickedAnomaly = true;
  r3ActiveAnomalyKey = e.target.value || 'nighttime_respiration_depletion';
  r3CheckedSteps.clear();
  r3LastSignature = '';
  renderR3ChecklistSteps();
});

document.getElementById('r3LoadLowDoBtn')?.addEventListener('click', () => {
  r3UserPickedAnomaly = true;
  r3ActiveAnomalyKey = 'nighttime_respiration_depletion';
  const sel = document.getElementById('r3AnomalySelect');
  if (sel) sel.value = r3ActiveAnomalyKey;
  r3CheckedSteps.clear();
  r3LastSignature = '';
  renderR3ChecklistSteps();
});

document.getElementById('r3LogActionBtn')?.addEventListener('click', async () => {
  if (r3CheckedSteps.size === 0) {
    showPondNotification('Checklist Required', 'Select at least 1 checklist step before logging actions.', 'alert');
    return;
  }
  const pondId = document.getElementById('r3PondSelect')?.value || 'pond_1';
  const btn = document.getElementById('r3LogActionBtn');
  if (btn) btn.disabled = true;
  try {
    const res = await fetch('/api/requirements/r3/investigate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        pond_id: pondId,
        anomaly_type: r3ActiveAnomalyKey,
        completed_steps: Array.from(r3CheckedSteps),
      }),
    });
    const data = await res.json();
    if (data.ok) {
      await pollBackend();
      showPondNotification('Investigation Logged', `Actions recorded for ${pondId.toUpperCase()}. Now capture +30m follow-up reading.`, 'info');
    } else {
      showPondNotification('Investigation Error', data.error || 'Could not log action.', 'alert');
    }
  } finally {
    if (btn) btn.disabled = false;
  }
});

document.getElementById('r3Capture30mBtn')?.addEventListener('click', async () => {
  const btn = document.getElementById('r3Capture30mBtn');
  if (btn) btn.disabled = true;
  try {
    const res = await fetch('/api/requirements/r3/followup', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({}),
    });
    const data = await res.json();
    if (data.ok) {
      await pollBackend();
      showPondNotification('+30m Follow-Up Recorded', `Post-action status: ${data.status} (DO ${data.reading_30m?.do_mg_l ?? '--'} mg/L)`, data.status === 'RECOVERED' ? 'info' : 'alert');
    } else {
      showPondNotification('Follow-Up Error', data.error || 'Log an investigation first.', 'alert');
    }
  } finally {
    if (btn) btn.disabled = false;
  }
});

// ================= CRITICAL EMERGENCY BLINKING TAKEOVER, SIREN & VIBRATE =================
let emAudioCtx = null;
let emSirenArmed = false;
let emSirenTimer = null;
let emVibrateTimer = null;
let emActiveIncidentId = null;

function ensureEmAudioContext() {
  const AudioCtx = window.AudioContext || window.webkitAudioContext;
  if (!AudioCtx) return null;
  if (!emAudioCtx) {
    emAudioCtx = new AudioCtx();
  }
  if (emAudioCtx.state === 'suspended') {
    emAudioCtx.resume().catch(() => {});
  }
  emSirenArmed = true;
  const btn = document.getElementById('emergencySirenToggleBtn');
  const lbl = document.getElementById('emergencySirenLabel');
  if (btn) btn.classList.add('is-armed');
  if (lbl) lbl.textContent = 'Siren Armed';
  return emAudioCtx;
}

function playEmergencyPulse() {
  const ctx = emAudioCtx;
  if (!ctx || ctx.state !== 'running') return;
  try {
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sawtooth';
    osc.frequency.setValueAtTime(880, now);
    osc.frequency.setValueAtTime(660, now + 0.22);
    gain.gain.setValueAtTime(0.001, now);
    gain.gain.exponentialRampToValueAtTime(0.28, now + 0.03);
    gain.gain.exponentialRampToValueAtTime(0.22, now + 0.42);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.48);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + 0.5);
  } catch {
    // Ignore audio errors if blocked before interaction
  }
}

function startEmergencySirenLoop() {
  if (!emSirenTimer) {
    playEmergencyPulse();
    emSirenTimer = setInterval(playEmergencyPulse, 650);
  }
  if (navigator.vibrate && !emVibrateTimer) {
    navigator.vibrate([500, 180, 500, 180, 800]);
    emVibrateTimer = setInterval(() => {
      try {
        navigator.vibrate([500, 180, 500, 180, 800]);
      } catch {
        // Ignore on unsupported browsers
      }
    }, 2400);
  }
}

function stopEmergencySirenLoop() {
  if (emSirenTimer) {
    clearInterval(emSirenTimer);
    emSirenTimer = null;
  }
  if (emVibrateTimer) {
    clearInterval(emVibrateTimer);
    emVibrateTimer = null;
  }
  if (navigator.vibrate) {
    try {
      navigator.vibrate(0);
    } catch {
      // Ignore
    }
  }
}

const emDismissedLocalIds = new Set();

function syncEmergencyTakeover(em) {
  const overlay = document.getElementById('emergencyTakeoverOverlay');
  if (!overlay) return;
  if (document.body.classList.contains('android-embed')) {
    // Native EmergencyAlertActivity + PondGuardService handle full-screen alarm & siren on Android
    overlay.style.display = 'none';
    emActiveIncidentId = null;
    stopEmergencySirenLoop();
    return;
  }
  if (!em || !em.emergency_active || emDismissedLocalIds.has(em.incident_id)) {
    overlay.style.display = 'none';
    emActiveIncidentId = null;
    stopEmergencySirenLoop();
    return;
  }

  emActiveIncidentId = em.incident_id ?? null;
  const titleEl = document.getElementById('emOverlayTitle');
  const sensorEl = document.getElementById('emOverlaySensorChip');
  const reasonEl = document.getElementById('emOverlayReason');
  const actEl = document.getElementById('emOverlayAction');
  const hintEl = document.getElementById('emAudioUnlockHint');

  if (titleEl) titleEl.textContent = em.title || 'EMERGENCY: CRITICAL POND ALERT';
  if (sensorEl) sensorEl.textContent = `${em.pond_name || 'Pond 1'} • ${em.sensor || 'Sensor'}: ${em.sensor_value || '--'}`;
  if (reasonEl) reasonEl.textContent = em.reason || 'Critical pond threshold breached.';
  if (actEl) actEl.textContent = em.recommended_action || 'Activate backup aerators immediately.';
  if (hintEl) {
    hintEl.textContent = emSirenArmed
      ? 'Siren & vibration active — tap ACKNOWLEDGE after checking pond.'
      : 'Tap anywhere on screen to enable loud siren sound & press ACKNOWLEDGE.';
  }

  overlay.style.display = 'flex';
  if (emSirenArmed) {
    startEmergencySirenLoop();
  }
}

async function acknowledgeEmergencyOnServer(jumpToChecklist = false) {
  if (emActiveIncidentId !== null && emActiveIncidentId !== undefined) {
    emDismissedLocalIds.add(emActiveIncidentId);
  }
  stopEmergencySirenLoop();
  const overlay = document.getElementById('emergencyTakeoverOverlay');
  if (overlay) overlay.style.display = 'none';
  try {
    await fetch('/api/emergency/ack', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ incident_id: emActiveIncidentId }),
    });
    await pollBackend();
  } catch {
    // Ignore transient network errors
  }
  if (jumpToChecklist && typeof switchView === 'function') {
    switchView('analytics');
    document.getElementById('r3AnalyticsHub')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
}

document.getElementById('emergencySirenToggleBtn')?.addEventListener('click', () => {
  ensureEmAudioContext();
  playEmergencyPulse();
  showPondNotification('Emergency Siren Armed', 'Loud alarm & vibration will trigger immediately during any pond crisis.', 'info');
});

document.getElementById('emergencyTestBtn')?.addEventListener('click', async () => {
  ensureEmAudioContext();
  try {
    await fetch('/api/emergency/test', { method: 'POST' });
    await pollBackend();
  } catch (err) {
    showPondNotification('Test Failed', String(err), 'alert');
  }
});

document.getElementById('emergencyTakeoverOverlay')?.addEventListener('click', () => {
  ensureEmAudioContext();
  if (emActiveIncidentId !== null) startEmergencySirenLoop();
});

document.getElementById('emAckBtn')?.addEventListener('click', (e) => {
  e.stopPropagation();
  acknowledgeEmergencyOnServer(false);
});

document.getElementById('emOpenChecklistBtn')?.addEventListener('click', (e) => {
  e.stopPropagation();
  acknowledgeEmergencyOnServer(true);
});

// ================= PREDEFINED FARMER / TECHNICIAN / ADMIN LOGIN GATE =================
const AUTH_SESSION_KEY = 'pondproof_auth_session';

function fillLoginPreset(role) {
  const emailEl = document.getElementById('loginEmailInput');
  const passEl = document.getElementById('loginPasswordInput');
  const errEl = document.getElementById('loginErrorMsg');
  const fBtn = document.getElementById('loginPresetFarmer');
  const tBtn = document.getElementById('loginPresetTech');
  const aBtn = document.getElementById('loginPresetAdmin');
  if (errEl) errEl.textContent = '';

  [fBtn, tBtn, aBtn].forEach(b => b?.classList.remove('active'));
  if (role === 'admin') {
    if (emailEl) emailEl.value = 'admin@pondproof.ai';
    if (passEl) passEl.value = 'admin123';
    aBtn?.classList.add('active');
  } else if (role === 'technician') {
    if (emailEl) emailEl.value = 'tech@pondproof.ai';
    if (passEl) passEl.value = 'tech123';
    tBtn?.classList.add('active');
  } else {
    if (emailEl) emailEl.value = 'farmer@pondproof.ai';
    if (passEl) passEl.value = 'farmer123';
    fBtn?.classList.add('active');
  }
}

function showPondLoginGate() {
  const gate = document.getElementById('pondLoginGate');
  if (!gate) return;
  gate.classList.remove('is-hidden');
  const vid = document.getElementById('loginBgVideo');
  if (vid && typeof vid.play === 'function') {
    vid.play().catch(() => {});
  }
  const presetRole = document.body.classList.contains('android-embed') ? 'farmer' : activePondRole;
  fillLoginPreset(presetRole);
  try {
    if (window.PondAndroidBridge && window.PondAndroidBridge.onLoginStateChanged) {
      window.PondAndroidBridge.onLoginStateChanged(false);
    }
  } catch {}
}

function hidePondLoginGate() {
  const gate = document.getElementById('pondLoginGate');
  if (gate) gate.classList.add('is-hidden');
  const vid = document.getElementById('loginBgVideo');
  if (vid && typeof vid.pause === 'function') {
    try { vid.pause(); } catch {}
  }
  try {
    if (window.PondAndroidBridge && window.PondAndroidBridge.onLoginStateChanged) {
      window.PondAndroidBridge.onLoginStateChanged(true);
    }
  } catch {}
}

(function initLoginGate() {
  const gate = document.getElementById('pondLoginGate');
  if (!gate) return;

  const params = new URLSearchParams(window.location.search);
  let savedSession = null;
  try {
    const raw = localStorage.getItem(AUTH_SESSION_KEY);
    if (raw) savedSession = JSON.parse(raw);
  } catch {
    savedSession = null;
  }

  // Allow direct unlock if session already saved, OR when jumping from a critical phone alarm
  if ((savedSession && savedSession.role) || params.get('emergency') === '1') {
    if (savedSession?.role) setPondRole(savedSession.role);
    hidePondLoginGate();
  } else {
    showPondLoginGate();
  }

  document.getElementById('loginPresetFarmer')?.addEventListener('click', () => fillLoginPreset('farmer'));
  document.getElementById('loginPresetTech')?.addEventListener('click', () => fillLoginPreset('technician'));
  document.getElementById('loginPresetAdmin')?.addEventListener('click', () => fillLoginPreset('admin'));

  document.getElementById('pondLoginForm')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const emailEl = document.getElementById('loginEmailInput');
    const passEl = document.getElementById('loginPasswordInput');
    const errEl = document.getElementById('loginErrorMsg');
    const btn = document.getElementById('loginSubmitBtn');

    if (errEl) errEl.textContent = '';
    if (btn) btn.disabled = true;
    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: (emailEl?.value || '').trim(),
          password: passEl?.value || '',
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        if (errEl) errEl.textContent = data.error || 'Invalid credentials.';
        return;
      }
      try {
        localStorage.setItem(AUTH_SESSION_KEY, JSON.stringify({
          username: data.username,
          role: data.role,
          display_name: data.display_name,
        }));
      } catch {
        // Ignore storage quota errors
      }
      setPondRole(data.role);
      await playAquaAuthTransition('login', `Welcome, ${data.display_name} • Syncing live pond…`);
      hidePondLoginGate();
      if (typeof loadR4AuditLogs === 'function') loadR4AuditLogs();
      showPondNotification('Signed In', `Welcome, ${data.display_name} (${data.role.toUpperCase()})`, 'info');
      const isEmbed = new URLSearchParams(window.location.search).get('embed') === 'android';
      if (!isEmbed && !localStorage.getItem('pondproof_onboarding_done') && window.R5I18n) {
        window.R5I18n.openOnboardingTour(true);
      }
    } catch {
      if (errEl) errEl.textContent = 'Cannot reach PondProof server. Verify server is running.';
    } finally {
      if (btn) btn.disabled = false;
    }
  });
})();

// ================= R4: SECURITY, RBAC (403), RATE LIMIT (429) & ADMIN AUDIT LOG =================
function renderR4SecurityView(state) {
  const sec = state?.r4_security;
  if (!sec) return;
  const user = sec.current_user;
  const role = user?.role || activePondRole || 'farmer';

  const badgeEl = document.getElementById('r4CurrentRoleBadge');
  const labelEl = document.getElementById('r4UserLabel');
  if (badgeEl) badgeEl.textContent = `ROLE: ${String(role).toUpperCase()}`;
  if (labelEl) {
    labelEl.textContent = user ? `Signed in: ${user.display_name} (${user.username})` : 'Not authenticated (cookie missing)';
  }

  const perms = (sec.role_permissions && sec.role_permissions[role]) || {};
  const canUl = document.getElementById('r4PermCanList');
  const cannotUl = document.getElementById('r4PermCannotList');
  if (canUl) {
    canUl.innerHTML = (perms.can || []).map(x => `<li>${escapeHtml(x)}</li>`).join('') || '<li>Read dashboard</li>';
  }
  if (cannotUl) {
    const blocked = perms.cannot || [];
    cannotUl.innerHTML = blocked.length
      ? blocked.map(x => `<li>${escapeHtml(x)}</li>`).join('')
      : '<li>None — Admin has full farm governance permissions.</li>';
  }
}

async function runR4ProbeCall(url, method, bodyObj, targetBoxId) {
  const box = document.getElementById(targetBoxId || 'r4RbacTestResult');
  if (box) box.textContent = `Sending ${method} ${url}...`;
  try {
    const res = await fetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: method === 'POST' ? JSON.stringify(bodyObj || {}) : undefined,
    });
    const text = await res.text();
    let parsed = {};
    try { parsed = JSON.parse(text); } catch { parsed = { raw: text }; }
    const tag = res.status === 200 ? '200 OK (ALLOWED)' : (res.status === 403 ? '403 FORBIDDEN (BLOCKED)' : `${res.status}`);
    if (box) {
      box.textContent = `[HTTP ${tag}] ${method} ${url}\n${JSON.stringify({ ok: parsed.ok, error: parsed.error || parsed.message || 'Success', current_role: parsed.current_role }, null, 2)}`;
    }
    if (typeof loadR4AuditLogs === 'function') loadR4AuditLogs();
  } catch (err) {
    if (box) box.textContent = `Network error: ${err}`;
  }
}

async function loadR4AuditLogs() {
  const banner = document.getElementById('r4AuditStatusBanner');
  const tbody = document.getElementById('r4AuditTableBody');
  if (!banner || !tbody) return;
  try {
    const res = await fetch('/api/r4/audit-log?limit=35');
    const data = await res.json();
    if (!res.ok || !data.ok) {
      banner.className = 'r4-audit-banner is-denied';
      banner.textContent = `🔒 HTTP ${res.status}: ${data.error || 'Admin role required to inspect the farm security audit trail.'}`;
      tbody.innerHTML = '<tr><td colspan="7" class="text-center text-danger fw-semibold py-3">Access Denied — Sign in as Admin (admin@pondproof.ai / admin123) to view audit entries.</td></tr>';
      return;
    }
    const logs = Array.isArray(data.logs) ? data.logs : [];
    banner.className = 'r4-audit-banner';
    banner.textContent = `✅ Admin Verified — Showing ${logs.length} audit log entries (Passwords stored as salted PBKDF2-SHA256).`;
    tbody.innerHTML = logs.map(row => {
      const codeClass = row.status_code >= 400 ? 'bg-danger' : 'bg-success';
      return `
        <tr>
          <td>${escapeHtml(String(row.timestamp || '').slice(0, 19).replace('T', ' '))}</td>
          <td><strong>${escapeHtml(row.username)}</strong></td>
          <td><span class="badge bg-secondary">${escapeHtml(row.role)}</span></td>
          <td><code>${escapeHtml(row.action)}</code></td>
          <td>${escapeHtml(row.endpoint)}</td>
          <td><span class="badge ${codeClass}">${escapeHtml(String(row.status_code))}</span></td>
          <td>${escapeHtml(row.detail)}</td>
        </tr>`;
    }).join('');
  } catch (err) {
    banner.className = 'r4-audit-banner is-denied';
    banner.textContent = `Failed to load audit log: ${err}`;
  }
}

document.getElementById('r4SwitchRoleBtn')?.addEventListener('click', () => showPondLoginGate());
document.getElementById('r4TestTechCapBtn')?.addEventListener('click', () => {
  runR4ProbeCall('/api/requirements/r2/inject', 'POST', { event_type: 'reset' }, 'r4RbacTestResult');
});
document.getElementById('r4TestAdminCapBtn')?.addEventListener('click', () => {
  runR4ProbeCall('/api/thresholds', 'POST', { thresholds: { do_min: 5.0 } }, 'r4RbacTestResult');
});
document.getElementById('r4ValidationTestBtn')?.addEventListener('click', () => {
  runR4ProbeCall('/api/telemetry', 'POST', { do_mg_l: 'invalid_text', temp_c: 999 }, 'r4RbacTestResult');
});
document.getElementById('r4RefreshAuditBtn')?.addEventListener('click', loadR4AuditLogs);
document.getElementById('r4ResetRateBtn')?.addEventListener('click', () => {
  runR4ProbeCall('/api/r4/rate-limit-reset', 'POST', {}, 'r4BurstResult');
});
document.getElementById('r4BurstTestBtn')?.addEventListener('click', async () => {
  const box = document.getElementById('r4BurstResult');
  if (!box) return;
  box.textContent = 'Sending 8 rapid requests to /api/r4/rate-limit-probe...\n';
  for (let i = 1; i <= 8; i++) {
    try {
      const res = await fetch('/api/r4/rate-limit-probe', { method: 'POST' });
      const data = await res.json();
      box.textContent += `#${i}: HTTP ${res.status} — ${data.message || data.error}\n`;
    } catch (err) {
      box.textContent += `#${i}: Error ${err}\n`;
    }
  }
  loadR4AuditLogs();
});
document.querySelector('.nav-item-btn[data-nav="R4-Security"]')?.addEventListener('click', () => {
  if (lastBackendState) renderR4SecurityView(lastBackendState);
  loadR4AuditLogs();
});
