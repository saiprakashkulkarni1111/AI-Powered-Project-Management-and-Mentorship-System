const { GoogleGenAI } = require('@google/genai');

const MODEL = process.env.GEMINI_MODEL || 'gemini-3.8-flash';

function getGeminiClient() {
  const apiKey = (process.env.GEMINI_API_KEY || '').trim();
  if (!apiKey) return null;
  return new GoogleGenAI({ apiKey });
}

function getEngineName() {
  return getGeminiClient() ? MODEL : 'Local Smart Engine';
}

function parseJsonBlock(text) {
  if (!text) return null;
  const cleaned = text
    .replace(/^```(?:json)?\s*/i, '')
    .replace(/\s*```$/i, '')
    .trim();
  try {
    return JSON.parse(cleaned);
  } catch {
    const match = cleaned.match(/(\{[\s\S]*\}|\[[\s\S]*\])/);
    if (!match) return null;
    try {
      return JSON.parse(match[1]);
    } catch {
      return null;
    }
  }
}

async function assessRisks(project, scenario = '') {
  const client = getGeminiClient();

  if (client) {
    try {
      const prompt = scenario
        ? `Project: ${project.name} (${project.techStack}, timeline: ${project.timeline}, team: ${project.teamSize}).
Context: ${project.description}
Analyze this specific scenario/concern and return 2-3 concrete risks as JSON array:
"${scenario}"`
        : `Project: ${project.name} (${project.techStack}, timeline: ${project.timeline}, team: ${project.teamSize}).
Context: ${project.description}
Identify 3 high-signal project risks across different categories as JSON array.`;

      const interaction = await client.interactions.create({
        model: MODEL,
        system_instruction:
          'You are Agent 1 (Risk Assessment & Mitigation). Reply ONLY with a JSON array of objects: [{"title":string,"category":"Technical"|"Security"|"Schedule"|"Resource"|"Architecture"|"Compliance","description":string,"likelihood":1..5,"impact":1..5,"mitigations":[string,string,string]}]. Be concise.',
        input: prompt,
      });

      const parsed = parseJsonBlock(interaction.output_text);
      if (Array.isArray(parsed) && parsed.length > 0) {
        return { risks: parsed, engine: MODEL };
      }
    } catch (err) {
      console.warn('[AI Agent 1] Gemini fallback:', err.message);
    }
  }

  return { risks: heuristicAssessRisks(project, scenario), engine: 'local-engine' };
}

async function monitorRisks(project, risks) {
  const unresolved = risks.filter((r) => r.status !== 'resolved');
  const totalScore = unresolved.reduce((sum, r) => sum + r.score, 0);
  const riskIndex = unresolved.length
    ? Math.min(100, Math.round((totalScore / (unresolved.length * 25)) * 100))
    : 0;
  const criticalCount = unresolved.filter((r) => r.severity === 'Critical').length;
  const highCount = unresolved.filter((r) => r.severity === 'High').length;

  const client = getGeminiClient();
  if (client && unresolved.length > 0) {
    try {
      const compactList = unresolved
        .slice(0, 8)
        .map((r) => `- [${r.severity} ${r.score}/25 | ${r.status}] ${r.title}`)
        .join('\n');

      const interaction = await client.interactions.create({
        model: MODEL,
        system_instruction:
          'You are Agent 1 (Risk Monitor). Reply ONLY with JSON: {"statusLabel":"Healthy"|"Watch"|"Elevated"|"Critical","summary":string,"alerts":[string],"priorityAction":string}. Keep under 80 words.',
        input: `Project: ${project.name}\nUnresolved risks:\n${compactList}`,
      });

      const parsed = parseJsonBlock(interaction.output_text);
      if (parsed && parsed.summary) {
        return {
          ...parsed,
          riskIndex,
          unresolvedCount: unresolved.length,
          criticalCount,
          highCount,
          engine: MODEL,
        };
      }
    } catch (err) {
      console.warn('[AI Agent 1 Monitor] Gemini fallback:', err.message);
    }
  }

  let statusLabel = 'Healthy';
  if (criticalCount > 0 || riskIndex >= 65) statusLabel = 'Critical';
  else if (highCount > 0 || riskIndex >= 40) statusLabel = 'Elevated';
  else if (unresolved.length > 0) statusLabel = 'Watch';

  const topRisk = unresolved[0];
  const alerts = [];
  if (criticalCount > 0) {
    alerts.push(`${criticalCount} Critical risk(s) require immediate mitigation before release.`);
  }
  const staleOpen = unresolved.filter((r) => r.status === 'open' && r.score >= 10);
  if (staleOpen.length > 0) {
    alerts.push(`${staleOpen.length} high-severity risk(s) have not started mitigation yet.`);
  }
  if (unresolved.length === 0) {
    alerts.push('All identified risks are resolved. Keep monitoring on scope changes.');
  }

  return {
    statusLabel,
    riskIndex,
    unresolvedCount: unresolved.length,
    criticalCount,
    highCount,
    summary: topRisk
      ? `Monitoring ${unresolved.length} unresolved risk(s) for ${project.name}. Top exposure is "${topRisk.title}" (Score ${topRisk.score}/25).`
      : `All risks for ${project.name} are resolved. Risk posture is clear.`,
    alerts,
    priorityAction: topRisk
      ? `Move "${topRisk.title}" to mitigating and complete: ${topRisk.mitigations[0]?.text || 'first mitigation step'}.`
      : 'Run a fresh risk scan whenever architecture or deadlines shift.',
    engine: 'local-engine',
  };
}

async function mentorReply(project, risks, history, userMessage) {
  const unresolved = risks.filter((r) => r.status !== 'resolved');
  const riskSnapshot =
    unresolved.length > 0
      ? unresolved
          .slice(0, 5)
          .map((r) => `${r.title} (${r.severity}, ${r.score}/25, ${r.status})`)
          .join('; ')
      : 'No unresolved risks';

  const client = getGeminiClient();
  if (client) {
    try {
      const recentTurns = history
        .slice(-6)
        .map((m) => `${m.role === 'user' ? 'User' : 'Mentor'}: ${m.content}`)
        .join('\n');

      const interaction = await client.interactions.create({
        model: MODEL,
        system_instruction:
          'You are Agent 2 (Conversational Mentor): concise, supportive, technically sharp. Answer questions, explain concepts clearly, help decide trade-offs, and connect advice to active project risks. Reply ONLY with JSON: {"reply":string,"nextSteps":[string,string,string]}. Use clean markdown in reply.',
        input: `Project: ${project.name} | Stack: ${project.techStack} | Timeline: ${project.timeline} | Team: ${project.teamSize}
Description: ${project.description}
Active Unresolved Risks (from Agent 1): ${riskSnapshot}
Recent Chat:
${recentTurns}
User: ${userMessage}`,
      });

      const parsed = parseJsonBlock(interaction.output_text);
      if (parsed && parsed.reply) {
        return {
          reply: parsed.reply,
          nextSteps: Array.isArray(parsed.nextSteps) ? parsed.nextSteps.slice(0, 4) : [],
          engine: MODEL,
        };
      }
    } catch (err) {
      console.warn('[AI Agent 2] Gemini fallback:', err.message);
    }
  }

  return heuristicMentorReply(project, unresolved, userMessage);
}

function heuristicAssessRisks(project, scenario) {
  const text = `${project.name} ${project.description} ${project.techStack} ${scenario}`.toLowerCase();
  const candidates = [];

  if (scenario.trim()) {
    const isSecurity = /auth|jwt|token|secret|xss|sql|inject|payment|webhook|cors|api key|encrypt/.test(text);
    const isPerf = /scale|latency|slow|cache|index|db|mongo|memory|timeout|queue|load/.test(text);
    const isSchedule = /deadline|delay|week|sprint|scope|launch|deliver/.test(text);

    candidates.push({
      title: isSecurity
        ? 'Security & Input Validation Exposure'
        : isPerf
        ? 'Database & Throughput Bottleneck'
        : isSchedule
        ? 'Delivery Timeline & Scope Compression'
        : `Scenario Risk: ${scenario.trim().slice(0, 52)}`,
      category: isSecurity ? 'Security' : isPerf ? 'Technical' : isSchedule ? 'Schedule' : 'Architecture',
      description: `Targeted assessment for "${scenario.trim()}" within ${project.name} (${project.techStack}).`,
      likelihood: isSecurity || isSchedule ? 4 : 3,
      impact: isSecurity ? 5 : 4,
      mitigations: [
        'Define strict acceptance & failure-mode tests for this scenario',
        'Add structured logging, rate limits, and graceful error handling',
        'Review edge cases with Agent 2 (Mentor) before merging to main',
      ],
    });

    candidates.push({
      title: 'Missing Observability & Rollback Guardrails',
      category: 'Architecture',
      description: 'Without health metrics and rollback plans, regressions in this area take longer to detect and recover.',
      likelihood: 3,
      impact: 4,
      mitigations: [
        'Add request latency + error-rate alerts on critical endpoints',
        'Use feature flags or staged rollout for risky changes',
        'Document a 5-minute rollback checklist',
      ],
    });
    return candidates;
  }

  if (/auth|login|user|payment|api|stripe|jwt/.test(text)) {
    candidates.push({
      title: 'Authentication & API Abuse Surface',
      category: 'Security',
      description: 'Public endpoints without strict rate limiting, schema validation, and token expiry checks invite abuse.',
      likelihood: 4,
      impact: 5,
      mitigations: [
        'Validate all request payloads with strict schemas and sanitize inputs',
        'Enforce rate limiting and short-lived tokens with rotation',
        'Audit environment secrets and never expose keys client-side',
      ],
    });
  }

  if (/mongo|atlas|database|sql|data|inventory|real-time/.test(text)) {
    candidates.push({
      title: 'Data Consistency & Query Latency Drift',
      category: 'Technical',
      description: `Growing collections in ${project.techStack} can cause slow queries or stale writes under concurrent traffic.`,
      likelihood: 4,
      impact: 4,
      mitigations: [
        'Create compound indexes matching your top read/sort patterns',
        'Use atomic updates or transactions for multi-step state mutations',
        'Enable MongoDB Atlas slow-query profiler and connection pooling',
      ],
    });
  }

  candidates.push({
    title: `Timeline Pressure (${project.timeline}, Team of ${project.teamSize})`,
    category: 'Schedule',
    description: 'Integration testing and deployment hardening often compress at the end of a fixed sprint window.',
    likelihood: 3,
    impact: 4,
    mitigations: [
      'Lock MVP features early and cut non-essential polish to Phase 2',
      'Automate smoke tests and CI checks from week 1',
      'Reserve 20% buffer time for bug triage and load testing',
    ],
  });

  if (candidates.length < 3) {
    candidates.push({
      title: 'Single-Point Dependency & Error Recovery Gaps',
      category: 'Architecture',
      description: 'External API or third-party service timeouts can cascade into full app outages without fallbacks.',
      likelihood: 3,
      impact: 4,
      mitigations: [
        'Wrap external calls with timeouts, retries, and circuit breakers',
        'Provide graceful degraded responses when third-party APIs fail',
        'Log correlation IDs across frontend and Express routes',
      ],
    });
  }

  return candidates.slice(0, 3);
}

function heuristicMentorReply(project, unresolved, userMessage) {
  const q = userMessage.toLowerCase();
  const topRisk = unresolved[0];

  if (/next step|what should i do|roadmap|plan|priorit/.test(q)) {
    const steps = unresolved.slice(0, 3).map((r) => `Mitigate [${r.severity}] ${r.title}: ${r.mitigations[0]?.text || 'review controls'}`);
    if (steps.length === 0) {
      steps.push('Run an Agent 1 Risk Scan for your next milestone', 'Write integration tests for core API routes', 'Verify MongoDB Atlas indexes and .env security');
    }
    return {
      reply: `Here is your prioritized action plan for **${project.name}** (${project.timeline} timeline):\n\n1. **Tackle Highest Risk First:** ${
        topRisk
          ? `Focus on **${topRisk.title}** (Score **${topRisk.score}/25**). Completing its mitigation reduces your highest exposure.`
          : 'Your risk board is clean — focus on shipping and automated tests.'
      }\n2. **Keep Scope Tight:** With a team of **${project.teamSize}**, ship the core end-to-end flow on \`${project.techStack}\` before adding secondary features.\n3. **Verify Persistence:** Confirm your MongoDB Atlas indexes and error boundaries before demoing.`,
      nextSteps: steps,
      engine: 'local-engine',
    };
  }

  if (/explain|what is|how does|concept|idempoten|index|trade-?off|architect/.test(q)) {
    return {
      reply: `Great technical question for **${project.name}**!\n\n- **Core Principle:** Design for *predictable failure* and *fast reads*. In \`${project.techStack}\`, keep Express routes thin (validation → service → MongoDB model) so business logic is easy to test.\n- **Risk Connection:** ${
        topRisk
          ? `This directly relates to **${topRisk.title}** (${topRisk.severity}). Applying clean state transitions and validation prevents cascading bugs.`
          : 'Clean separation of concerns keeps future risks low.'
      }\n- **Practical Tip:** Always validate inputs at the API boundary, use atomic DB operations for shared state, and return structured JSON error codes.`,
      nextSteps: [
        'Separate route handlers from service logic in Express',
        'Add schema validation on POST/PATCH endpoints',
        topRisk ? `Check off step 1 on "${topRisk.title}"` : 'Run a fresh risk assessment after implementing',
      ],
      engine: 'local-engine',
    };
  }

  if (/decide|decision|choose|vs|should i|option/.test(q)) {
    return {
      reply: `Let's make a clear decision for **${project.name}**:\n\n- **Option A (Fastest to Ship):** Use built-in primitives in \`${project.techStack}\`, keep architecture modular, and avoid premature microservices.\n- **Option B (Max Scale Later):** Add async queues/caching once traffic metrics prove a bottleneck.\n\n**Mentor Recommendation:** Pick **Option A** for your **${project.timeline}** window, while enforcing clean interfaces so you can swap components later without rewriting core logic.`,
      nextSteps: [
        'Write down the 2 non-negotiable requirements for this decision',
        'Choose the simplest solution that satisfies them within your timeline',
        'Log any remaining technical debt as a tracked risk in Agent 1',
      ],
      engine: 'local-engine',
    };
  }

  return {
    reply: `I am tracking **${project.name}** (\`${project.techStack}\`) alongside **${unresolved.length} unresolved risk(s)**.\n\nRegarding *"${userMessage}"*:\n- ${
      topRisk
        ? `Watch how this interacts with your top open risk: **${topRisk.title}** (Score **${topRisk.score}/25**).`
        : 'Your current risk queue is clear.'
    }\n- Break the problem into a small verifiable slice, test the happy + failure path, and update your risk checklist as you go.\n\n*(Tip: Add a \`GEMINI_API_KEY\` in \`.env\` anytime to upgrade both agents to live \`${MODEL}\` reasoning.)*`,
    nextSteps: [
      topRisk ? `Address "${topRisk.title}" (${topRisk.severity})` : 'Run Agent 1 Auto-Scan on your new feature',
      'Ask me "Compare two approaches for ..." to make a trade-off decision',
      'Click Monitor Unresolved Risks after completing a mitigation step',
    ],
    engine: 'local-engine',
  };
}

module.exports = {
  getEngineName,
  assessRisks,
  monitorRisks,
  mentorReply,
};
