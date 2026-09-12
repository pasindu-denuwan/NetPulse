/**
 * University Wi-Fi Connectivity Manager - Frontend Application Logic
 * Communicates with the local REST API backend.
 */

let currentRun = null;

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
      proxyIndicator.innerText = `Configured Proxy: ${data.proxy_host}:${data.proxy_port} (${data.windows_note})`;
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
        ? `Windows Proxy is <b style="color: var(--primary);">ENABLED</b> (${data.windows_proxy.server}). Use this on <b>Campus Wi-Fi</b>.`
        : `Windows Proxy is <b style="color: var(--success-text);">DISABLED</b> (Direct Connection). Active for <b>Mobile Hotspot & Home Wi-Fi</b>.`;
    }

    const winProxyDesc = document.getElementById('winProxyDesc');
    if (winProxyDesc) {
      winProxyDesc.innerHTML = isProxyOn
        ? `Windows system proxy is <b style="color: var(--success-text);">ENABLED</b> pointing to <code>${data.windows_proxy.server}</code>.`
        : `Windows system proxy is <b style="color: var(--danger-text);">DISABLED</b> in Windows Settings.`;
    }

    // Populate service selection catalog
    const select = document.getElementById('serviceSelect');
    if (select) {
      select.innerHTML = '<option value="">Full General Suite</option>';
      if (data.services) {
        data.services.forEach(s => {
          const opt = document.createElement('option');
          opt.value = s.id;
          opt.innerText = `${s.name} (${s.category})`;
          select.appendChild(opt);
        });
      }
      const customOpt = document.createElement('option');
      customOpt.value = 'CUSTOM';
      customOpt.innerText = 'Custom Domain...';
      select.appendChild(customOpt);
    }
  } catch (e) {
    console.error('Status initialization error:', e);
  }
}

/**
 * Toggle visibility of custom domain input box based on selection.
 */
function toggleCustomInput() {
  const select = document.getElementById('serviceSelect');
  const customInput = document.getElementById('customInput');
  if (select && customInput) {
    customInput.style.display = select.value === 'CUSTOM' ? 'inline-block' : 'none';
  }
}

/**
 * Run diagnostic checks via backend POST /api/run-diagnostic
 */
async function runDiagnostic(isService = false) {
  const runBtn = document.getElementById('runBtn');
  const progBar = document.getElementById('progressBar');
  const progFill = document.getElementById('progressFill');
  
  if (runBtn) {
    runBtn.disabled = true;
    runBtn.innerHTML = '<span>⏳</span> Running Diagnostics...';
  }
  if (progBar) progBar.style.display = 'block';
  if (progFill) progFill.style.width = '30%';

  const select = document.getElementById('serviceSelect');
  const svcId = (select && select.value !== 'CUSTOM') ? select.value : null;
  const customInput = document.getElementById('customInput');
  const customTarget = (select && select.value === 'CUSTOM' && customInput) ? customInput.value.trim() : null;

  // Animate progress simulation
  const progInterval = setInterval(() => {
    if (progFill) {
      const current = parseInt(progFill.style.width) || 30;
      if (current < 85) progFill.style.width = (current + 15) + '%';
    }
  }, 500);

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
      runBtn.innerHTML = '<span>▶</span> Run Full Diagnostic';
    }
  }
}

/**
 * Render diagnostic results on the dashboard.
 */
function displayRun(run) {
  const banner = document.getElementById('verdictBanner');
  if (banner) {
    banner.className = 'verdict-banner ' + run.overall_status;
  }

  const titleEl = document.getElementById('verdictTitle');
  if (titleEl) {
    titleEl.innerText = `[${run.overall_status}] ${run.classification_title}`;
  }

  const descEl = document.getElementById('verdictDesc');
  if (descEl) {
    descEl.innerText = run.summary;
  }

  if (run.results) {
    run.results.forEach(r => {
      const badge = document.getElementById('badge-' + r.category);
      const detail = document.getElementById('detail-' + r.category);
      if (badge) {
        if (run.classification === 'DIRECT_INTERNET_ACTIVE' && r.category === 'PROXY') {
          badge.className = 'badge PASS';
          badge.innerText = 'NOT REQUIRED';
        } else {
          badge.className = 'badge ' + r.status;
          badge.innerText = r.latency_ms ? `${r.status} (${r.latency_ms}ms)` : r.status;
        }
      }
      if (detail) {
        if (run.classification === 'DIRECT_INTERNET_ACTIVE' && r.category === 'PROXY') {
          detail.innerText = `University proxy (${run.proxy_used}) is not needed on Mobile/Home Wi-Fi. Direct internet is active.`;
        } else {
          detail.innerText = r.detail + (r.error_message ? ' [Error: ' + r.error_message + ']' : '');
        }
      }
    });
  }

  const recsBox = document.getElementById('recsBox');
  const recsList = document.getElementById('recsList');
  const ticketSnippet = document.getElementById('ticketSnippet');
  const pdfDownloadLink = document.getElementById('pdfDownloadLink');

  if (run.recommendations && run.recommendations.length > 0) {
    if (recsList) recsList.innerHTML = run.recommendations.map(r => `• ${r}`).join('<br/>');
    if (ticketSnippet) ticketSnippet.innerText = run.it_ticket_snippet;
    if (pdfDownloadLink) pdfDownloadLink.href = `/api/report/pdf?run_id=${run.run_id}`;
    if (recsBox) recsBox.style.display = 'block';
  }
}

/**
 * Copy the IT Support Ticket to clipboard.
 */
function copyTicket() {
  if (currentRun && currentRun.it_ticket_snippet) {
    navigator.clipboard.writeText(currentRun.it_ticket_snippet);
    alert('IT Support Ticket copied to clipboard!');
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
    alert('Settings saved!');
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
    alert('Settings reset to defaults!');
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
    alert(data.message || (enabled ? 'Campus Mode Enabled' : 'Mobile Hotspot Mode Enabled'));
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
 * Load and render historical diagnostic runs.
 */
async function loadHistory() {
  try {
    const res = await fetch('/api/history');
    const runs = await res.json();
    const tbody = document.getElementById('historyTbody');
    if (!tbody) return;

    if (!runs || runs.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align: center; color: var(--text-muted);">No runs recorded yet.</td></tr>';
      return;
    }
    tbody.innerHTML = runs.map(r => `
      <tr>
        <td>#${r.run_id}</td>
        <td>${r.started_at ? r.started_at.slice(0, 19).replace('T', ' ') : 'N/A'}</td>
        <td><span class="badge ${r.overall_status}">${r.overall_status}</span></td>
        <td>${r.classification_title || ''}</td>
        <td>${r.target_service || 'Full Suite'}</td>
        <td><a class="btn btn-secondary" style="padding: 3px 8px; font-size: 11px;" href="/api/report/pdf?run_id=${r.run_id}" target="_blank">PDF</a></td>
      </tr>
    `).join('');
  } catch (e) {
    console.error('History load error:', e);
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
