const state = {
  projects: [],
  activeProjectId: null,
  risks: [],
  messages: [],
  searchQuery: '',
  activeTab: 'board',
};

const els = {
  dbStatusBadge: document.getElementById('dbStatusBadge'),
  aiEngineTitle: document.getElementById('aiEngineTitle'),
  dbChipSub: document.getElementById('dbChipSub'),
  globalSearchInput: document.getElementById('globalSearchInput'),
  topMentorBtn: document.getElementById('topMentorBtn'),
  topMonitorBellBtn: document.getElementById('topMonitorBellBtn'),
  bellBadge: document.getElementById('bellBadge'),
  projectSelect: document.getElementById('projectSelect'),
  newProjectBtn: document.getElementById('newProjectBtn'),
  projectTitle: document.getElementById('projectTitle'),
  projectDesc: document.getElementById('projectDesc'),
  metaUnresolved: document.getElementById('metaUnresolved'),
  metaTimeline: document.getElementById('metaTimeline'),
  metaStack: document.getElementById('metaStack'),
  metaTeam: document.getElementById('metaTeam'),
  healthStatusPill: document.getElementById('healthStatusPill'),
  gaugeRing: document.getElementById('gaugeRing'),
  gaugePercent: document.getElementById('gaugePercent'),
  statVelocity: document.getElementById('statVelocity'),
  statTotalRisks: document.getElementById('statTotalRisks'),
  heroMentorBar: document.getElementById('heroMentorBar'),
  heroMentorText: document.getElementById('heroMentorText'),
  statusLineText: document.getElementById('statusLineText'),
  autoScanBtn: document.getElementById('autoScanBtn'),
  monitorBtn: document.getElementById('monitorBtn'),
  monitorBanner: document.getElementById('monitorBanner'),
  colOpen: document.getElementById('colOpen'),
  colMitigating: document.getElementById('colMitigating'),
  colResolved: document.getElementById('colResolved'),
  colMentorPreview: document.getElementById('colMentorPreview'),
  countOpen: document.getElementById('countOpen'),
  countMitigating: document.getElementById('countMitigating'),
  countResolved: document.getElementById('countResolved'),
  countMessages: document.getElementById('countMessages'),
  quickAddRiskBtn: document.getElementById('quickAddRiskBtn'),
  openMentorTabBtn: document.getElementById('openMentorTabBtn'),
  assessAutoBtn2: document.getElementById('assessAutoBtn2'),
  scenarioForm: document.getElementById('scenarioForm'),
  scenarioInput: document.getElementById('scenarioInput'),
  mentorSyncSubtitle: document.getElementById('mentorSyncSubtitle'),
  quickPrompts: document.getElementById('quickPrompts'),
  chatMessages: document.getElementById('chatMessages'),
  chatForm: document.getElementById('chatForm'),
  chatInput: document.getElementById('chatInput'),
  clearChatBtn: document.getElementById('clearChatBtn'),
  blueprintList: document.getElementById('blueprintList'),
  projectModal: document.getElementById('projectModal'),
  newProjectForm: document.getElementById('newProjectForm'),
  closeModalBtn: document.getElementById('closeModalBtn'),
  cancelModalBtn: document.getElementById('cancelModalBtn'),
};

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || 'Request failed');
  return data;
}

function escapeHtml(str = '') {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function formatMarkdown(text = '') {
  const html = escapeHtml(text)
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/\*(.+?)\*/g, '<em>$1</em>')
    .replace(/`([^`]+)`/g, '<code>$1</code>');

  const lines = html.split('\n');
  let out = '';
  let inList = false;

  for (const line of lines) {
    const bullet = line.match(/^\s*[-*]\s+(.*)$/);
    const num = line.match(/^\s*\d+\.\s+(.*)$/);
    if (bullet || num) {
      if (!inList) {
        out += '<ul>';
        inList = true;
      }
      out += `<li>${(bullet || num)[1]}</li>`;
    } else {
      if (inList) {
        out += '</ul>';
        inList = false;
      }
      if (line.trim()) out += `<p>${line}</p>`;
    }
  }
  if (inList) out += '</ul>';
  return out;
}

function switchTab(tabName) {
  state.activeTab = tabName;
  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.tab === tabName);
  });
  document.querySelectorAll('.tab-panel').forEach((panel) => {
    panel.classList.toggle('active', panel.id === `tab-${tabName}`);
  });
}

async function init() {
  bindEvents();
  await loadHealth();
  await loadProjects();
}

async function loadHealth() {
  try {
    const data = await api('/api/health');
    els.dbStatusBadge.textContent = data.database;
    els.dbChipSub.textContent = data.database;
    els.aiEngineTitle.textContent = data.aiEngine;
  } catch {
    els.dbStatusBadge.textContent = 'Offline';
  }
}

async function loadProjects(selectId = null) {
  const { projects } = await api('/api/projects');
  state.projects = projects;
  els.projectSelect.innerHTML = projects
    .map((p) => `<option value="${p.id}">${escapeHtml(p.name)}</option>`)
    .join('');

  const targetId = selectId || state.activeProjectId || projects[0]?.id;
  if (targetId) await selectProject(targetId);
}

async function selectProject(projectId) {
  state.activeProjectId = projectId;
  els.projectSelect.value = projectId;
  els.monitorBanner.classList.add('hidden');

  const project = state.projects.find((p) => p.id === projectId);
  if (project) {
    els.projectTitle.textContent = project.name;
    els.projectDesc.textContent = project.description;
    els.metaTimeline.textContent = project.timeline;
    els.metaStack.textContent = `⎇ ${project.techStack}`;
    els.metaTeam.textContent = `${project.teamSize} members`;
  }

  const [{ risks }, { messages }] = await Promise.all([
    api(`/api/projects/${projectId}/risks`),
    api(`/api/projects/${projectId}/mentor/messages`),
  ]);

  state.risks = risks;
  state.messages = messages;
  renderAll();
}

function renderAll() {
  renderMetrics();
  renderKanban();
  renderMessages();
  renderBlueprint();
}

function renderMetrics() {
  const total = state.risks.length;
  const unresolved = state.risks.filter((r) => r.status !== 'resolved');
  const resolved = state.risks.filter((r) => r.status === 'resolved');
  const criticalCount = unresolved.filter((r) => r.severity === 'Critical').length;

  const totalScore = unresolved.reduce((acc, r) => acc + r.score, 0);
  const riskIndex = unresolved.length
    ? Math.min(100, Math.round((totalScore / (unresolved.length * 25)) * 100))
    : 0;
  const resolvedPct = total ? Math.round((resolved.length / total) * 100) : 0;

  els.metaUnresolved.textContent = `${unresolved.length} unresolved risk${unresolved.length === 1 ? '' : 's'}`;
  els.statVelocity.textContent = `↗ ${resolvedPct}% resolved`;
  els.statTotalRisks.textContent = String(total);
  els.gaugePercent.textContent = `${riskIndex}%`;

  // SVG Ring (r=40 -> circumference = 251.2)
  const circumference = 251.2;
  const offset = circumference - (riskIndex / 100) * circumference;
  els.gaugeRing.style.strokeDashoffset = String(offset);
  els.gaugeRing.style.stroke =
    riskIndex >= 65 ? '#f43f5e' : riskIndex >= 40 ? '#f59e0b' : '#18e5d5';

  els.healthStatusPill.classList.remove('is-critical', 'is-elevated');
  if (criticalCount > 0 || riskIndex >= 65) {
    els.healthStatusPill.textContent = 'Critical Exposure';
    els.healthStatusPill.classList.add('is-critical');
  } else if (riskIndex >= 40 || unresolved.length > 0) {
    els.healthStatusPill.textContent = 'Active Watch';
    els.healthStatusPill.classList.add('is-elevated');
  } else {
    els.healthStatusPill.textContent = 'Healthy';
  }

  if (unresolved.length > 0) {
    els.bellBadge.textContent = String(unresolved.length);
    els.bellBadge.classList.remove('hidden');
  } else {
    els.bellBadge.classList.add('hidden');
  }

  els.heroMentorText.textContent = `${unresolved.length} unresolved risk${unresolved.length === 1 ? '' : 's'} synced`;
  els.mentorSyncSubtitle.textContent = `Synced with ${unresolved.length} unresolved risk(s) from Agent 1 — ask questions, learn concepts, or decide next steps.`;
}

function buildRiskCard(risk) {
  const stepsHtml = (risk.mitigations || [])
    .map(
      (step, idx) => `
      <label class="mit-check ${step.done ? 'done' : ''}">
        <input type="checkbox" data-risk-id="${risk.id}" data-step-idx="${idx}" ${step.done ? 'checked' : ''} />
        <span>${escapeHtml(step.text)}</span>
      </label>`
    )
    .join('');

  return `
    <article class="risk-item">
      <div class="risk-item-top">
        <h4>${escapeHtml(risk.title)}</h4>
        <span class="sev-pill sev-${risk.severity}">${risk.severity} • ${risk.score}/25</span>
      </div>
      <p>${escapeHtml(risk.description)}</p>
      <div class="mit-list">${stepsHtml}</div>
      <div class="risk-item-foot">
        <select class="mini-select" data-status-risk="${risk.id}">
          <option value="open" ${risk.status === 'open' ? 'selected' : ''}>Open</option>
          <option value="mitigating" ${risk.status === 'mitigating' ? 'selected' : ''}>Mitigating</option>
          <option value="resolved" ${risk.status === 'resolved' ? 'selected' : ''}>Resolved</option>
        </select>
        <div>
          <button class="ask-mini-btn" data-ask-mentor="${risk.id}">Ask Mentor</button>
          <button class="del-mini-btn" data-delete-risk="${risk.id}" title="Delete">✕</button>
        </div>
      </div>
    </article>`;
}

function renderKanban() {
  const q = state.searchQuery.trim().toLowerCase();
  const visible = q
    ? state.risks.filter((r) =>
        `${r.title} ${r.description} ${r.category} ${r.severity}`.toLowerCase().includes(q)
      )
    : state.risks;

  const open = visible.filter((r) => r.status === 'open');
  const mitigating = visible.filter((r) => r.status === 'mitigating');
  const resolved = visible.filter((r) => r.status === 'resolved');

  els.countOpen.textContent = String(open.length);
  els.countMitigating.textContent = String(mitigating.length);
  els.countResolved.textContent = String(resolved.length);
  els.countMessages.textContent = String(state.messages.length);

  els.colOpen.innerHTML = open.length
    ? open.map(buildRiskCard).join('')
    : `<div class="col-empty">No risks in open</div>`;

  els.colMitigating.innerHTML = mitigating.length
    ? mitigating.map(buildRiskCard).join('')
    : `<div class="col-empty">No risks mitigating</div>`;

  els.colResolved.innerHTML = resolved.length
    ? resolved.map(buildRiskCard).join('')
    : `<div class="col-empty">No risks resolved</div>`;

  // Column 4: Agent 2 Mentor Preview
  const lastMentor = [...state.messages].reverse().find((m) => m.role === 'mentor');
  if (lastMentor) {
    const steps = (lastMentor.nextSteps || [])
      .slice(0, 3)
      .map((s) => `<li>${escapeHtml(s)}</li>`)
      .join('');
    els.colMentorPreview.innerHTML = `
      <div class="mentor-preview-box">
        <strong>LATEST MENTOR GUIDANCE</strong>
        <div>${formatMarkdown(lastMentor.content)}</div>
        ${steps ? `<ul>${steps}</ul>` : ''}
      </div>`;
  } else {
    els.colMentorPreview.innerHTML = `<div class="col-empty">Ask Agent 2 Mentor for next steps</div>`;
  }
}

function renderBlueprint() {
  if (!state.risks.length) {
    els.blueprintList.innerHTML = `<div class="col-empty">No risks assessed yet. Use Auto-Scan or Assess Scenario.</div>`;
    return;
  }
  els.blueprintList.innerHTML = state.risks.map(buildRiskCard).join('');
}

function renderMessages() {
  if (!state.messages.length) {
    els.chatMessages.innerHTML = `<div class="col-empty">Ask Agent 2 anything about your project, technical concepts, or active risks.</div>`;
    return;
  }

  els.chatMessages.innerHTML = state.messages
    .map((m) => {
      const isUser = m.role === 'user';
      const stepsHtml =
        !isUser && m.nextSteps && m.nextSteps.length
          ? `<div class="next-steps-box">
              <div class="next-steps-title">⚡ Suggested Next Steps</div>
              <ul>${m.nextSteps.map((s) => `<li>${escapeHtml(s)}</li>`).join('')}</ul>
            </div>`
          : '';
      return `
        <div class="msg ${isUser ? 'msg-user' : 'msg-mentor'}">
          <div class="msg-meta">${isUser ? 'You' : `Agent 2 Mentor • ${escapeHtml(m.engine || 'ai')}`}</div>
          <div class="msg-body">${formatMarkdown(m.content)}</div>
          ${stepsHtml}
        </div>`;
    })
    .join('');

  els.chatMessages.scrollTop = els.chatMessages.scrollHeight;
}

async function runRiskAssessment(scenario = '') {
  if (!state.activeProjectId) return;
  els.statusLineText.textContent = scenario
    ? `Agent 1 is assessing "${scenario}"...`
    : 'Agent 1 is scanning project risks...';
  els.autoScanBtn.disabled = true;

  try {
    const { added, risks } = await api(`/api/projects/${state.activeProjectId}/risks/assess`, {
      method: 'POST',
      body: JSON.stringify({ scenario }),
    });
    state.risks = risks;
    if (scenario) els.scenarioInput.value = '';
    els.statusLineText.textContent = `Agent 1 added ${added.length} new risk(s) to the board.`;
    renderAll();
    if (state.activeTab === 'assess') switchTab('board');
  } catch (err) {
    alert(err.message);
  } finally {
    els.autoScanBtn.disabled = false;
  }
}

async function runRiskMonitor() {
  if (!state.activeProjectId) return;
  els.monitorBtn.disabled = true;
  els.statusLineText.textContent = 'Agent 1 is monitoring unresolved risks...';
  try {
    const { report, risks } = await api(`/api/projects/${state.activeProjectId}/risks/monitor`, {
      method: 'POST',
    });
    state.risks = risks;
    renderAll();

    els.monitorBanner.innerHTML = `
      <h4>
        <span>📡 Agent 1 Monitor — ${escapeHtml(report.statusLabel)} (Risk Score ${report.riskIndex}%)</span>
        <button class="btn-outline" onclick="this.closest('.monitor-alert').classList.add('hidden')">Dismiss</button>
      </h4>
      <p>${escapeHtml(report.summary)}</p>
      <ul>${(report.alerts || []).map((a) => `<li>${escapeHtml(a)}</li>`).join('')}</ul>
      <div class="monitor-priority">Priority Action: ${escapeHtml(report.priorityAction)}</div>
    `;
    els.monitorBanner.classList.remove('hidden');
    els.statusLineText.textContent = `Monitor complete: ${report.unresolvedCount} unresolved risk(s) checked.`;
  } catch (err) {
    alert(err.message);
  } finally {
    els.monitorBtn.disabled = false;
  }
}

async function sendChatMessage(text) {
  const message = text.trim();
  if (!message || !state.activeProjectId) return;

  const submitBtn = els.chatForm.querySelector('button');
  submitBtn.disabled = true;
  submitBtn.textContent = 'Thinking...';
  els.chatInput.value = '';

  state.messages.push({ role: 'user', content: message });
  renderMessages();

  try {
    const { userMessage, mentorMessage } = await api(
      `/api/projects/${state.activeProjectId}/mentor/chat`,
      {
        method: 'POST',
        body: JSON.stringify({ message }),
      }
    );
    state.messages.pop();
    state.messages.push(userMessage, mentorMessage);
    renderAll();
  } catch (err) {
    alert(err.message);
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = 'Send →';
  }
}

async function handleBoardDelegatedEvents(container) {
  container.addEventListener('change', async (e) => {
    if (e.target.matches('input[type="checkbox"]')) {
      const riskId = e.target.dataset.riskId;
      const idx = Number(e.target.dataset.stepIdx);
      const risk = state.risks.find((r) => r.id === riskId);
      if (!risk) return;
      risk.mitigations[idx].done = e.target.checked;
      const allDone = risk.mitigations.length > 0 && risk.mitigations.every((m) => m.done);
      const nextStatus = allDone
        ? 'resolved'
        : risk.status === 'open' && e.target.checked
        ? 'mitigating'
        : risk.status;

      const { risk: updated } = await api(`/api/risks/${riskId}`, {
        method: 'PATCH',
        body: JSON.stringify({ mitigations: risk.mitigations, status: nextStatus }),
      });
      state.risks = state.risks.map((r) => (r.id === riskId ? updated : r));
      renderAll();
    }

    if (e.target.matches('[data-status-risk]')) {
      const riskId = e.target.dataset.statusRisk;
      const { risk: updated } = await api(`/api/risks/${riskId}`, {
        method: 'PATCH',
        body: JSON.stringify({ status: e.target.value }),
      });
      state.risks = state.risks.map((r) => (r.id === riskId ? updated : r));
      renderAll();
    }
  });

  container.addEventListener('click', async (e) => {
    const askBtn = e.target.closest('[data-ask-mentor]');
    if (askBtn) {
      const risk = state.risks.find((r) => r.id === askBtn.dataset.askMentor);
      if (risk) {
        switchTab('mentor');
        sendChatMessage(
          `Explain how to solve "${risk.title}" (${risk.severity}, Score ${risk.score}/25) and suggest concrete next steps.`
        );
      }
      return;
    }

    const delBtn = e.target.closest('[data-delete-risk]');
    if (delBtn) {
      const riskId = delBtn.dataset.deleteRisk;
      await api(`/api/risks/${riskId}`, { method: 'DELETE' });
      state.risks = state.risks.filter((r) => r.id !== riskId);
      renderAll();
    }
  });
}

function bindEvents() {
  els.projectSelect.addEventListener('change', (e) => selectProject(e.target.value));

  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });

  els.topMentorBtn.addEventListener('click', () => switchTab('mentor'));
  els.heroMentorBar.addEventListener('click', () => switchTab('mentor'));
  els.openMentorTabBtn.addEventListener('click', () => switchTab('mentor'));
  els.quickAddRiskBtn.addEventListener('click', () => {
    switchTab('assess');
    els.scenarioInput.focus();
  });

  els.autoScanBtn.addEventListener('click', () => runRiskAssessment(''));
  els.assessAutoBtn2.addEventListener('click', () => runRiskAssessment(''));
  els.monitorBtn.addEventListener('click', runRiskMonitor);
  els.topMonitorBellBtn.addEventListener('click', runRiskMonitor);

  els.globalSearchInput.addEventListener('input', (e) => {
    state.searchQuery = e.target.value;
    renderKanban();
  });

  document.addEventListener('keydown', (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      els.globalSearchInput.focus();
    }
  });

  els.scenarioForm.addEventListener('submit', (e) => {
    e.preventDefault();
    const val = els.scenarioInput.value.trim();
    if (val) runRiskAssessment(val);
  });

  handleBoardDelegatedEvents(document.getElementById('tab-board'));
  handleBoardDelegatedEvents(els.blueprintList);

  els.chatForm.addEventListener('submit', (e) => {
    e.preventDefault();
    sendChatMessage(els.chatInput.value);
  });

  els.quickPrompts.addEventListener('click', (e) => {
    const btn = e.target.closest('.prompt-pill');
    if (btn) sendChatMessage(btn.dataset.prompt);
  });

  els.clearChatBtn.addEventListener('click', async () => {
    if (!state.activeProjectId) return;
    await api(`/api/projects/${state.activeProjectId}/mentor/messages`, { method: 'DELETE' });
    state.messages = [];
    renderAll();
  });

  const closeModal = () => els.projectModal.classList.add('hidden');
  els.newProjectBtn.addEventListener('click', () => els.projectModal.classList.remove('hidden'));
  els.closeModalBtn.addEventListener('click', closeModal);
  els.cancelModalBtn.addEventListener('click', closeModal);

  els.newProjectForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {
      name: document.getElementById('npName').value.trim(),
      description: document.getElementById('npDesc').value.trim(),
      techStack: document.getElementById('npStack').value.trim(),
      timeline: document.getElementById('npTimeline').value.trim(),
      teamSize: Number(document.getElementById('npTeam').value) || 3,
    };
    const { project } = await api('/api/projects', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    els.newProjectForm.reset();
    closeModal();
    await loadProjects(project.id);
  });
}

init();
