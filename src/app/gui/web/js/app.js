/**
 * University Wi-Fi Connectivity Manager - Frontend Application Logic
 * Communicates with the local REST API backend.
 */

let currentRun = null;
let selectedServiceId = "";
let selectedRunIds = [];

/**
 * Initialize application state by querying the backend /api/status endpoint.
 */
async function init() {
  try {
    const res = await fetch('/api/status');
    const data = await res.json();
    
    // Update proxy indicator and settings input fields
    const proxyIndicator = document.getElementById('proxyIndicator');
    if (proxyIndicator) {
      proxyIndicator.innerText = `Proxy: ${data.proxy_host}:${data.proxy_port}`;
    }

    const setHost = document.getElementById('setHost');
    if (setHost) setHost.value = data.proxy_host;

    const setPort = document.getElementById('setPort');
    if (setPort) setPort.value = data.proxy_port;

    // Update network mode indicators
    const isProxyOn = data.windows_proxy && data.windows_proxy.enabled;
    const netStatusEl = document.getElementById('webNetModeStatus');
    if (netStatusEl) {
      netStatusEl.innerHTML = isProxyOn
        ? `Windows Proxy is <b style="color: var(--primary);">ENABLED</b> (${data.windows_proxy.server}). Configured for <b>Campus Wi-Fi</b>.`
        : `Windows Proxy is <b style="color: var(--success-text);">DISABLED</b> (Direct Connection). Active for <b>Mobile Hotspot & Home Wi-Fi</b>.`;
    }

    const winProxyDesc = document.getElementById('winProxyDesc');
    if (winProxyDesc) {
      winProxyDesc.innerHTML = isProxyOn
        ? `Windows system proxy is <b style="color: var(--success-text);">ENABLED</b> pointing to <code>${data.windows_proxy.server}</code>.`
        : `Windows system proxy is <b style="color: var(--danger-text);">DISABLED</b> in Windows Settings (Direct internet active).`;
    }
  } catch (e) {
    console.error('Status initialization error:', e);
  }
}

/**
 * Select service chip for targeted diagnostics.
 */
function selectServiceChip(serviceId) {
  selectedServiceId = serviceId;
  document.querySelectorAll('.service-chip').forEach(chip => {
    if (chip.getAttribute('data-id') === serviceId) {
      chip.classList.add('active');
    } else {
      chip.classList.remove('active');
    }
  });

  const customRow = document.getElementById('customDomainRow');
  if (customRow) {
    customRow.style.display = (serviceId === 'CUSTOM') ? 'flex' : 'none';
  }

  const badge = document.getElementById('selectedServiceBadge');
  if (badge) {
    if (serviceId === '') {
      badge.style.display = 'none';
    } else {
      badge.style.display = 'inline-block';
      badge.innerText = serviceId === 'CUSTOM' ? 'Custom Target' : `Target: ${serviceId.toUpperCase()}`;
    }
  }
}

/**
 * Run diagnostic checks via backend POST /api/run-diagnostic
 */
async function runDiagnostic() {
  const runBtn = document.getElementById('runBtn');
  const progBar = document.getElementById('progressBar');
  const progFill = document.getElementById('progressFill');
  
  if (runBtn) {
    runBtn.disabled = true;
    runBtn.innerHTML = '<span>⏳</span> Probing Network Stack...';
  }
  if (progBar) progBar.style.display = 'block';
  if (progFill) progFill.style.width = '25%';

  const svcId = (selectedServiceId && selectedServiceId !== 'CUSTOM') ? selectedServiceId : null;
  const customInput = document.getElementById('customInput');
  const customTarget = (selectedServiceId === 'CUSTOM' && customInput) ? customInput.value.trim() : null;

  // Animate progress bar simulation
  const progInterval = setInterval(() => {
    if (progFill) {
      const current = parseInt(progFill.style.width) || 25;
      if (current < 85) progFill.style.width = (current + 15) + '%';
    }
  }, 400);

  try {
    const res = await fetch('/api/run-diagnostic', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ service_id: svcId, custom_target: customTarget })
    });
    const run = await res.json();
    clearInterval(progInterval);
    if (progFill) progFill.style.width = '100%';
    currentRun = run;
    displayRun(run);
  } catch (e) {
    clearInterval(progInterval);
    alert('Diagnostic run error: ' + e);
  } finally {
    setTimeout(() => {
      if (progBar) progBar.style.display = 'none';
      if (progFill) progFill.style.width = '0%';
    }, 400);
    if (runBtn) {
      runBtn.disabled = false;
      runBtn.innerHTML = '<span>▶</span> Run Diagnostic';
    }
  }
}

/**
 * Render diagnostic results on the dashboard with clear statuses and what it means explanations.
 */
function displayRun(run) {
  const normStatus = run.display_status || (run.overall_status === 'HEALTHY' ? 'Healthy' : (run.overall_status === 'DEGRADED' || run.overall_status === 'WARNING' ? 'Warning' : 'Failed'));
  const statusClass = normStatus.toUpperCase() === 'HEALTHY' ? 'HEALTHY' : (normStatus.toUpperCase() === 'WARNING' ? 'DEGRADED' : 'FAILED');

  // 1. Verdict Banner
  const banner = document.getElementById('verdictBanner');
  if (banner) {
    banner.className = 'verdict-banner ' + statusClass;
  }

  const verdictBadge = document.getElementById('verdictStatusBadge');
  if (verdictBadge) {
    verdictBadge.className = 'badge ' + (statusClass === 'HEALTHY' ? 'PASS' : (statusClass === 'DEGRADED' ? 'WARNING' : 'FAIL'));
    verdictBadge.innerText = normStatus.toUpperCase();
  }

  const titleEl = document.getElementById('verdictTitle');
  if (titleEl) {
    titleEl.innerText = `${run.classification_title || normStatus}`;
  }

  const descEl = document.getElementById('verdictDesc');
  if (descEl) {
    descEl.innerText = run.summary;
  }

  const timestampEl = document.getElementById('verdictTimestamp');
  if (timestampEl && run.started_at) {
    timestampEl.innerText = `Tested at: ${run.started_at.slice(0, 19).replace('T', ' ')}`;
  }

  // 2. What Failed & What It Means Callout
  const whatMeansBox = document.getElementById('whatMeansContainer');
  const whatMeansContent = document.getElementById('whatMeansContent');
  if (run.what_failed_and_means) {
    if (whatMeansContent) {
      whatMeansContent.innerHTML = run.what_failed_and_means
        .split('\n')
        .map(line => line.trim() ? `<div>${line}</div>` : '')
        .join('');
    }
    if (whatMeansBox) whatMeansBox.style.display = 'block';
  } else if (whatMeansBox) {
    whatMeansBox.style.display = 'none';
  }

  // 3. Individual Cards
  if (run.results) {
    let serviceCardHandled = false;

    run.results.forEach(r => {
      const cat = r.category;
      const card = document.getElementById('card-' + cat);
      const badge = document.getElementById('badge-' + cat);
      const detail = document.getElementById('detail-' + cat);
      const means = document.getElementById('means-' + cat);
      const step = document.getElementById('step-' + cat);

      if (cat === 'SERVICE' && card) {
        card.style.display = 'flex';
        serviceCardHandled = true;
        const titleSvc = document.getElementById('title-SERVICE');
        if (titleSvc) titleSvc.innerText = `🎯 Service: ${r.name}`;
      }

      if (badge) {
        if (run.classification === 'DIRECT_INTERNET_ACTIVE' && cat === 'PROXY') {
          badge.className = 'badge PASS';
          badge.innerText = 'NOT REQUIRED';
        } else {
          const bClass = r.status === 'PASS' ? 'PASS' : (r.status === 'WARNING' ? 'WARNING' : (r.status === 'SKIPPED' ? 'SKIPPED' : 'FAIL'));
          badge.className = 'badge ' + bClass;
          const displayLabel = r.display_status || (r.status === 'PASS' ? 'Healthy' : (r.status === 'WARNING' ? 'Warning' : 'Failed'));
          badge.innerText = r.latency_ms ? `${displayLabel.toUpperCase()} (${r.latency_ms}ms)` : displayLabel.toUpperCase();
        }
      }

      if (detail) {
        if (run.classification === 'DIRECT_INTERNET_ACTIVE' && cat === 'PROXY') {
          detail.innerText = `University proxy (${run.proxy_used}) is not needed on Mobile/Home Wi-Fi. Direct internet is active.`;
        } else {
          let detStr = r.detail;
          if (r.error_message && !detStr.includes(r.error_message)) {
            detStr += ` [Error: ${r.error_message}]`;
          }
          detail.innerText = detStr;
        }
      }

      if (means) {
        if (r.what_it_means) {
          means.style.display = 'block';
          means.innerHTML = `💡 <b>What this means:</b> ${r.what_it_means}`;
        } else {
          means.style.display = 'none';
        }
      }

      if (step) {
        if (r.troubleshooting_next_step && r.status !== 'PASS') {
          step.style.display = 'block';
          step.innerHTML = `👉 <b>Next step:</b> ${r.troubleshooting_next_step}`;
        } else {
          step.style.display = 'none';
        }
      }
    });

    if (!serviceCardHandled) {
      const svcCard = document.getElementById('card-SERVICE');
      if (svcCard) svcCard.style.display = 'none';
    }
  }

  // 4. Troubleshooting Steps
  const recsBox = document.getElementById('recsBox');
  const stepsList = document.getElementById('troubleshootingStepsList');
  const ticketSnippet = document.getElementById('ticketSnippet');
  const pdfDownloadLink = document.getElementById('pdfDownloadLink');

  const steps = run.troubleshooting_steps || run.recommendations || [];
  if (steps.length > 0) {
    if (stepsList) {
      stepsList.innerHTML = steps.map((s, idx) => `
        <div class="troubleshooting-step-item">
          <span class="step-number">${idx + 1}</span>
          <div class="step-text">${s}</div>
        </div>
      `).join('');
    }
    if (ticketSnippet) ticketSnippet.innerText = run.it_ticket_snippet;
    if (pdfDownloadLink) pdfDownloadLink.href = `/api/report/pdf?run_id=${run.run_id}`;
    if (recsBox) recsBox.style.display = 'block';
  } else if (recsBox) {
    recsBox.style.display = 'none';
  }
}

/**
 * Copy the IT Support Ticket to clipboard.
 */
function copyTicket() {
  if (currentRun && currentRun.it_ticket_snippet) {
    navigator.clipboard.writeText(currentRun.it_ticket_snippet);
    alert('📋 IT Support Ticket copied to clipboard!\nPaste this directly into your campus IT helpdesk ticket or email.');
  }
}

/**
 * Save updated proxy settings to backend.
 */
async function saveSettings() {
  const hostInput = document.getElementById('setHost');
  const portInput = document.getElementById('setPort');
  const host = hostInput ? hostInput.value.trim() : '';
  const port = portInput ? parseInt(portInput.value) : 0;

  try {
    await fetch('/api/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ proxy_host: host, proxy_port: port })
    });
    alert('✅ Settings saved successfully!');
    init();
  } catch (e) {
    alert('Failed to save settings: ' + e);
  }
}

/**
 * Reset proxy configuration to campus defaults.
 */
async function resetSettings() {
  try {
    await fetch('/api/settings/reset', { method: 'POST' });
    alert('✅ Settings reset to default (192.168.16.2:3128)');
    init();
  } catch (e) {
    alert('Failed to reset settings: ' + e);
  }
}

/**
 * Toggle Windows system proxy mode (Mobile / Campus).
 */
async function toggleWindowsProxyMode(enabled) {
  try {
    const res = await fetch('/api/windows-proxy-toggle', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled: enabled })
    });
    const data = await res.json();
    alert(data.message || (enabled ? 'Campus Mode Enabled' : 'Mobile Mode Enabled'));
    init();
  } catch (e) {
    alert('Failed to switch mode: ' + e);
  }
}

/**
 * Auto-detect network environment and synchronize Windows proxy settings.
 */
async function autoDetectAndFix() {
  try {
    const res = await fetch('/api/auto-detect-fix', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({})
    });
    const data = await res.json();
    alert(data.message);
    init();
  } catch (e) {
    alert('Auto-detect error: ' + e);
  }
}

/**
 * Handle checkbox changes for selecting runs to compare.
 */
function onRunCheckboxChange(runId, isChecked) {
  if (isChecked) {
    if (!selectedRunIds.includes(runId)) {
      if (selectedRunIds.length >= 2) {
        const removed = selectedRunIds.shift();
        const prevCb = document.getElementById(`cb-run-${removed}`);
        if (prevCb) prevCb.checked = false;
      }
      selectedRunIds.push(runId);
    }
  } else {
    selectedRunIds = selectedRunIds.filter(id => id !== runId);
  }

  const compBtn = document.getElementById('compareSelectedBtn');
  if (compBtn) {
    if (selectedRunIds.length === 2) {
      compBtn.disabled = false;
      compBtn.innerText = `Compare Runs #${selectedRunIds[0]} vs #${selectedRunIds[1]}`;
    } else {
      compBtn.disabled = true;
      compBtn.innerText = `Compare Selected (${selectedRunIds.length}/2)`;
    }
  }
}

/**
 * Load and render historical diagnostic runs.
 */
async function loadHistory() {
  try {
    const res = await fetch('/api/history');
    const runs = await res.json();
    const tbody = document.getElementById('historyTbody');
    const countEl = document.getElementById('historyCount');
    if (!tbody) return;

    if (countEl) countEl.innerText = `${runs.length} session(s) recorded`;

    if (!runs || runs.length === 0) {
      tbody.innerHTML = '<tr><td colspan="8" style="text-align: center; color: var(--text-muted); padding: 20px;">No runs recorded yet. Run a diagnostic on the Dashboard tab.</td></tr>';
      return;
    }

    selectedRunIds = [];
    const compBtn = document.getElementById('compareSelectedBtn');
    if (compBtn) {
      compBtn.disabled = true;
      compBtn.innerText = 'Compare Selected (0/2)';
    }

    tbody.innerHTML = runs.map(r => {
      const st = r.display_status || (r.overall_status === 'HEALTHY' ? 'Healthy' : (r.overall_status === 'DEGRADED' || r.overall_status === 'WARNING' ? 'Warning' : 'Failed'));
      const bClass = st.toUpperCase() === 'HEALTHY' ? 'PASS' : (st.toUpperCase() === 'WARNING' ? 'WARNING' : 'FAIL');
      return `
        <tr>
          <td style="text-align: center;">
            <input type="checkbox" id="cb-run-${r.run_id}" onchange="onRunCheckboxChange(${r.run_id}, this.checked)">
          </td>
          <td><b>#${r.run_id}</b></td>
          <td style="font-family: monospace; font-size: 12px;">${r.started_at ? r.started_at.slice(0, 19).replace('T', ' ') : 'N/A'}</td>
          <td><span class="badge ${bClass}">${st}</span></td>
          <td>${r.classification_title || ''}</td>
          <td>${r.target_service || 'Full Suite'}</td>
          <td style="font-family: monospace; font-size: 11.5px;">${r.proxy_used}</td>
          <td>
            <div style="display: flex; gap: 4px;">
              <a class="btn btn-secondary" style="padding: 3px 8px; font-size: 11px;" href="/api/report/pdf?run_id=${r.run_id}" target="_blank">PDF</a>
              <button class="btn btn-secondary" style="padding: 3px 8px; font-size: 11px;" onclick="viewHistoryTicket(${r.run_id})">Ticket</button>
            </div>
          </td>
        </tr>
      `;
    }).join('');
  } catch (e) {
    console.error('History load error:', e);
  }
}

/**
 * Compare selected runs from checkboxes.
 */
async function compareSelectedRuns() {
  if (selectedRunIds.length !== 2) {
    alert('Please check exactly 2 runs in the history table to compare.');
    return;
  }
  const r1 = Math.min(...selectedRunIds);
  const r2 = Math.max(...selectedRunIds);
  await fetchAndRenderComparison(`/api/history/compare?run1=${r1}&run2=${r2}`);
}

/**
 * Quick compare latest run with previous one.
 */
async function compareLatestWithPrevious() {
  await fetchAndRenderComparison('/api/history/latest-comparison');
}

/**
 * Fetch comparison JSON and render diff modal/card.
 */
async function fetchAndRenderComparison(url) {
  try {
    const res = await fetch(url);
    if (!res.ok) {
      const err = await res.json();
      alert(err.error || 'Failed to compare runs.');
      return;
    }
    const comp = await res.json();
    renderComparison(comp);
  } catch (e) {
    alert('Comparison error: ' + e);
  }
}

/**
 * Render comparison diff breakdown.
 */
function renderComparison(comp) {
  const box = document.getElementById('comparisonDiffBox');
  if (!box) return;

  const header = document.getElementById('compDiffHeader');
  if (header) {
    header.innerText = `📊 Comparison: Run #${comp.run1_id} (${comp.run1_status}) vs Run #${comp.run2_id} (${comp.run2_status})`;
  }

  const timeEl = document.getElementById('compTimestamps');
  if (timeEl) {
    timeEl.innerText = `Baseline: ${comp.run1_timestamp.slice(0, 19).replace('T', ' ')}  ➔  Latest: ${comp.run2_timestamp.slice(0, 19).replace('T', ' ')}`;
  }

  const changeBadge = document.getElementById('compChangeBadge');
  if (changeBadge) {
    let bClass = 'PASS';
    if (comp.overall_change === 'DEGRADED') bClass = 'FAIL';
    else if (comp.overall_change === 'MIXED') bClass = 'WARNING';
    else if (comp.overall_change === 'UNCHANGED') bClass = 'READY';
    changeBadge.className = 'badge ' + bClass;
    changeBadge.innerText = comp.overall_change;
  }

  const sumText = document.getElementById('compSummaryText');
  if (sumText) {
    sumText.innerHTML = `<b>Executive Summary:</b> ${comp.summary}`;
  }

  // Resolved Issues
  const resSec = document.getElementById('compResolvedSection');
  const resList = document.getElementById('compResolvedList');
  if (comp.resolved_issues && comp.resolved_issues.length > 0) {
    if (resList) resList.innerHTML = comp.resolved_issues.map(i => `<li>${i}</li>`).join('');
    if (resSec) resSec.style.display = 'block';
  } else if (resSec) {
    resSec.style.display = 'none';
  }

  // Regressions / New Issues
  const regSec = document.getElementById('compRegressionsSection');
  const regList = document.getElementById('compRegressionsList');
  if (comp.new_issues && comp.new_issues.length > 0) {
    if (regList) regList.innerHTML = comp.new_issues.map(i => `<li>${i}</li>`).join('');
    if (regSec) regSec.style.display = 'block';
  } else if (regSec) {
    regSec.style.display = 'none';
  }

  // Side-by-Side Table
  const tableBody = document.getElementById('compTableBody');
  if (tableBody && comp.test_items) {
    tableBody.innerHTML = comp.test_items.map(item => {
      let badgeCol = 'PASS';
      if (item.change_type === 'REGRESSION' || item.change_type === 'STILL_FAILING') badgeCol = 'FAIL';
      else if (item.change_type === 'SLOWER') badgeCol = 'WARNING';
      else if (item.change_type === 'RESOLVED' || item.change_type === 'FASTER') badgeCol = 'PASS';
      else badgeCol = 'READY';

      const lat1 = item.latency1 ? `${item.latency1}ms` : '—';
      const lat2 = item.latency2 ? `${item.latency2}ms` : '—';
      const latDeltaStr = item.latency_delta_ms !== null
        ? (item.latency_delta_ms > 0 ? `+${item.latency_delta_ms}ms` : `${item.latency_delta_ms}ms`)
        : '—';

      return `
        <tr>
          <td><b>${item.name}</b></td>
          <td><span class="badge ${item.status1 === 'Healthy' ? 'PASS' : (item.status1 === 'Warning' ? 'WARNING' : 'FAIL')}">${item.status1} (${lat1})</span></td>
          <td><span class="badge ${item.status2 === 'Healthy' ? 'PASS' : (item.status2 === 'Warning' ? 'WARNING' : 'FAIL')}">${item.status2} (${lat2})</span></td>
          <td><span class="badge ${badgeCol}">${item.change_label}</span></td>
          <td style="font-family: monospace;">${latDeltaStr}</td>
          <td style="font-size: 12px; color: var(--text);">${item.note}</td>
        </tr>
      `;
    }).join('');
  }

  box.style.display = 'flex';
  box.scrollIntoView({ behavior: 'smooth' });
}

/**
 * Close comparison box.
 */
function closeComparisonBox() {
  const box = document.getElementById('comparisonDiffBox');
  if (box) box.style.display = 'none';
}

/**
 * View ticket from history run.
 */
async function viewHistoryTicket(runId) {
  try {
    const res = await fetch(`/api/report/ticket?run_id=${runId}`);
    const text = await res.text();
    navigator.clipboard.writeText(text);
    alert(`📋 IT Support Ticket for Run #${runId} copied to clipboard!`);
  } catch (e) {
    alert('Failed to load ticket: ' + e);
  }
}

/**
 * Switch color theme and persist in localStorage.
 */
function changeWebTheme(themeName) {
  document.documentElement.setAttribute('data-theme', themeName);
  try {
    localStorage.setItem('uniwifi_theme', themeName);
  } catch (e) {
    console.warn('Unable to persist theme preference:', e);
  }
}

/**
 * Switch active navigation tab.
 */
function switchTab(name, eventObj) {
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
  
  const targetContent = document.getElementById('tab-' + name);
  if (targetContent) targetContent.classList.add('active');

  const clickedBtn = eventObj ? eventObj.currentTarget : event?.target;
  if (clickedBtn && clickedBtn.classList) {
    clickedBtn.classList.add('active');
  }

  if (name === 'history') {
    loadHistory();
  }
}

// Window load event handler
window.onload = () => {
  try {
    const savedTheme = localStorage.getItem('uniwifi_theme') || 'sapphire';
    document.documentElement.setAttribute('data-theme', savedTheme);
    const sel = document.getElementById('themeSelector');
    if (sel) sel.value = savedTheme;
  } catch (e) {}
  init();
};

