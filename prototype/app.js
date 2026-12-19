(function () {
  'use strict';

  function refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === 'function') {
      window.lucide.createIcons();
    }
  }

  refreshIcons();

  // ================= LIVE CLOCK =================
  function updateClock() {
    const now = new Date();
    const datePart = now.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
    const timePart = now.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', hour12: true });
    const el = document.getElementById('liveDateTime');
    if (el) el.textContent = `${datePart} • ${timePart}`;
  }
  updateClock();
  setInterval(updateClock, 15000);

  // ================= THRESHOLDS & DEMO CONFIG =================
  const DEFAULT_THRESHOLDS = {
    tempMax: 32.0,
    turbMax: 25.0,
    doMin: 5.0,
    tdsMax: 1500,
    liveSim: true
  };

  let thresholds = { ...DEFAULT_THRESHOLDS };

  // ================= SYNTHETIC POND PROFILES =================
  const POND_PROFILES = {
    pondA: {
      id: 'pondA',
      name: 'Pond A',
      speciesLabel: 'Pond A (Tilapia & Carp)',
      aeratorLabel: 'Aerators Active • Pond A',
      uptime: '99.8%',
      base: { temp: 28.5, ph: 7.2, tds: 920, turb: 12.8, do: 6.8 },
      min24h: { temp: 26.8, ph: 7.0, tds: 895, turb: 11.4, do: 6.1 },
      max24h: { temp: 29.4, ph: 7.4, tds: 940, turb: 14.1, do: 7.4 },
      trends: { temp: '↑ +0.2', ph: '↑ +0.1', tds: '↑ +10', turb: '↓ -0.3', do: '↑ +0.2' },
      series: {
        '1h': {
          labels: ['6:10 PM', '6:20 PM', '6:30 PM', '6:40 PM', '6:50 PM', '7:00 PM', '7:10 PM'],
          temp: [28.2, 28.3, 28.4, 28.4, 28.5, 28.5, 28.5],
          ph: [7.1, 7.1, 7.2, 7.1, 7.2, 7.2, 7.2],
          tds: [910, 912, 908, 915, 918, 919, 920],
          turb: [13.1, 13.0, 12.9, 13.0, 12.8, 12.9, 12.8],
          do: [6.5, 6.6, 6.6, 6.7, 6.7, 6.8, 6.8]
        },
        '6h': {
          labels: ['1 PM', '2 PM', '3 PM', '4 PM', '5 PM', '6 PM', '7 PM'],
          temp: [29.4, 29.1, 29.3, 28.9, 29.2, 28.8, 28.5],
          ph: [7.1, 7.1, 7.1, 7.2, 7.1, 7.2, 7.2],
          tds: [905, 912, 908, 910, 924, 918, 920],
          turb: [13.6, 13.2, 12.9, 12.4, 13.1, 13.0, 12.8],
          do: [6.2, 6.3, 6.4, 6.5, 6.6, 6.7, 6.8]
        },
        '24h': {
          labels: ['12 AM', '4 AM', '8 AM', '12 PM', '4 PM', '6 PM', '7 PM'],
          temp: [26.8, 26.5, 27.4, 29.2, 29.4, 28.9, 28.5],
          ph: [7.0, 7.0, 7.1, 7.2, 7.2, 7.2, 7.2],
          tds: [895, 898, 905, 915, 922, 919, 920],
          turb: [11.4, 11.8, 12.1, 13.6, 13.2, 12.9, 12.8],
          do: [6.1, 6.0, 6.4, 6.9, 7.1, 6.9, 6.8]
        },
        '7d': {
          labels: ['Day 1', 'Day 2', 'Day 3', 'Day 4', 'Day 5', 'Day 6', 'Today'],
          temp: [27.9, 28.2, 28.6, 28.1, 28.4, 28.7, 28.5],
          ph: [7.1, 7.1, 7.1, 7.2, 7.2, 7.2, 7.2],
          tds: [880, 895, 905, 910, 902, 916, 920],
          turb: [14.1, 13.5, 13.2, 12.9, 13.1, 12.7, 12.8],
          do: [6.4, 6.5, 6.6, 6.7, 6.6, 6.7, 6.8]
        }
      },
      alerts: [
        {
          title: 'Turbidity Spike Detected (Resolved)',
          desc: 'Turbidity briefly reached 25.8 NTU after afternoon feeding and settled back to 12.8 NTU.',
          time: 'Today • 02:15 PM',
          level: 'warning',
          badge: 'Resolved'
        },
        {
          title: 'Sensor Node #01 Synced',
          desc: 'Solar telemetry buoy completed routine daily calibration across all 5 water probes.',
          time: 'Today • 09:42 AM',
          level: 'info',
          badge: 'Info'
        }
      ]
    },
    pondB: {
      id: 'pondB',
      name: 'Pond B',
      speciesLabel: 'Pond B (Grow-Out Carp)',
      aeratorLabel: 'Aerators High • Pond B',
      uptime: '99.5%',
      base: { temp: 31.2, ph: 7.6, tds: 1340, turb: 28.4, do: 5.4 },
      min24h: { temp: 29.1, ph: 7.3, tds: 1260, turb: 21.5, do: 5.0 },
      max24h: { temp: 31.9, ph: 7.8, tds: 1380, turb: 29.2, do: 6.2 },
      trends: { temp: '↑ +0.9', ph: '↑ +0.2', tds: '↑ +45', turb: '↑ +4.2', do: '↓ -0.4' },
      series: {
        '1h': {
          labels: ['6:10 PM', '6:20 PM', '6:30 PM', '6:40 PM', '6:50 PM', '7:00 PM', '7:10 PM'],
          temp: [30.6, 30.8, 30.9, 31.0, 31.1, 31.2, 31.2],
          ph: [7.4, 7.4, 7.5, 7.5, 7.6, 7.6, 7.6],
          tds: [1305, 1312, 1320, 1328, 1332, 1338, 1340],
          turb: [24.2, 25.1, 26.0, 26.8, 27.5, 28.1, 28.4],
          do: [5.8, 5.7, 5.7, 5.6, 5.5, 5.4, 5.4]
        },
        '6h': {
          labels: ['1 PM', '2 PM', '3 PM', '4 PM', '5 PM', '6 PM', '7 PM'],
          temp: [30.1, 30.4, 30.8, 31.0, 31.4, 31.3, 31.2],
          ph: [7.3, 7.4, 7.4, 7.5, 7.5, 7.6, 7.6],
          tds: [1280, 1295, 1305, 1318, 1325, 1335, 1340],
          turb: [21.5, 22.8, 24.0, 25.6, 26.9, 27.8, 28.4],
          do: [6.0, 5.9, 5.8, 5.7, 5.6, 5.5, 5.4]
        },
        '24h': {
          labels: ['12 AM', '4 AM', '8 AM', '12 PM', '4 PM', '6 PM', '7 PM'],
          temp: [29.1, 29.0, 29.8, 30.9, 31.8, 31.4, 31.2],
          ph: [7.3, 7.3, 7.4, 7.5, 7.7, 7.6, 7.6],
          tds: [1260, 1270, 1290, 1310, 1350, 1342, 1340],
          turb: [21.8, 22.1, 23.4, 24.9, 27.2, 28.0, 28.4],
          do: [5.5, 5.2, 5.6, 6.1, 5.9, 5.5, 5.4]
        },
        '7d': {
          labels: ['Day 1', 'Day 2', 'Day 3', 'Day 4', 'Day 5', 'Day 6', 'Today'],
          temp: [29.4, 29.8, 30.2, 30.5, 30.8, 31.0, 31.2],
          ph: [7.3, 7.4, 7.4, 7.5, 7.5, 7.6, 7.6],
          tds: [1210, 1240, 1265, 1290, 1310, 1325, 1340],
          turb: [19.2, 20.8, 22.1, 24.0, 25.5, 27.1, 28.4],
          do: [6.3, 6.1, 6.0, 5.8, 5.7, 5.5, 5.4]
        }
      },
      alerts: [
        {
          title: 'High Turbidity Warning (28.4 NTU)',
          desc: 'Suspended sediment and feed residue pushed turbidity past the 25.0 NTU threshold.',
          time: 'Just now',
          level: 'warning',
          badge: 'Warning'
        },
        {
          title: 'Temperature Approaching Upper Limit',
          desc: 'Afternoon water temperature climbed to 31.8 °C; monitor dissolved oxygen closely.',
          time: 'Today • 04:10 PM',
          level: 'info',
          badge: 'Advisory'
        }
      ]
    },
    pondC: {
      id: 'pondC',
      name: 'Pond C',
      speciesLabel: 'Pond C (High-Density Tilapia)',
      aeratorLabel: 'Emergency Boost • Pond C',
      uptime: '99.1%',
      base: { temp: 32.6, ph: 6.4, tds: 1460, turb: 23.5, do: 4.1 },
      min24h: { temp: 30.4, ph: 6.3, tds: 1390, turb: 19.2, do: 3.9 },
      max24h: { temp: 33.1, ph: 6.8, tds: 1485, turb: 24.8, do: 5.3 },
      trends: { temp: '↑ +1.4', ph: '↓ -0.3', tds: '↑ +35', turb: '↑ +2.1', do: '↓ -1.1' },
      series: {
        '1h': {
          labels: ['6:10 PM', '6:20 PM', '6:30 PM', '6:40 PM', '6:50 PM', '7:00 PM', '7:10 PM'],
          temp: [31.9, 32.1, 32.2, 32.4, 32.5, 32.6, 32.6],
          ph: [6.7, 6.6, 6.6, 6.5, 6.5, 6.4, 6.4],
          tds: [1425, 1432, 1440, 1445, 1452, 1458, 1460],
          turb: [21.8, 22.1, 22.5, 22.9, 23.1, 23.3, 23.5],
          do: [4.9, 4.7, 4.5, 4.4, 4.3, 4.2, 4.1]
        },
        '6h': {
          labels: ['1 PM', '2 PM', '3 PM', '4 PM', '5 PM', '6 PM', '7 PM'],
          temp: [31.4, 31.8, 32.2, 32.8, 33.0, 32.8, 32.6],
          ph: [6.8, 6.7, 6.7, 6.6, 6.5, 6.5, 6.4],
          tds: [1400, 1412, 1420, 1435, 1448, 1454, 1460],
          turb: [19.8, 20.5, 21.2, 22.0, 22.6, 23.1, 23.5],
          do: [5.3, 5.1, 4.9, 4.6, 4.4, 4.2, 4.1]
        },
        '24h': {
          labels: ['12 AM', '4 AM', '8 AM', '12 PM', '4 PM', '6 PM', '7 PM'],
          temp: [30.4, 30.2, 31.0, 32.1, 33.1, 32.8, 32.6],
          ph: [6.8, 6.7, 6.7, 6.6, 6.5, 6.4, 6.4],
          tds: [1390, 1405, 1418, 1435, 1470, 1465, 1460],
          turb: [19.2, 19.6, 20.4, 21.8, 24.1, 23.8, 23.5],
          do: [4.8, 4.3, 4.6, 5.2, 4.7, 4.3, 4.1]
        },
        '7d': {
          labels: ['Day 1', 'Day 2', 'Day 3', 'Day 4', 'Day 5', 'Day 6', 'Today'],
          temp: [30.2, 30.8, 31.3, 31.7, 32.1, 32.4, 32.6],
          ph: [6.9, 6.8, 6.8, 6.7, 6.6, 6.5, 6.4],
          tds: [1340, 1365, 1380, 1405, 1425, 1445, 1460],
          turb: [17.5, 18.9, 19.6, 20.8, 21.9, 22.7, 23.5],
          do: [5.7, 5.5, 5.2, 4.9, 4.6, 4.3, 4.1]
        }
      },
      alerts: [
        {
          title: 'Critical Low Dissolved Oxygen (4.1 mg/L)',
          desc: 'Dissolved O₂ dropped below the 5.0 mg/L safe floor. Activate backup aerators immediately.',
          time: 'Just now',
          level: 'danger',
          badge: 'Critical'
        },
        {
          title: 'High Water Temperature (32.6 °C)',
          desc: 'Elevated pond temperature is accelerating oxygen depletion and lowering gas solubility.',
          time: '12 mins ago',
          level: 'warning',
          badge: 'Warning'
        }
      ]
    }
  };

  let activePondKey = 'pondA';
  let currentRange = '6h';
  let liveReading = { ...POND_PROFILES.pondA.base };
  let alertsAcknowledged = false;

  // ================= NAVIGATION & DRAWER =================
  const sidebar = document.getElementById('sidebar');
  const backdrop = document.getElementById('sidebarBackdrop');
  const mobileMenuBtn = document.getElementById('mobileMenuBtn');
  const farmerBtn = document.getElementById('farmerDropdownBtn');
  const farmerMenu = document.getElementById('farmerMenu');

  function toggleDrawer(open) {
    if (sidebar) sidebar.classList.toggle('open', open);
    if (backdrop) backdrop.classList.toggle('show', open);
  }

  if (mobileMenuBtn) mobileMenuBtn.addEventListener('click', () => toggleDrawer(true));
  if (backdrop) backdrop.addEventListener('click', () => toggleDrawer(false));

  function switchView(viewName) {
    document.querySelectorAll('.subview-section').forEach((sec) => sec.classList.remove('active'));
    const target = document.getElementById(`view-${viewName}`);
    if (target) target.classList.add('active');

    document.querySelectorAll('.nav-item-btn[data-view]').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.view === viewName);
    });

    if (viewName === 'analytics') {
      requestAnimationFrame(animateAllGauges);
    }

    toggleDrawer(false);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  document.querySelectorAll('.nav-item-btn[data-view]').forEach((btn) => {
    btn.addEventListener('click', () => switchView(btn.dataset.view));
  });

  document.querySelectorAll('[data-view-jump]').forEach((btn) => {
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
  function openLogoutModal() {
    logoutModalEl.style.display = 'flex';
  }
  function closeLogoutModal() {
    logoutModalEl.style.display = 'none';
  }
  document.getElementById('logoutNavBtn').addEventListener('click', openLogoutModal);
  document.getElementById('dropdownLogoutBtn').addEventListener('click', () => {
    farmerMenu.classList.remove('show');
    openLogoutModal();
  });
  document.getElementById('cancelLogoutBtn').addEventListener('click', closeLogoutModal);
  logoutModalEl.addEventListener('click', (e) => {
    if (e.target === logoutModalEl) closeLogoutModal();
  });
  document.getElementById('confirmLogoutBtn').addEventListener('click', () => {
    closeLogoutModal();
    switchView('dashboard');
  });

  // ================= CHART.JS SETUP =================
  const chartCanvas = document.getElementById('sensorTrendsChart');
  const ctx = chartCanvas.getContext('2d');

  function makeGradient(r, g, b) {
    const grad = ctx.createLinearGradient(0, 0, 0, 230);
    grad.addColorStop(0, `rgba(${r}, ${g}, ${b}, 0.16)`);
    grad.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0.0)`);
    return grad;
  }

  // Scale pH, TDS, and DO so all 5 curves fit neatly on a 0..36 axis while tooltips show true units.
  function scaleSeriesForChart(seriesPack) {
    return {
      labels: seriesPack.labels,
      temp: seriesPack.temp,
      phScaled: seriesPack.ph.map((v) => Number((v * 3.0).toFixed(2))),
      tdsScaled: seriesPack.tds.map((v) => Number((v / 65.0).toFixed(2))),
      turb: seriesPack.turb,
      doScaled: seriesPack.do.map((v) => Number((v * 3.2).toFixed(2))),
      raw: seriesPack
    };
  }

  let scaledChartPack = scaleSeriesForChart(POND_PROFILES[activePondKey].series[currentRange]);

  const trendsChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: scaledChartPack.labels,
      datasets: [
        {
          label: 'Temperature',
          data: scaledChartPack.temp,
          borderColor: '#EF4444',
          backgroundColor: makeGradient(239, 68, 68),
          borderWidth: 2.5,
          tension: 0.42,
          fill: true,
          pointRadius: 3,
          pointHoverRadius: 6,
          pointBackgroundColor: '#EF4444'
        },
        {
          label: 'pH',
          data: scaledChartPack.phScaled,
          borderColor: '#2563EB',
          backgroundColor: makeGradient(37, 99, 235),
          borderWidth: 2.5,
          tension: 0.42,
          fill: true,
          pointRadius: 3,
          pointHoverRadius: 6,
          pointBackgroundColor: '#2563EB'
        },
        {
          label: 'TDS',
          data: scaledChartPack.tdsScaled,
          borderColor: '#10B981',
          backgroundColor: makeGradient(16, 185, 129),
          borderWidth: 2.5,
          tension: 0.42,
          fill: true,
          pointRadius: 3,
          pointHoverRadius: 6,
          pointBackgroundColor: '#10B981'
        },
        {
          label: 'Turbidity',
          data: scaledChartPack.turb,
          borderColor: '#F59E0B',
          backgroundColor: makeGradient(245, 158, 11),
          borderWidth: 2.5,
          tension: 0.42,
          fill: true,
          pointRadius: 3,
          pointHoverRadius: 6,
          pointBackgroundColor: '#F59E0B'
        },
        {
          label: 'Dissolved O₂',
          data: scaledChartPack.doScaled,
          borderColor: '#059669',
          backgroundColor: makeGradient(5, 150, 105),
          borderWidth: 2.5,
          tension: 0.42,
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
            label: function (context) {
              const dsIndex = context.datasetIndex;
              const idx = context.dataIndex;
              const raw = scaledChartPack.raw;
              if (dsIndex === 0) return ` Temperature: ${raw.temp[idx]} °C`;
              if (dsIndex === 1) return ` pH Level: ${raw.ph[idx]}`;
              if (dsIndex === 2) return ` Salinity / TDS: ${raw.tds[idx]} ppm`;
              if (dsIndex === 3) return ` Turbidity: ${raw.turb[idx]} NTU`;
              if (dsIndex === 4) return ` Dissolved O₂: ${raw.do[idx]} mg/L`;
              return context.formattedValue;
            }
          }
        }
      },
      scales: {
        y: {
          min: 0,
          max: 36,
          ticks: {
            stepSize: 6,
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

  function updateChartData() {
    const profile = POND_PROFILES[activePondKey];
    scaledChartPack = scaleSeriesForChart(profile.series[currentRange]);
    trendsChart.data.labels = scaledChartPack.labels;
    trendsChart.data.datasets[0].data = scaledChartPack.temp;
    trendsChart.data.datasets[1].data = scaledChartPack.phScaled;
    trendsChart.data.datasets[2].data = scaledChartPack.tdsScaled;
    trendsChart.data.datasets[3].data = scaledChartPack.turb;
    trendsChart.data.datasets[4].data = scaledChartPack.doScaled;
    trendsChart.update();
  }

  document.querySelectorAll('.time-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.time-btn').forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
      currentRange = btn.dataset.range;
      updateChartData();
    });
  });

  function toggleDataset(index) {
    const meta = trendsChart.getDatasetMeta(index);
    meta.hidden = meta.hidden === null ? !trendsChart.data.datasets[index].hidden : null;
    const legendBtn = document.querySelector(`.legend-pill[data-ds="${index}"]`);
    if (legendBtn) legendBtn.classList.toggle('muted', Boolean(meta.hidden));
    trendsChart.update();
  }

  document.querySelectorAll('.legend-pill').forEach((btn) => {
    btn.addEventListener('click', () => toggleDataset(Number(btn.dataset.ds)));
  });

  document.querySelectorAll('.sensor-card[data-series]').forEach((card) => {
    card.addEventListener('click', () => toggleDataset(Number(card.dataset.series)));
  });

  // ================= STATUS EVALUATION & RENDERING =================
  function evaluateReading(r) {
    const issues = [];
    if (r.do < thresholds.doMin) {
      issues.push({ level: 'critical', param: 'Dissolved O₂', msg: `Dissolved O₂ (${r.do.toFixed(1)} mg/L) is below ${thresholds.doMin.toFixed(1)} mg/L.` });
    }
    if (r.temp > thresholds.tempMax) {
      issues.push({ level: 'warning', param: 'Temperature', msg: `Water temperature (${r.temp.toFixed(1)} °C) exceeds ${thresholds.tempMax.toFixed(1)} °C.` });
    }
    if (r.turb > thresholds.turbMax) {
      issues.push({ level: 'warning', param: 'Turbidity', msg: `Turbidity (${r.turb.toFixed(1)} NTU) exceeds ${thresholds.turbMax.toFixed(1)} NTU limit.` });
    }
    if (r.tds > thresholds.tdsMax) {
      issues.push({ level: 'warning', param: 'Salinity / TDS', msg: `TDS (${Math.round(r.tds)} ppm) exceeds ${thresholds.tdsMax} ppm limit.` });
    }
    if (r.ph < 6.5 || r.ph > 8.5) {
      issues.push({ level: 'warning', param: 'pH Level', msg: `pH (${r.ph.toFixed(1)}) is outside the 6.5 – 8.5 ideal band.` });
    }

    const hasCritical = issues.some((i) => i.level === 'critical');
    const severity = hasCritical ? 'critical' : issues.length > 0 ? 'warning' : 'healthy';
    return { severity, issues };
  }

  function renderSuggestions(evalResult, r) {
    const iconWrap = document.getElementById('aiStatusIcon');
    const titleEl = document.getElementById('aiStatusTitle');
    const descEl = document.getElementById('aiStatusDesc');
    const listEl = document.getElementById('proTipsList');

    let tips = [];
    if (evalResult.severity === 'critical') {
      iconWrap.className = 'tip-check-icon ai-main-icon tip-crit-icon';
      iconWrap.innerHTML = '<i data-lucide="alert-octagon" style="width:13px;height:13px;"></i>';
      titleEl.textContent = 'Immediate Aeration Needed!';
      descEl.textContent = evalResult.issues[0].msg;
      tips = [
        { icon: 'alert-octagon', cls: 'tip-crit-icon', text: 'Switch on backup paddlewheel aerators immediately to raise Dissolved O₂ above 5.0 mg/L.' },
        { icon: 'alert-triangle', cls: 'tip-warn-icon', text: 'Pause afternoon feeding until oxygen levels recover and surface temperatures cool.' },
        { icon: 'droplet', cls: 'tip-warn-icon', text: 'Perform a 15% cool freshwater exchange if thermal stress persists.' }
      ];
    } else if (evalResult.severity === 'warning') {
      iconWrap.className = 'tip-check-icon ai-main-icon tip-warn-icon';
      iconWrap.innerHTML = '<i data-lucide="alert-triangle" style="width:13px;height:13px;"></i>';
      titleEl.textContent = 'Action Recommended!';
      descEl.textContent = evalResult.issues[0].msg;
      tips = [
        { icon: 'alert-triangle', cls: 'tip-warn-icon', text: 'Reduce feeding ration by 20% today to limit organic waste and suspended solids.' },
        { icon: 'wind', cls: 'tip-warn-icon', text: 'Run paddlewheel aerators continuously for 2 hours to improve circulation.' },
        { icon: 'check', cls: '', text: `Current Dissolved O₂ (${r.do.toFixed(1)} mg/L) remains above critical danger level.` }
      ];
    } else {
      iconWrap.className = 'tip-check-icon ai-main-icon';
      iconWrap.innerHTML = '<i data-lucide="check" style="width:13px;height:13px;"></i>';
      titleEl.textContent = 'All Parameters are Optimal!';
      descEl.textContent = 'Your pond water quality is balanced and stable. Continue regular monitoring and scheduled feeding.';
      tips = [
        { icon: 'check', cls: '', text: 'Maintain current paddlewheel aeration schedule during early morning hours.' },
        { icon: 'check', cls: '', text: `Dissolved O₂ (${r.do.toFixed(1)} mg/L) supports healthy fish metabolism and feed conversion.` },
        { icon: 'check', cls: '', text: 'Inspect turbidity sensor lens weekly to keep readings consistent.' }
      ];
    }

    listEl.innerHTML = tips
      .map(
        (t) => `
          <li class="pro-tip-item">
            <span class="tip-check-icon ${t.cls}"><i data-lucide="${t.icon}" style="width:11px;height:11px;"></i></span>
            <span>${t.text}</span>
          </li>`
      )
      .join('');
  }

  function renderBannerAndBottom(evalResult, profile, r) {
    const banner = document.getElementById('healthBanner');
    const shield = document.getElementById('healthShieldIcon');
    const bannerTitle = document.getElementById('healthBannerTitle');
    const bannerSub = document.getElementById('healthBannerSub');

    const alertBox = document.getElementById('recentAlertPreview');
    const alertIcon = document.getElementById('recentAlertIcon');
    const alertTitle = document.getElementById('recentAlertTitle');
    const alertSub = document.getElementById('recentAlertSub');

    const statFish = document.getElementById('statFish');
    const statQuality = document.getElementById('statQuality');
    const statUptime = document.getElementById('statUptime');

    banner.classList.remove('warning-state', 'critical-state');
    alertBox.classList.remove('alert-warn-box', 'alert-crit-box');
    alertIcon.classList.remove('warn-circle', 'crit-circle');

    if (evalResult.severity === 'critical') {
      banner.classList.add('critical-state');
      shield.innerHTML = '<i data-lucide="shield-alert" style="width:24px;height:24px;"></i>';
      bannerTitle.textContent = `Critical Alert: Low Dissolved O₂`;
      bannerSub.textContent = evalResult.issues[0].msg;

      alertBox.classList.add('alert-crit-box');
      alertIcon.classList.add('crit-circle');
      alertIcon.innerHTML = '<i data-lucide="alert-octagon" style="width:18px;height:18px;"></i>';
      alertTitle.textContent = `Low Dissolved O₂ (${r.do.toFixed(1)} mg/L)`;
      alertSub.textContent = `Detected on ${profile.name} • Immediate aeration advised.`;

      statFish.textContent = '72%';
      statQuality.textContent = 'Critical';
      statQuality.className = 'stat-value text-danger';
    } else if (evalResult.severity === 'warning') {
      banner.classList.add('warning-state');
      shield.innerHTML = '<i data-lucide="alert-triangle" style="width:24px;height:24px;"></i>';
      bannerTitle.textContent = `Attention Needed: ${evalResult.issues[0].param}`;
      bannerSub.textContent = evalResult.issues[0].msg;

      alertBox.classList.add('alert-warn-box');
      alertIcon.classList.add('warn-circle');
      alertIcon.innerHTML = '<i data-lucide="alert-triangle" style="width:18px;height:18px;"></i>';
      alertTitle.textContent = `${evalResult.issues[0].param} Warning`;
      alertSub.textContent = `Detected on ${profile.name} just now.`;

      statFish.textContent = '86%';
      statQuality.textContent = 'Moderate';
      statQuality.className = 'stat-value text-warning';
    } else {
      shield.innerHTML = '<i data-lucide="shield-check" style="width:24px;height:24px;"></i>';
      bannerTitle.textContent = 'Pond Conditions are Healthy';
      bannerSub.textContent = 'All 5 water quality parameters are within optimal range.';

      alertIcon.innerHTML = '<i data-lucide="check" style="width:18px;height:18px;"></i>';
      alertTitle.textContent = 'No alerts at the moment.';
      alertSub.textContent = `${profile.name} is in a healthy state.`;

      statFish.textContent = '98%';
      statQuality.textContent = 'Excellent';
      statQuality.className = 'stat-value excellent';
    }

    statUptime.textContent = profile.uptime;
  }

  function getParamStatus(param, val) {
    if (param === 'temp') {
      if (val > thresholds.tempMax) return { label: 'High', cls: 'alert' };
      if (val > thresholds.tempMax - 1.5 || val < 24) return { label: 'Watch', cls: 'watch' };
      return { label: 'Optimal', cls: 'optimal' };
    }
    if (param === 'ph') {
      if (val < 6.5 || val > 8.5) return { label: 'Out of Range', cls: 'alert' };
      if (val < 6.8 || val > 8.2) return { label: 'Watch', cls: 'watch' };
      return { label: 'Optimal', cls: 'optimal' };
    }
    if (param === 'tds') {
      if (val > thresholds.tdsMax) return { label: 'High', cls: 'alert' };
      if (val > thresholds.tdsMax - 180 || val < 500) return { label: 'Watch', cls: 'watch' };
      return { label: 'Optimal', cls: 'optimal' };
    }
    if (param === 'turb') {
      if (val > thresholds.turbMax) return { label: 'High', cls: 'alert' };
      if (val > thresholds.turbMax - 3) return { label: 'Watch', cls: 'watch' };
      return { label: 'Optimal', cls: 'optimal' };
    }
    if (param === 'do') {
      if (val < thresholds.doMin) return { label: 'Critical', cls: 'alert' };
      if (val < thresholds.doMin + 0.6) return { label: 'Watch', cls: 'watch' };
      return { label: 'Optimal', cls: 'optimal' };
    }
    return { label: 'Optimal', cls: 'optimal' };
  }

  function setGaugeVisual(key, valueText, pct, status) {
    const valEl = document.getElementById(`gaugeVal${key}`);
    const badgeEl = document.getElementById(`gaugeBadge${key}`);
    const card = badgeEl ? badgeEl.closest('.gauge-card') : null;
    if (valEl) valEl.textContent = valueText;

    if (badgeEl) {
      badgeEl.className = 'optimal-badge';
      if (status.cls === 'watch') badgeEl.classList.add('badge-watch');
      if (status.cls === 'alert') badgeEl.classList.add('badge-alert');
      badgeEl.innerHTML = `<span class="dot"></span> ${status.label}`;
    }

    if (card) {
      const clamped = Math.max(0.05, Math.min(0.95, pct));
      const arc = card.querySelector('.arc-fill');
      const needle = card.querySelector('.arc-needle');
      if (arc) arc.dataset.pct = String(clamped);
      if (needle) needle.dataset.pct = String(clamped);
    }
  }

  function animateAllGauges() {
    const totalLength = 188.5;
    document.querySelectorAll('#view-analytics .arc-fill').forEach((arc) => {
      const pct = parseFloat(arc.dataset.pct || '0.5');
      arc.style.strokeDashoffset = (totalLength * (1 - pct)).toFixed(1);
    });
    document.querySelectorAll('#view-analytics .arc-needle').forEach((needle) => {
      const pct = parseFloat(needle.dataset.pct || '0.5');
      const deg = -90 + pct * 180;
      needle.setAttribute('transform', `rotate(${deg.toFixed(1)} 80 80)`);
    });
  }

  function renderAnalytics(profile, r) {
    document.getElementById('analyticsSubtitle').textContent =
      `Multi-parameter statistical breakdown for ${profile.name} (Synthetic Demonstration Dataset).`;

    const tempSt = getParamStatus('temp', r.temp);
    const phSt = getParamStatus('ph', r.ph);
    const tdsSt = getParamStatus('tds', r.tds);
    const turbSt = getParamStatus('turb', r.turb);
    const doSt = getParamStatus('do', r.do);

    setGaugeVisual('Temp', `${r.temp.toFixed(1)} °C`, (r.temp - 20) / 16, tempSt);
    setGaugeVisual('Ph', `${r.ph.toFixed(1)}`, (r.ph - 5.5) / 4.0, phSt);
    setGaugeVisual('Tds', `${Math.round(r.tds)} ppm`, (r.tds - 400) / 1400, tdsSt);
    setGaugeVisual('Turb', `${r.turb.toFixed(1)} NTU`, r.turb / 35, turbSt);
    setGaugeVisual('Do', `${r.do.toFixed(1)} mg/L`, (r.do - 2) / 8, doSt);

    if (document.getElementById('view-analytics').classList.contains('active')) {
      animateAllGauges();
    }

    const rows = [
      {
        name: 'Temperature',
        cur: `${r.temp.toFixed(1)} °C`,
        min: `${profile.min24h.temp.toFixed(1)} °C`,
        max: `${profile.max24h.temp.toFixed(1)} °C`,
        ideal: `24 – ${thresholds.tempMax.toFixed(0)} °C`,
        st: tempSt
      },
      {
        name: 'pH Level',
        cur: `${r.ph.toFixed(1)}`,
        min: `${profile.min24h.ph.toFixed(1)}`,
        max: `${profile.max24h.ph.toFixed(1)}`,
        ideal: '6.5 – 8.5',
        st: phSt
      },
      {
        name: 'Salinity / TDS',
        cur: `${Math.round(r.tds)} ppm`,
        min: `${profile.min24h.tds} ppm`,
        max: `${profile.max24h.tds} ppm`,
        ideal: `500 – ${thresholds.tdsMax} ppm`,
        st: tdsSt
      },
      {
        name: 'Turbidity',
        cur: `${r.turb.toFixed(1)} NTU`,
        min: `${profile.min24h.turb.toFixed(1)} NTU`,
        max: `${profile.max24h.turb.toFixed(1)} NTU`,
        ideal: `< ${thresholds.turbMax.toFixed(0)} NTU`,
        st: turbSt
      },
      {
        name: 'Dissolved O₂',
        cur: `${r.do.toFixed(1)} mg/L`,
        min: `${profile.min24h.do.toFixed(1)} mg/L`,
        max: `${profile.max24h.do.toFixed(1)} mg/L`,
        ideal: `${thresholds.doMin.toFixed(1)} – 9.0 mg/L`,
        st: doSt
      }
    ];

    const tbody = document.getElementById('analyticsTableBody');
    tbody.innerHTML = rows
      .map((row) => {
        const pillCls = row.st.cls === 'alert' ? 'pill-alert' : row.st.cls === 'watch' ? 'pill-watch' : '';
        return `
          <tr>
            <td class="fw-semibold">${row.name}</td>
            <td>${row.cur}</td>
            <td>${row.min}</td>
            <td>${row.max}</td>
            <td>${row.ideal}</td>
            <td><span class="table-pill ${pillCls}">${row.st.label}</span></td>
          </tr>`;
      })
      .join('');
  }

  function renderAlertsList(profile) {
    const container = document.getElementById('alertsListContainer');
    const badge = document.getElementById('sidebarAlertBadge');

    container.innerHTML = profile.alerts
      .map((a) => {
        const boxCls =
          a.level === 'danger'
            ? 'bg-danger-subtle bg-opacity-25 border-danger-subtle'
            : a.level === 'warning'
            ? 'bg-warning-subtle bg-opacity-25'
            : 'bg-info-subtle bg-opacity-25';
        const pillCls =
          a.level === 'danger'
            ? 'bg-danger text-white'
            : a.level === 'warning'
            ? 'bg-warning text-dark'
            : 'bg-info text-dark';

        return `
          <div class="p-3 rounded-3 border ${boxCls} d-flex justify-content-between align-items-start gap-3">
            <div>
              <div class="fw-bold text-dark">${a.title}</div>
              <div class="small text-secondary">${a.desc}</div>
              <div class="small text-muted mt-1">${a.time}</div>
            </div>
            <span class="badge ${pillCls} rounded-pill">${a.badge}</span>
          </div>`;
      })
      .join('');

    if (badge) {
      if (alertsAcknowledged) {
        badge.style.display = 'none';
      } else {
        badge.style.display = 'inline-flex';
        badge.textContent = String(profile.alerts.length);
      }
    }
  }

  function renderAllUI() {
    const profile = POND_PROFILES[activePondKey];
    const r = liveReading;

    document.getElementById('activePondLabel').textContent = profile.name;
    document.getElementById('aeratorPhotoStatus').textContent = profile.aeratorLabel;
    document.getElementById('profileActivePond').textContent = profile.speciesLabel;

    // 5 Sensor cards
    document.getElementById('valTemp').textContent = r.temp.toFixed(1);
    document.getElementById('trendTemp').textContent = profile.trends.temp;
    document.getElementById('rangeTemp').textContent = `Ideal Range: 24 – ${thresholds.tempMax.toFixed(0)} °C`;

    document.getElementById('valPh').textContent = r.ph.toFixed(1);
    document.getElementById('trendPh').textContent = profile.trends.ph;

    document.getElementById('valTds').textContent = Math.round(r.tds);
    document.getElementById('trendTds').textContent = profile.trends.tds;
    document.getElementById('rangeTds').textContent = `Ideal Range: 500 – ${thresholds.tdsMax} ppm`;

    document.getElementById('valTurb').textContent = r.turb.toFixed(1);
    document.getElementById('trendTurb').textContent = profile.trends.turb;
    document.getElementById('rangeTurb').textContent = `Ideal Range: < ${thresholds.turbMax.toFixed(0)} NTU`;

    document.getElementById('valDo').textContent = r.do.toFixed(1);
    document.getElementById('trendDo').textContent = profile.trends.do;
    document.getElementById('rangeDo').textContent = `Ideal Range: ${thresholds.doMin.toFixed(1)} – 9.0 mg/L`;

    const evalResult = evaluateReading(r);
    renderBannerAndBottom(evalResult, profile, r);
    renderSuggestions(evalResult, r);
    renderAnalytics(profile, r);
    renderAlertsList(profile);
    refreshIcons();
  }

  function switchPondProfile(key) {
    if (!POND_PROFILES[key]) return;
    activePondKey = key;
    alertsAcknowledged = false;
    liveReading = { ...POND_PROFILES[key].base };
    updateChartData();
    renderAllUI();
    farmerMenu.classList.remove('show');
    farmerBtn.setAttribute('aria-expanded', 'false');
  }

  document.querySelectorAll('.farmer-menu-item[data-pond]').forEach((btn) => {
    btn.addEventListener('click', () => switchPondProfile(btn.dataset.pond));
  });

  // ================= LIVE SYNTHETIC AUTO-TICK =================
  function jitterAround(baseVal, span, decimals) {
    const delta = (Math.random() - 0.5) * 2 * span;
    return Number((baseVal + delta).toFixed(decimals));
  }

  setInterval(() => {
    if (!thresholds.liveSim) return;
    const base = POND_PROFILES[activePondKey].base;
    liveReading = {
      temp: jitterAround(base.temp, 0.2, 1),
      ph: jitterAround(base.ph, 0.08, 1),
      tds: Math.round(jitterAround(base.tds, 8, 0)),
      turb: jitterAround(base.turb, 0.3, 1),
      do: jitterAround(base.do, 0.12, 1)
    };
    renderAllUI();
  }, 4000);

  // ================= ALERTS, SETTINGS & CSV EXPORT =================
  document.getElementById('ackAllAlertsBtn').addEventListener('click', () => {
    alertsAcknowledged = true;
    document.getElementById('sidebarAlertBadge').style.display = 'none';
  });

  function updateStreamPill() {
    const pill = document.getElementById('streamStatusPill');
    const txt = document.getElementById('streamStatusText');
    if (thresholds.liveSim) {
      pill.classList.remove('paused');
      txt.textContent = 'Live Demo';
    } else {
      pill.classList.add('paused');
      txt.textContent = 'Demo Paused';
    }
  }

  document.getElementById('settingsForm').addEventListener('submit', (e) => {
    e.preventDefault();
    thresholds.tempMax = parseFloat(document.getElementById('cfgTempMax').value) || DEFAULT_THRESHOLDS.tempMax;
    thresholds.turbMax = parseFloat(document.getElementById('cfgTurbMax').value) || DEFAULT_THRESHOLDS.turbMax;
    thresholds.doMin = parseFloat(document.getElementById('cfgDoMin').value) || DEFAULT_THRESHOLDS.doMin;
    thresholds.tdsMax = parseFloat(document.getElementById('cfgTdsMax').value) || DEFAULT_THRESHOLDS.tdsMax;
    thresholds.liveSim = document.getElementById('cfgLiveSimToggle').checked;

    updateStreamPill();
    renderAllUI();

    const msg = document.getElementById('settingsSavedMsg');
    msg.classList.remove('d-none');
    setTimeout(() => msg.classList.add('d-none'), 2500);
  });

  document.getElementById('resetSettingsBtn').addEventListener('click', () => {
    thresholds = { ...DEFAULT_THRESHOLDS };
    document.getElementById('cfgTempMax').value = thresholds.tempMax.toFixed(1);
    document.getElementById('cfgTurbMax').value = thresholds.turbMax.toFixed(1);
    document.getElementById('cfgDoMin').value = thresholds.doMin.toFixed(1);
    document.getElementById('cfgTdsMax').value = thresholds.tdsMax;
    document.getElementById('cfgLiveSimToggle').checked = thresholds.liveSim;
    updateStreamPill();
    renderAllUI();
  });

  document.getElementById('exportCsvBtn').addEventListener('click', () => {
    const profile = POND_PROFILES[activePondKey];
    const r = liveReading;
    const csv = [
      'Pond,Parameter,Value,Unit,Status',
      `${profile.name},Temperature,${r.temp.toFixed(1)},C,${getParamStatus('temp', r.temp).label}`,
      `${profile.name},pH Level,${r.ph.toFixed(1)},pH,${getParamStatus('ph', r.ph).label}`,
      `${profile.name},Salinity/TDS,${Math.round(r.tds)},ppm,${getParamStatus('tds', r.tds).label}`,
      `${profile.name},Turbidity,${r.turb.toFixed(1)},NTU,${getParamStatus('turb', r.turb).label}`,
      `${profile.name},Dissolved Oxygen,${r.do.toFixed(1)},mg/L,${getParamStatus('do', r.do).label}`
    ].join('\n');

    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `pondproof_${profile.id}_synthetic_snapshot.csv`;
    a.click();
    URL.revokeObjectURL(url);
  });

  // Initial render
  renderAllUI();
})();
