const crypto = require('crypto');
const { isDbConnected } = require('../config/db');
const Project = require('../models/Project');
const Risk = require('../models/Risk');
const Message = require('../models/Message');

const mem = {
  projects: [],
  risks: [],
  messages: [],
};

function newId() {
  return crypto.randomBytes(12).toString('hex');
}

function normalizeId(doc) {
  if (!doc) return null;
  const obj = typeof doc.toObject === 'function' ? doc.toObject() : { ...doc };
  obj.id = String(obj._id || obj.id);
  return obj;
}

function computeSeverity(score) {
  if (score >= 16) return 'Critical';
  if (score >= 10) return 'High';
  if (score >= 5) return 'Medium';
  return 'Low';
}

async function ensureSeedProject() {
  const existing = await listProjects();
  if (existing.length > 0) return existing[0];

  const demo = await createProject({
    name: 'E-Commerce AI Checkout Platform',
    description:
      'Building a scalable customer checkout & inventory platform with payment webhooks, real-time stock locking, JWT auth, and analytics.',
    techStack: 'HTML/CSS/JS, Node.js, Express, MongoDB Atlas, Stripe',
    timeline: '6 weeks',
    teamSize: 4,
  });

  await createRisksBulk(demo.id, [
    {
      title: 'Payment Webhook Replay & Race Conditions',
      category: 'Security',
      description:
        'Duplicate payment gateway webhooks or concurrent checkout requests could double-charge users or oversell limited inventory.',
      likelihood: 4,
      impact: 5,
      score: 20,
      severity: 'Critical',
      status: 'open',
      mitigations: [
        { text: 'Verify HMAC webhook signatures and reject stale timestamps', done: false },
        { text: 'Store idempotency keys in MongoDB with a unique index', done: false },
        { text: 'Use atomic conditional updates ($gte stock check) for inventory', done: false },
      ],
    },
    {
      title: 'Unindexed MongoDB Queries Under Load',
      category: 'Technical',
      description:
        'Order history and product search queries without compound indexes will degrade p95 latency as collections grow.',
      likelihood: 4,
      impact: 3,
      score: 12,
      severity: 'High',
      status: 'mitigating',
      mitigations: [
        { text: 'Add compound indexes on { userId: 1, createdAt: -1 }', done: true },
        { text: 'Run explain("executionStats") on top 5 endpoints', done: false },
      ],
    },
    {
      title: 'Scope Creep on Custom Analytics Dashboard',
      category: 'Schedule',
      description:
        'Adding real-time BI charts during MVP sprint risks delaying core checkout launch within the 6-week timeline.',
      likelihood: 3,
      impact: 3,
      score: 9,
      severity: 'Medium',
      status: 'open',
      mitigations: [
        { text: 'Freeze MVP scope and defer custom BI exports to Phase 2', done: false },
        { text: 'Ship basic daily order summary metrics first', done: false },
      ],
    },
  ]);

  await createMessage({
    projectId: demo.id,
    role: 'mentor',
    content:
      'Welcome! I am **Agent 2 (Conversational Mentor)**. I can see your project details and all unresolved risks from **Agent 1**. Ask me any question, click a quick prompt, or click **Ask Mentor** on any risk card above!',
    nextSteps: [
      'Review your Critical payment webhook risk in Step 1',
      'Set up idempotency keys before testing checkout flows',
      'Ask me to explain atomic inventory locking in MongoDB',
    ],
    engine: 'system',
  });

  return demo;
}

async function listProjects() {
  if (isDbConnected()) {
    const docs = await Project.find().sort({ createdAt: 1 });
    return docs.map(normalizeId);
  }
  return mem.projects.map(normalizeId);
}

async function getProjectById(id) {
  if (isDbConnected()) {
    const doc = await Project.findById(id);
    return normalizeId(doc);
  }
  return normalizeId(mem.projects.find((p) => p.id === String(id)));
}

async function createProject(data) {
  if (isDbConnected()) {
    const doc = await Project.create(data);
    return normalizeId(doc);
  }
  const now = new Date().toISOString();
  const project = {
    id: newId(),
    name: data.name,
    description: data.description,
    techStack: data.techStack || 'HTML/CSS/JS, Node.js, Express, MongoDB Atlas',
    timeline: data.timeline || '4 weeks',
    teamSize: Number(data.teamSize) || 3,
    createdAt: now,
    updatedAt: now,
  };
  mem.projects.push(project);
  return normalizeId(project);
}

async function listRisks(projectId) {
  if (isDbConnected()) {
    const docs = await Risk.find({ projectId }).sort({ score: -1, createdAt: -1 });
    return docs.map(normalizeId);
  }
  return mem.risks
    .filter((r) => r.projectId === String(projectId))
    .sort((a, b) => b.score - a.score)
    .map(normalizeId);
}

async function createRisksBulk(projectId, risks) {
  const prepared = risks.map((r) => {
    const likelihood = Math.min(5, Math.max(1, Number(r.likelihood) || 3));
    const impact = Math.min(5, Math.max(1, Number(r.impact) || 3));
    const score = likelihood * impact;
    const severity = computeSeverity(score);
    const mitigations = (r.mitigations || []).map((m) =>
      typeof m === 'string' ? { text: m, done: false } : { text: m.text, done: Boolean(m.done) }
    );
    return {
      projectId,
      title: r.title,
      category: r.category || 'Technical',
      description: r.description,
      likelihood,
      impact,
      score,
      severity,
      status: r.status || 'open',
      mitigations,
      monitorNote: r.monitorNote || '',
      lastMonitoredAt: r.lastMonitoredAt || null,
    };
  });

  if (isDbConnected()) {
    const docs = await Risk.insertMany(prepared);
    return docs.map(normalizeId);
  }

  const now = new Date().toISOString();
  const inserted = prepared.map((item) => {
    const row = { ...item, id: newId(), projectId: String(projectId), createdAt: now, updatedAt: now };
    mem.risks.push(row);
    return normalizeId(row);
  });
  return inserted;
}

async function updateRisk(riskId, patch) {
  if (isDbConnected()) {
    const existing = await Risk.findById(riskId);
    if (!existing) return null;
    if (patch.likelihood !== undefined) existing.likelihood = Math.min(5, Math.max(1, Number(patch.likelihood)));
    if (patch.impact !== undefined) existing.impact = Math.min(5, Math.max(1, Number(patch.impact)));
    existing.score = existing.likelihood * existing.impact;
    existing.severity = computeSeverity(existing.score);
    if (patch.status !== undefined) existing.status = patch.status;
    if (patch.mitigations !== undefined) existing.mitigations = patch.mitigations;
    if (patch.monitorNote !== undefined) existing.monitorNote = patch.monitorNote;
    if (patch.lastMonitoredAt !== undefined) existing.lastMonitoredAt = patch.lastMonitoredAt;
    await existing.save();
    return normalizeId(existing);
  }

  const idx = mem.risks.findIndex((r) => r.id === String(riskId));
  if (idx === -1) return null;
  const target = mem.risks[idx];
  if (patch.likelihood !== undefined) target.likelihood = Math.min(5, Math.max(1, Number(patch.likelihood)));
  if (patch.impact !== undefined) target.impact = Math.min(5, Math.max(1, Number(patch.impact)));
  target.score = target.likelihood * target.impact;
  target.severity = computeSeverity(target.score);
  if (patch.status !== undefined) target.status = patch.status;
  if (patch.mitigations !== undefined) target.mitigations = patch.mitigations;
  if (patch.monitorNote !== undefined) target.monitorNote = patch.monitorNote;
  if (patch.lastMonitoredAt !== undefined) target.lastMonitoredAt = patch.lastMonitoredAt;
  target.updatedAt = new Date().toISOString();
  return normalizeId(target);
}

async function deleteRisk(riskId) {
  if (isDbConnected()) {
    const res = await Risk.findByIdAndDelete(riskId);
    return Boolean(res);
  }
  const before = mem.risks.length;
  mem.risks = mem.risks.filter((r) => r.id !== String(riskId));
  return mem.risks.length < before;
}

async function listMessages(projectId) {
  if (isDbConnected()) {
    const docs = await Message.find({ projectId }).sort({ createdAt: 1 }).limit(100);
    return docs.map(normalizeId);
  }
  return mem.messages.filter((m) => m.projectId === String(projectId)).map(normalizeId);
}

async function createMessage(data) {
  if (isDbConnected()) {
    const doc = await Message.create(data);
    return normalizeId(doc);
  }
  const msg = {
    id: newId(),
    projectId: String(data.projectId),
    role: data.role,
    content: data.content,
    nextSteps: data.nextSteps || [],
    engine: data.engine || 'local',
    createdAt: new Date().toISOString(),
  };
  mem.messages.push(msg);
  return normalizeId(msg);
}

async function clearMessages(projectId) {
  if (isDbConnected()) {
    await Message.deleteMany({ projectId });
    return;
  }
  mem.messages = mem.messages.filter((m) => m.projectId !== String(projectId));
}

module.exports = {
  ensureSeedProject,
  listProjects,
  getProjectById,
  createProject,
  listRisks,
  createRisksBulk,
  updateRisk,
  deleteRisk,
  listMessages,
  createMessage,
  clearMessages,
  computeSeverity,
};
