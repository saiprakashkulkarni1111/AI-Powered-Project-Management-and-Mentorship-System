import React, { useEffect, useState } from 'react';
import { CheckCircle2, Plus, Save, Sparkles, Trash2, UserPlus, Users } from 'lucide-react';
import { Badge } from '../../common/Badge';

export const TeamInformationPanel = ({
  project,
  members = [],
  onSaveTeam,
  onGenerateAiPlan,
  onPlanGenerated,
}) => {
  const [teamRows, setTeamRows] = useState([]);
  const [saving, setSaving] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [statusMessage, setStatusMessage] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    setTeamRows(
      (members || []).map((m) => ({
        id: m.id,
        name: m.name || '',
        email: m.email || '',
        role: m.role || 'team member',
        skillsText: Array.isArray(m.skills) ? m.skills.join(', ') : '',
        responsibility: m.responsibility || '',
        is_account_user: Boolean(m.is_account_user),
      }))
    );
  }, [members]);

  const updateRow = (idx, field, value) => {
    setTeamRows((prev) => prev.map((r, i) => (i === idx ? { ...r, [field]: value } : r)));
  };

  const addMemberRow = () => {
    setTeamRows((prev) => [
      ...prev,
      {
        id: `member-${Date.now()}-${prev.length + 1}`,
        name: '',
        email: '',
        role: 'team member',
        skillsText: '',
        responsibility: '',
        is_account_user: false,
      },
    ]);
  };

  const removeMemberRow = (idx) => {
    if (teamRows.length <= 1) return;
    setTeamRows((prev) => prev.filter((_, i) => i !== idx));
  };

  const buildTeamPayload = () =>
    teamRows
      .filter((r) => r.name.trim())
      .map((r) => ({
        id: r.id,
        name: r.name.trim(),
        email: r.email.trim(),
        role: r.role.trim() || 'team member',
        skills: r.skillsText
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        responsibility: r.responsibility.trim(),
      }));

  const handleSave = async (e) => {
    e.preventDefault();
    const cleaned = buildTeamPayload();
    if (cleaned.length === 0) {
      setError('At least one team member (1-member solo or multi-member) is required.');
      return;
    }
    setSaving(true);
    setError('');
    setStatusMessage('');
    try {
      await onSaveTeam({ team_members: cleaned });
      setStatusMessage(
        `Saved ${cleaned.length}-member team profile and skills to MongoDB. Tasks will allocate cleanly using these skills.`
      );
    } catch (err) {
      setError(err.message || 'Failed to save team details.');
    } finally {
      setSaving(false);
    }
  };

  const handleSaveAndGenerate = async () => {
    const cleaned = buildTeamPayload();
    if (cleaned.length === 0) {
      setError('Add at least one team member before generating the plan.');
      return;
    }
    setGenerating(true);
    setError('');
    setStatusMessage('');
    try {
      await onSaveTeam({ team_members: cleaned });
      const teamSkillsMap = {};
      cleaned.forEach((m) => {
        teamSkillsMap[m.id] = m.skills;
      });
      const res = await onGenerateAiPlan({
        title: project?.title,
        description: project?.description,
        objectives: project?.objectives || [],
        expected_outcome: project?.expected_outcome || '',
        technology_stack: project?.technology_stack || [],
        start_date: project?.start_date,
        deadline: project?.deadline,
        duration_weeks: project?.total_weeks || 6,
        team_skills: teamSkillsMap,
        mode: 'full',
      });
      setStatusMessage(
        `${res?.message || 'Plan generated using team skills.'}${
          res?.model_used ? ` (Model: ${res.model_used})` : ''
        }`
      );
      if (onPlanGenerated) onPlanGenerated();
    } catch (err) {
      setError(err.message || 'Failed to generate AI plan from team details.');
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="glass-panel rounded-2xl p-6 border-white/[0.08] space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-white/[0.06]">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#14B8A6]/15 border border-[#14B8A6]/35 flex items-center justify-center shrink-0">
              <Users className="w-5 h-5 text-[#14B8A6]" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                Team Information &amp; Member Skills
                <Badge variant="teal" size="xs">
                  Team Size: {teamRows.length} {teamRows.length === 1 ? '(Solo)' : 'Members'}
                </Badge>
              </h3>
              <p className="text-xs text-[#94A3B8] mt-0.5">
                Enter team member names, existing skills, and optional roles or responsibilities.
                Groq AI allocates tasks solely using these existing skills—solo 1-member projects are
                fully supported.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={addMemberRow}
            className="px-3.5 py-2 rounded-xl bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 text-[#00F2FE] border border-[#00F2FE]/35 text-xs font-semibold flex items-center gap-1.5 shrink-0 w-fit"
          >
            <UserPlus className="w-3.5 h-3.5" />
            <span>Add Team Member</span>
          </button>
        </div>

        <form onSubmit={handleSave} className="space-y-3.5">
          {teamRows.map((row, idx) => (
            <div
              key={row.id}
              className="p-4 rounded-xl bg-white/[0.02] border border-white/[0.08] space-y-3"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-[10px] font-mono-tabular px-2 py-0.5 rounded bg-white/[0.06] text-[#CBD5E1]">
                    Member #{idx + 1}
                  </span>
                  {row.is_account_user && (
                    <Badge variant="glacier" size="xs">
                      Linked Account
                    </Badge>
                  )}
                </div>
                {teamRows.length > 1 && !row.is_account_user && (
                  <button
                    type="button"
                    onClick={() => removeMemberRow(idx)}
                    title="Remove team member"
                    className="p-1.5 rounded-lg bg-white/[0.04] hover:bg-[#F43F5E]/20 text-[#CBD5E1] hover:text-[#F43F5E]"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="space-y-1">
                  <label className="text-[11px] text-[#CBD5E1]">Member Name *</label>
                  <input
                    required
                    value={row.name}
                    onChange={(e) => updateRow(idx, 'name', e.target.value)}
                    placeholder="e.g. Alex Rivera"
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-[11px] text-[#CBD5E1]">Role (optional)</label>
                  <input
                    value={row.role}
                    onChange={(e) => updateRow(idx, 'role', e.target.value)}
                    placeholder="e.g. Backend Engineer / Solo Dev"
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-[11px] text-[#CBD5E1]">Responsibility (optional)</label>
                  <input
                    value={row.responsibility}
                    onChange={(e) => updateRow(idx, 'responsibility', e.target.value)}
                    placeholder="e.g. REST APIs & MongoDB Schema"
                    className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                  />
                </div>
              </div>

              <div className="space-y-1">
                <label className="text-[11px] text-[#CBD5E1]">
                  Existing Technical Skills (comma-separated, used for task allocation)
                </label>
                <input
                  value={row.skillsText}
                  onChange={(e) => updateRow(idx, 'skillsText', e.target.value)}
                  placeholder="e.g. Python, Flask, React, MongoDB, Tailwind CSS"
                  className="w-full text-xs px-3 py-2 rounded-lg glass-input"
                />
              </div>
            </div>
          ))}

          {statusMessage && (
            <div className="p-3 rounded-xl bg-[#10B981]/10 border border-[#10B981]/30 text-xs text-[#6EE7B7] flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>{statusMessage}</span>
            </div>
          )}
          {error && (
            <div className="p-3 rounded-xl bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-xs text-[#FDA4AF]">
              {error}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-end gap-2.5 pt-2 border-t border-white/[0.06]">
            <button
              type="submit"
              disabled={saving || generating}
              className="px-4 py-2 rounded-xl bg-[#14B8A6]/20 hover:bg-[#14B8A6]/30 text-[#14B8A6] border border-[#14B8A6]/40 text-xs font-semibold flex items-center gap-1.5 disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              <span>{saving ? 'Saving Team...' : 'Save Team Details'}</span>
            </button>

            <button
              type="button"
              disabled={saving || generating}
              onClick={handleSaveAndGenerate}
              className="px-4 py-2 rounded-xl bg-[#FF6B00] hover:bg-[#FF8533] text-[#06070B] text-xs font-bold flex items-center gap-1.5 disabled:opacity-50"
            >
              <Sparkles className={`w-3.5 h-3.5 ${generating ? 'animate-spin' : ''}`} />
              <span>
                {generating ? 'Generating Plan...' : 'Save & Generate Plan with Groq AI'}
              </span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
