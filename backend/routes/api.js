const express = require('express');
const router = express.Router();
const { isDbConnected } = require('../config/db');
const store = require('../services/store');
const aiService = require('../services/aiService');

router.get('/health', (req, res) => {
  res.json({
    ok: true,
    database: isDbConnected() ? 'MongoDB Atlas' : 'In-Memory Store',
    aiEngine: aiService.getEngineName(),
  });
});

router.get('/projects', async (req, res) => {
  try {
    await store.ensureSeedProject();
    const projects = await store.listProjects();
    res.json({ projects });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.post('/projects', async (req, res) => {
  try {
    const { name, description, techStack, timeline, teamSize } = req.body;
    if (!name || !description) {
      return res.status(400).json({ error: 'Project name and description are required.' });
    }
    const project = await store.createProject({ name, description, techStack, timeline, teamSize });

    await store.createMessage({
      projectId: project.id,
      role: 'mentor',
      content: `Project **${project.name}** is ready! Start with **Step 1 (Agent 1)** to identify risks, then come here to **Step 2 (Agent 2)** whenever you want guidance or next steps.`,
      nextSteps: [
        'Run Agent 1 Auto-Scan to establish your baseline risk score',
        'Review critical & high severity mitigations first',
        'Ask Agent 2 to explain any technical trade-off',
      ],
      engine: 'system',
    });

    res.status(201).json({ project });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.get('/projects/:id/risks', async (req, res) => {
  try {
    const risks = await store.listRisks(req.params.id);
    res.json({ risks });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.post('/projects/:id/risks/assess', async (req, res) => {
  try {
    const project = await store.getProjectById(req.params.id);
    if (!project) return res.status(404).json({ error: 'Project not found' });

    const { scenario = '' } = req.body || {};
    const { risks: generated, engine } = await aiService.assessRisks(project, scenario);
    const saved = await store.createRisksBulk(project.id, generated);
    const allRisks = await store.listRisks(project.id);

    res.status(201).json({ added: saved, risks: allRisks, engine });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.post('/projects/:id/risks/monitor', async (req, res) => {
  try {
    const project = await store.getProjectById(req.params.id);
    if (!project) return res.status(404).json({ error: 'Project not found' });

    const risks = await store.listRisks(project.id);
    const report = await aiService.monitorRisks(project, risks);

    const now = new Date().toISOString();
    await Promise.all(
      risks
        .filter((r) => r.status !== 'resolved')
        .map((r) =>
          store.updateRisk(r.id, {
            lastMonitoredAt: now,
            monitorNote: r.score >= 16 ? 'Critical exposure flagged by Agent 1 Monitor' : r.monitorNote,
          })
        )
    );

    const updatedRisks = await store.listRisks(project.id);
    res.json({ report, risks: updatedRisks });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.patch('/risks/:riskId', async (req, res) => {
  try {
    const updated = await store.updateRisk(req.params.riskId, req.body || {});
    if (!updated) return res.status(404).json({ error: 'Risk not found' });
    res.json({ risk: updated });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.delete('/risks/:riskId', async (req, res) => {
  try {
    const deleted = await store.deleteRisk(req.params.riskId);
    if (!deleted) return res.status(404).json({ error: 'Risk not found' });
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.get('/projects/:id/mentor/messages', async (req, res) => {
  try {
    const messages = await store.listMessages(req.params.id);
    res.json({ messages });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.post('/projects/:id/mentor/chat', async (req, res) => {
  try {
    const project = await store.getProjectById(req.params.id);
    if (!project) return res.status(404).json({ error: 'Project not found' });

    const message = (req.body?.message || '').trim();
    if (!message) return res.status(400).json({ error: 'Message is required.' });

    const [risks, history] = await Promise.all([
      store.listRisks(project.id),
      store.listMessages(project.id),
    ]);

    const userMsg = await store.createMessage({
      projectId: project.id,
      role: 'user',
      content: message,
      engine: 'user',
    });

    const aiResult = await aiService.mentorReply(project, risks, history, message);

    const mentorMsg = await store.createMessage({
      projectId: project.id,
      role: 'mentor',
      content: aiResult.reply,
      nextSteps: aiResult.nextSteps,
      engine: aiResult.engine,
    });

    res.status(201).json({ userMessage: userMsg, mentorMessage: mentorMsg });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

router.delete('/projects/:id/mentor/messages', async (req, res) => {
  try {
    await store.clearMessages(req.params.id);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

module.exports = router;
