/**
 * OmniCity AI — Frontend Application Logic
 *
 * Sections:
 *   1. CONFIG & STATE
 *   2. RISK RADAR — SVG Zone Grid
 *   3. ANALYTICS — Chart.js + live polling
 *   4. INCIDENT FEED — list management
 *   5. CITY COPILOT — RAG chat
 *   6. WORKFLOW AUTOMATION
 *   7. REPORT SUBMISSION (multimodal ingest)
 *   8. CRISIS TRIGGER
 *   9. UTILITIES (toast, time, format)
 */

/* ═══════════════════════════════════════════════════════
   1. CONFIG & STATE
═══════════════════════════════════════════════════════ */

const API_BASE = 'https://omnicityai-backend-rfiqg4wyaq-el.a.run.app';
const POLL_INTERVAL_MS = 6000;    // 6 s live poll
const MAX_FEED_ITEMS   = 50;      // cap on incident cards

const state = {
  zones: [],           // ZoneRisk[]
  incidents: [],       // IncidentResponse[]
  crisisActive: false,
  pollTimer: null,
  imageB64: null,
  chatHistory: [],     // { role, text }[]
  riskChart: null,
  resolvedCount: 0,
};

/* ═══════════════════════════════════════════════════════
   2. RISK RADAR — SVG ZONE GRID
═══════════════════════════════════════════════════════ */

const ZONE_COUNT = 30;

function initZoneGrid() {
  const grid = document.getElementById('zone-grid');
  grid.innerHTML = '';
  for (let i = 0; i < ZONE_COUNT; i++) {
    const tile = document.createElement('div');
    tile.className = 'zone-tile';
    tile.id = `zone-tile-${i + 1}`;
    tile.setAttribute('role', 'gridcell');
    tile.setAttribute('aria-label', `Sector-${i + 1}`);
    tile.innerHTML = `
      <span class="zone-id">S-${i + 1}</span>
      <span class="zone-risk" id="zone-risk-${i + 1}">—</span>
    `;
    tile.addEventListener('click', () => onZoneClick(i + 1));
    grid.appendChild(tile);
  }
}

function updateZoneGrid(zones) {
  zones.forEach((zone, idx) => {
    const num = idx + 1;
    const tile = document.getElementById(`zone-tile-${num}`);
    const riskEl = document.getElementById(`zone-risk-${num}`);
    if (!tile || !riskEl) return;

    const score = zone.risk_score;
    let bg, color, border;

    if (score >= 75) {
      bg = 'rgba(255,23,68,0.25)'; color = '#ff1744'; border = 'rgba(255,23,68,0.6)';
      tile.classList.add('critical-pulse');
    } else if (score >= 50) {
      bg = 'rgba(255,107,53,0.18)'; color = '#ff6b35'; border = 'rgba(255,107,53,0.5)';
      tile.classList.remove('critical-pulse');
    } else if (score >= 25) {
      bg = 'rgba(255,171,0,0.12)'; color = '#ffab00'; border = 'rgba(255,171,0,0.4)';
      tile.classList.remove('critical-pulse');
    } else {
      bg = 'rgba(0,230,118,0.08)'; color = '#00e676'; border = 'rgba(0,230,118,0.3)';
      tile.classList.remove('critical-pulse');
    }

    tile.style.background = bg;
    tile.style.borderColor = border;
    tile.setAttribute('aria-label', `${zone.zone_name}: risk ${score}`);
    riskEl.style.color = color;
    riskEl.textContent = Math.round(score);
  });
}

function onZoneClick(num) {
  const zone = state.zones[num - 1];
  if (!zone) return;
  showToast(`${zone.zone_name} — Risk: ${zone.risk_score.toFixed(1)} | Level: ${zone.risk_level.toUpperCase()} | Incidents: ${zone.active_incidents}`, 'info', 4000);
}

/* ═══════════════════════════════════════════════════════
   3. ANALYTICS — Chart.js + live polling
═══════════════════════════════════════════════════════ */

function initChart() {
  const ctx = document.getElementById('risk-chart').getContext('2d');
  state.riskChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: [],
      datasets: [
        {
          label: 'Avg City Risk Score',
          data: [],
          borderColor: '#00d4ff',
          backgroundColor: 'rgba(0,212,255,0.08)',
          borderWidth: 2,
          fill: true,
          tension: 0.4,
          pointRadius: 2,
          pointBackgroundColor: '#00d4ff',
        },
        {
          label: 'Incident Count',
          data: [],
          borderColor: '#ff6b35',
          backgroundColor: 'rgba(255,107,53,0.05)',
          borderWidth: 1.5,
          fill: false,
          tension: 0.4,
          pointRadius: 0,
          yAxisID: 'y2',
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: true,
      animation: { duration: 500 },
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: {
          labels: {
            color: '#5a7fa8',
            font: { family: 'JetBrains Mono', size: 10 },
            boxWidth: 10,
          },
        },
        tooltip: {
          backgroundColor: '#0a1224',
          borderColor: '#162850',
          borderWidth: 1,
          titleColor: '#00d4ff',
          bodyColor: '#c8deff',
          titleFont: { family: 'JetBrains Mono', size: 10 },
        },
      },
      scales: {
        x: {
          ticks: {
            color: '#2a4060',
            font: { family: 'JetBrains Mono', size: 9 },
            maxTicksLimit: 8,
            maxRotation: 0,
          },
          grid: { color: 'rgba(14,32,64,0.8)' },
        },
        y: {
          ticks: { color: '#5a7fa8', font: { family: 'JetBrains Mono', size: 9 } },
          grid: { color: 'rgba(14,32,64,0.8)' },
          min: 0, max: 100,
          title: { display: true, text: 'Risk Score', color: '#2a4060', font: { size: 9 } },
        },
        y2: {
          position: 'right',
          ticks: { color: '#5a7fa8', font: { family: 'JetBrains Mono', size: 9 } },
          grid: { display: false },
          title: { display: true, text: 'Incidents', color: '#2a4060', font: { size: 9 } },
        },
      },
    },
  });
}

function updateChart(timeSeries) {
  if (!state.riskChart || !timeSeries?.length) return;
  const labels = timeSeries.map(p => {
    const d = new Date(p.timestamp);
    return d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
  });
  const riskData = timeSeries.map(p => p.avg_risk);
  const incData  = timeSeries.map(p => p.incident_count);

  state.riskChart.data.labels = labels;
  state.riskChart.data.datasets[0].data = riskData;
  state.riskChart.data.datasets[1].data = incData;
  state.riskChart.update('none');

  const avg  = riskData.reduce((a, b) => a + b, 0) / riskData.length;
  const peak = Math.max(...riskData);
  document.getElementById('an-avg-risk').textContent = avg.toFixed(1);
  document.getElementById('an-peak').textContent     = peak.toFixed(1);
}

/* ═══════════════════════════════════════════════════════
   4. ANALYTICS POLL
═══════════════════════════════════════════════════════ */

async function pollAnalytics() {
  try {
    const res = await fetch(`${API_BASE}/api/analytics`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    state.zones = data.zones;

    // Update Risk Radar
    updateZoneGrid(data.zones);

    // Update header stats
    document.getElementById('hdr-incidents').textContent = data.total_active_incidents;
    document.getElementById('hdr-zones').textContent     = data.zones_at_critical;
    document.getElementById('hdr-anomalies').textContent = data.sensor_anomalies_detected;
    document.getElementById('hdr-resolved').textContent  = data.incidents_resolved_today;

    // Update feed mini stats
    document.getElementById('stat-total').textContent    = data.total_active_incidents;
    document.getElementById('stat-response').textContent = data.avg_response_time_min.toFixed(0) + 'm';
    document.getElementById('stat-resolved').textContent = data.incidents_resolved_today;

    // Chart
    updateChart(data.time_series);

    // Analytics panel stats
    document.getElementById('an-response').textContent = data.avg_response_time_min.toFixed(0);

    // Update radar status
    const critCount = data.zones_at_critical;
    const radarPill = document.getElementById('radar-status');
    if (critCount > 0) {
      radarPill.className = 'pill pill-red';
      radarPill.textContent = `⚡ ${critCount} CRITICAL`;
    } else {
      radarPill.className = 'pill pill-cyan';
      radarPill.textContent = '● SCANNING';
    }

  } catch (err) {
    console.warn('Analytics poll failed:', err.message);
  }
}

/* ═══════════════════════════════════════════════════════
   5. INCIDENT FEED
═══════════════════════════════════════════════════════ */

function addIncidentToFeed(incident, prepend = true) {
  // Remove empty placeholder
  const empty = document.getElementById('feed-empty');
  if (empty) empty.remove();

  const list = document.getElementById('incident-list');
  if (!list) return;

  // Avoid duplicate IDs
  if (document.getElementById(`inc-${incident.incident_id}`)) return;

  const card = document.createElement('div');
  card.className = 'incident-card';
  card.id = `inc-${incident.incident_id}`;
  card.setAttribute('role', 'listitem');

  const sevClass = `sev-${incident.severity}`;
  const pillClass = {
    low: 'pill-green', medium: 'pill-amber',
    high: 'pill-orange', critical: 'pill-red',
  }[incident.severity] || 'pill-amber';

  const catEmoji = {
    flood: '🌊', infrastructure: '🏗️', hazard: '⚠️',
    waste: '🗑️', traffic: '🚦', fire: '🔥', other: '📋',
  }[incident.category] || '📋';

  const timeAgo = timeSince(incident.timestamp);

  card.innerHTML = `
    <div class="sev-dot ${sevClass}" title="Severity: ${incident.severity}" aria-label="Severity: ${incident.severity}"></div>
    <div class="incident-meta">
      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
        <span class="mono" style="color:var(--text2);font-size:.58rem">${incident.incident_id}</span>
        <span class="pill ${pillClass}" style="font-size:.56rem">${incident.severity.toUpperCase()}</span>
        <span class="mono" style="color:var(--text3);font-size:.56rem">${timeAgo}</span>
      </div>
      <div class="incident-desc" title="${escHtml(incident.description)}">${catEmoji} ${escHtml(incident.description)}</div>
      <div class="incident-tags">
        <span class="pill pill-cyan" style="font-size:.55rem">📍 ${incident.zone}</span>
        <span class="pill" style="font-size:.55rem;background:rgba(179,136,255,0.1);border-color:rgba(179,136,255,.3);color:#b388ff">${incident.category}</span>
        <span class="pill" style="font-size:.55rem;background:var(--bg3);border-color:var(--border2);color:var(--text2)">${incident.source}</span>
      </div>
      <div class="mono" style="color:var(--text2);font-size:.6rem;margin-top:4px">💡 ${escHtml(incident.recommended_action)}</div>
    </div>
    <div class="incident-actions">
      <button class="btn-sm btn-sm-orange"
        onclick='escalateIncident(${JSON.stringify(incident).replace(/'/g, "\\'")})'
        aria-label="Verify and escalate incident ${incident.incident_id}">
        ⚡ ESCALATE
      </button>
      <button class="btn-sm btn-sm-cyan"
        onclick="resolveIncident('${incident.incident_id}')"
        aria-label="Mark incident ${incident.incident_id} as resolved">
        ✓ RESOLVE
      </button>
    </div>
  `;

  if (prepend) {
    list.insertBefore(card, list.firstChild);
  } else {
    list.appendChild(card);
  }

  // Cap list length
  const cards = list.querySelectorAll('.incident-card');
  if (cards.length > MAX_FEED_ITEMS) {
    cards[cards.length - 1].remove();
  }

  // Update feed count pill
  const total = list.querySelectorAll('.incident-card').length;
  document.getElementById('feed-count').textContent = `${total} ACTIVE`;
  document.getElementById('stat-total').textContent = total;

  // Critical counter
  const criticals = list.querySelectorAll('.sev-critical').length;
  document.getElementById('stat-critical').textContent = criticals;

  state.incidents.push(incident);
}

function resolveIncident(id) {
  const card = document.getElementById(`inc-${id}`);
  if (card) {
    card.style.opacity = '0.4';
    card.style.transition = 'opacity .4s';
    setTimeout(() => card.remove(), 400);
    state.resolvedCount++;
    document.getElementById('stat-resolved').textContent = state.resolvedCount;
    showToast(`Incident ${id} marked as resolved.`, 'success');
  }
}

/* ═══════════════════════════════════════════════════════
   6. WORKFLOW AUTOMATION
═══════════════════════════════════════════════════════ */

async function escalateIncident(incident) {
  document.getElementById('workflow-status').textContent = '⟳ GENERATING…';
  document.getElementById('workflow-status').className = 'pill pill-amber';
  document.getElementById('workflow-content').innerHTML = `
    <div style="padding:24px;text-align:center;color:var(--text2)">
      <svg class="spin" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="margin:0 auto 10px;display:block" aria-hidden="true">
        <path d="M21 12a9 9 0 11-6.219-8.56"/>
      </svg>
      <div class="mono" style="font-size:.62rem">Gemini is drafting response actions…</div>
    </div>`;

  showToast(`🤖 Generating workflow for ${incident.incident_id}…`, 'info');

  try {
    const res = await fetch(`${API_BASE}/api/workflow/execute`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        incident_id: incident.incident_id,
        incident_summary: incident.description,
        zone: incident.zone,
        severity: incident.severity,
        category: incident.category,
      }),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || `HTTP ${res.status}`);
    }

    const wf = await res.json();
    renderWorkflow(wf, incident);
    document.getElementById('workflow-status').textContent = '✓ GENERATED';
    document.getElementById('workflow-status').className = 'pill pill-green';
    showToast(`✅ Workflow generated for ${incident.incident_id}`, 'success');

  } catch (err) {
    document.getElementById('workflow-status').textContent = 'ERROR';
    document.getElementById('workflow-status').className = 'pill pill-red';
    document.getElementById('workflow-content').innerHTML = `
      <div style="padding:20px;color:var(--red);font-size:.78rem">${escHtml(err.message)}</div>`;
    showToast(`Workflow error: ${err.message}`, 'error');
  }
}

function renderWorkflow(wf, incident) {
  const wo = wf.work_order;
  const sms = wf.sms_alert;
  const materials = wo.materials_needed?.map(m => `<li>${escHtml(m)}</li>`).join('') || '';
  const autoActions = wf.auto_actions_taken?.map(a => `<li>✓ ${escHtml(a)}</li>`).join('') || '';

  document.getElementById('workflow-content').innerHTML = `
    <div class="workflow-content">
      <div class="mono label-orange" style="margin-bottom:6px;font-size:.6rem">📱 CITIZEN SMS ALERT DRAFT</div>
      <div class="sms-preview">${escHtml(sms.message)}</div>
      <div class="mono label" style="font-size:.57rem;margin-bottom:10px">
        Recipients: ${escHtml(sms.recipient_group)} &nbsp;|&nbsp; ${sms.character_count}/160 chars &nbsp;|&nbsp; Priority: ${sms.urgency_level}
      </div>

      <div class="mono label-cyan" style="margin-bottom:6px;font-size:.6rem">🔧 MAINTENANCE WORK ORDER</div>
      <div class="work-order-card">
        <div class="wo-row"><span class="wo-label">TICKET</span><span class="wo-val mono" style="color:var(--cyan)">${escHtml(wo.ticket_id)}</span></div>
        <div class="wo-row"><span class="wo-label">TITLE</span><span class="wo-val" style="font-weight:600">${escHtml(wo.title)}</span></div>
        <div class="wo-row"><span class="wo-label">DEPT</span><span class="wo-val">${escHtml(wo.assigned_department)}</span></div>
        <div class="wo-row"><span class="wo-label">PRIORITY</span>
          <span class="wo-val"><span class="pill ${wo.priority === 'critical' ? 'pill-red' : 'pill-orange'}" style="font-size:.55rem">${wo.priority.toUpperCase()}</span></span>
        </div>
        <div class="wo-row"><span class="wo-label">ETA</span><span class="wo-val">${wo.estimated_completion_hours}h</span></div>
        <div class="wo-row"><span class="wo-label">CONTACT</span><span class="wo-val">${escHtml(wo.contact_supervisor)}</span></div>
        <div class="mono label" style="font-size:.58rem;margin-top:4px">MATERIALS:</div>
        <ul style="font-size:.72rem;color:var(--text);padding-left:16px;margin:4px 0">${materials}</ul>
      </div>

      <div class="mono label" style="font-size:.58rem;margin-top:10px;margin-bottom:4px">⚡ AUTO-ACTIONS TAKEN:</div>
      <ul style="font-size:.7rem;color:var(--green);padding-left:16px;margin-bottom:10px">${autoActions}</ul>

      <div style="display:flex;gap:8px;margin-top:4px">
        <button class="btn btn-orange" style="flex:1;justify-content:center;font-size:.6rem"
          onclick="showToast('📱 SMS alert queued for dispatch to ${escHtml(sms.recipient_group).replace(/'/g,"\\'")}', 'success')">
          📱 SEND SMS ALERT
        </button>
        <button class="btn btn-cyan" style="flex:1;justify-content:center;font-size:.6rem"
          onclick="showToast('📋 Work order ${escHtml(wo.ticket_id)} dispatched to ${escHtml(wo.assigned_department).replace(/'/g,"\\'")}', 'success')">
          📋 DISPATCH WORK ORDER
        </button>
      </div>
    </div>`;
}

/* ═══════════════════════════════════════════════════════
   7. CITY COPILOT — RAG CHAT
═══════════════════════════════════════════════════════ */

async function sendCopilot() {
  const input = document.getElementById('copilot-input');
  const query = input.value.trim();
  if (!query) return;

  input.value = '';
  appendChatMsg('user', query);

  // Typing indicator
  const typingId = 'typing-' + Date.now();
  appendChatMsg('typing', '…', typingId);

  document.getElementById('copilot-send').disabled = true;

  try {
    const res = await fetch(`${API_BASE}/api/copilot`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, context_zone: null }),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || `HTTP ${res.status}`);
    }

    const data = await res.json();

    // Remove typing
    const typingEl = document.getElementById(typingId);
    if (typingEl) typingEl.remove();

    appendCopilotResponse(data);

  } catch (err) {
    const typingEl = document.getElementById(typingId);
    if (typingEl) typingEl.remove();
    appendChatMsg('ai-error', `Error: ${err.message}`);
    showToast(`Copilot error: ${err.message}`, 'error');
  } finally {
    document.getElementById('copilot-send').disabled = false;
  }
}

function sendQuickPrompt(text) {
  document.getElementById('copilot-input').value = text;
  sendCopilot();
}

function appendChatMsg(role, text, id = null) {
  const messages = document.getElementById('chat-messages');
  const div = document.createElement('div');
  div.className = 'chat-msg';
  if (id) div.id = id;

  if (role === 'user') {
    div.innerHTML = `<div class="chat-msg-user">${escHtml(text)}</div>`;
  } else if (role === 'typing') {
    div.innerHTML = `<div class="chat-msg-ai"><span style="color:var(--text2);font-size:.9rem">⟳ City Copilot is thinking…</span></div>`;
  } else {
    div.innerHTML = `<div class="chat-msg-ai">${escHtml(text)}</div>`;
  }

  messages.appendChild(div);
  messages.scrollTop = messages.scrollHeight;
}

function appendCopilotResponse(data) {
  const messages = document.getElementById('chat-messages');
  const div = document.createElement('div');
  div.className = 'chat-msg';

  const confidence = Math.round(data.confidence * 100);
  const confColor  = confidence >= 70 ? 'var(--green)' : confidence >= 40 ? 'var(--amber)' : 'var(--red)';

  // Citations HTML
  let citHtml = '';
  if (data.citations?.length) {
    citHtml = data.citations.map(c => `
      <div class="chat-citation">
        <strong>📄 ${escHtml(c.source)}</strong><br/>
        ${escHtml(c.excerpt)}
      </div>
    `).join('');
  }

  // Follow-up questions
  let fuHtml = '';
  if (data.follow_up_questions?.length) {
    fuHtml = `<div class="chat-followups">` +
      data.follow_up_questions.map(q =>
        `<button class="followup-q" onclick="sendQuickPrompt(${JSON.stringify(q)})">${escHtml(q)}</button>`
      ).join('') +
      `</div>`;
  }

  div.innerHTML = `
    <div class="chat-msg-ai">
      <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px">
        <strong style="color:var(--cyan);font-family:var(--font-mono,monospace);font-size:.62rem">CITY COPILOT</strong>
        <span style="font-family:monospace;font-size:.58rem;color:${confColor}">CONFIDENCE: ${confidence}%</span>
      </div>
      <div style="line-height:1.65">${escHtml(data.answer)}</div>
      ${citHtml}
      ${fuHtml}
    </div>`;

  messages.appendChild(div);
  messages.scrollTop = messages.scrollHeight;
}

/* ═══════════════════════════════════════════════════════
   8. REPORT SUBMISSION (MULTIMODAL INGEST)
═══════════════════════════════════════════════════════ */

const EXAMPLE_REPORTS = {
  flood: 'Severe waterlogging on the main road near the central market. Water level is approximately 2 feet deep, several vehicles are stranded and traffic is completely blocked.',
  road:  'Large pothole appeared after rain on the main highway between Sector-4 and Sector-5. A car tyre has already burst. Very dangerous for two-wheelers.',
  waste: 'Illegal garbage dump site has appeared overnight near the park entrance. Residents are complaining about the smell and hygiene risk. Estimated 50+ bags of construction debris.',
  fire:  'Smoke and flames seen coming from an abandoned warehouse near the industrial area. Strong smell of burning chemicals. Fire brigade not yet on scene.',
};

function fillExample(type) {
  const txt = EXAMPLE_REPORTS[type];
  if (txt) document.getElementById('report-text').value = txt;
}

function handleImageSelect(event) {
  const file = event.target.files[0];
  if (!file) return;
  processImageFile(file);
}

function handleDrop(event) {
  event.preventDefault();
  document.getElementById('upload-zone').classList.remove('drag-over');
  const file = event.dataTransfer.files[0];
  if (file && file.type.startsWith('image/')) processImageFile(file);
}

function processImageFile(file) {
  const reader = new FileReader();
  reader.onload = (e) => {
    state.imageB64 = e.target.result.split(',')[1]; // strip data URL prefix
    const preview = document.getElementById('img-preview');
    preview.src = e.target.result;
    preview.style.display = 'block';
    document.getElementById('upload-zone').style.display = 'none';
  };
  reader.readAsDataURL(file);
}

async function submitReport() {
  const text = document.getElementById('report-text').value.trim();
  if (!text || text.length < 5) {
    showToast('Please describe the incident (at least 5 characters).', 'error');
    return;
  }

  const zone = document.getElementById('report-zone').value || undefined;
  const type = document.getElementById('report-type').value;
  const btn  = document.getElementById('submit-report');

  btn.disabled = true;
  btn.innerHTML = `<svg class="spin" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M21 12a9 9 0 11-6.219-8.56"/></svg> ANALYSING…`;
  document.getElementById('ingest-status').textContent = '⟳ PROCESSING';
  document.getElementById('ingest-status').className = 'pill pill-amber';

  try {
    const payload = { text, reporter_type: type };
    if (zone) payload.zone = zone;
    if (state.imageB64) payload.image_b64 = state.imageB64;

    const res = await fetch(`${API_BASE}/api/ingest`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || `HTTP ${res.status}`);
    }

    const incident = await res.json();
    addIncidentToFeed(incident, true);

    // Reset form
    document.getElementById('report-text').value = '';
    document.getElementById('img-preview').style.display = 'none';
    document.getElementById('upload-zone').style.display = 'block';
    state.imageB64 = null;

    document.getElementById('ingest-status').textContent = '● AI READY';
    document.getElementById('ingest-status').className = 'pill pill-green';
    showToast(`✅ Incident ${incident.incident_id} logged — Severity: ${incident.severity.toUpperCase()}`, 'success', 5000);

  } catch (err) {
    document.getElementById('ingest-status').textContent = 'ERROR';
    document.getElementById('ingest-status').className = 'pill pill-red';
    showToast(`Ingest error: ${err.message}`, 'error');
  } finally {
    btn.disabled = false;
    btn.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z"/></svg> ANALYSE WITH GEMINI AI`;
  }
}

/* ═══════════════════════════════════════════════════════
   9. CRISIS TRIGGER
═══════════════════════════════════════════════════════ */

async function triggerCrisis() {
  const btn = document.getElementById('crisis-btn');
  btn.disabled = true;
  btn.innerHTML = `<svg class="spin" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" aria-hidden="true"><path d="M21 12a9 9 0 11-6.219-8.56"/></svg> TRIGGERING…`;

  showToast('🚨 Crisis simulation triggered — processing 20 reports via Gemini…', 'info', 6000);

  try {
    const res = await fetch(`${API_BASE}/api/analytics/trigger-crisis`, { method: 'POST' });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || `HTTP ${res.status}`);
    }
    const data = await res.json();

    state.crisisActive = true;
    document.getElementById('crisis-indicator').style.display = 'block';

    // Populate feed with crisis incidents
    const feedList = document.getElementById('incident-list');
    const empty = document.getElementById('feed-empty');
    if (empty) empty.remove();

    // Add incidents in batches for visual effect
    const incidents = data.incidents_processed;
    let delay = 0;
    incidents.forEach((inc, idx) => {
      setTimeout(() => {
        addIncidentToFeed(inc, true);
        if (idx === incidents.length - 1) {
          showToast(`✅ Crisis active! ${incidents.length} incidents processed. Risk Radar updated.`, 'success', 6000);
        }
      }, delay);
      delay += 120;
    });

    // Immediate analytics poll to update Risk Radar
    await pollAnalytics();

  } catch (err) {
    showToast(`Crisis trigger failed: ${err.message}`, 'error');
  } finally {
    btn.disabled = false;
    btn.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" fill="white" aria-hidden="true"><path d="M12 2L2 19h20L12 2zm0 3l7.5 13h-15L12 5zm-1 5v4h2v-4h-2zm0 6v2h2v-2h-2z"/></svg> TRIGGER CRISIS`;
  }
}

async function resetCrisis() {
  try {
    await fetch(`${API_BASE}/api/analytics/reset-crisis`, { method: 'POST' });
    state.crisisActive = false;
    state.incidents = [];
    document.getElementById('incident-list').innerHTML = `
      <div style="padding:32px;text-align:center;color:var(--text3)" class="mono" id="feed-empty">
        NO ACTIVE INCIDENTS — TRIGGER CRISIS OR SUBMIT A REPORT
      </div>`;
    document.getElementById('feed-count').textContent = '0 ACTIVE';
    document.getElementById('stat-total').textContent = '0';
    document.getElementById('stat-critical').textContent = '0';
    document.getElementById('crisis-indicator').style.display = 'none';
    document.getElementById('workflow-content').innerHTML = `
      <div class="workflow-empty" id="workflow-empty">
        <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" style="margin:0 auto 8px;display:block;color:var(--text3)" aria-hidden="true">
          <path stroke-linecap="round" stroke-linejoin="round" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2"/>
        </svg>
        Verify &amp; escalate an incident to generate<br/>an SMS alert and work-order automatically.
      </div>`;
    document.getElementById('workflow-status').textContent = 'AWAITING INCIDENT';
    document.getElementById('workflow-status').className = 'pill pill-orange';
    await pollAnalytics();
    showToast('Crisis simulation reset. All zones normalized.', 'info');
  } catch (err) {
    showToast(`Reset failed: ${err.message}`, 'error');
  }
}

/* ═══════════════════════════════════════════════════════
   10. UTILITIES
═══════════════════════════════════════════════════════ */

let _toastTimer = null;

function showToast(msg, type = 'info', duration = 3500) {
  const toast = document.getElementById('toast');
  if (_toastTimer) clearTimeout(_toastTimer);

  toast.textContent = msg;
  toast.className = `show ${type}`;

  _toastTimer = setTimeout(() => {
    toast.classList.remove('show');
  }, duration);
}

function escHtml(str) {
  if (typeof str !== 'string') return '';
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

function timeSince(iso) {
  const now  = Date.now();
  const then = new Date(iso).getTime();
  const diff = Math.floor((now - then) / 1000);
  if (diff < 60)  return `${diff}s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  return `${Math.floor(diff / 3600)}h ago`;
}

/* ═══════════════════════════════════════════════════════
   11. INIT
═══════════════════════════════════════════════════════ */

function startPolling() {
  pollAnalytics();
  state.pollTimer = setInterval(pollAnalytics, POLL_INTERVAL_MS);
}

document.addEventListener('DOMContentLoaded', () => {
  initZoneGrid();
  initChart();
  startPolling();

  // City name from a simple fetch if needed
  document.getElementById('city-label').style.display = 'flex';

  // Keyboard shortcut: Enter in copilot
  document.getElementById('copilot-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendCopilot();
    }
  });

  showToast('🌆 OmniCity AI initialized. Click "TRIGGER CRISIS" to run the demo.', 'info', 5000);
});
