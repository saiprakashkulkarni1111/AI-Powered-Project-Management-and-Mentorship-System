import React from 'react';
import { createPortal } from 'react-dom';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertTriangle,
  ExternalLink,
  FileText,
  FolderKanban,
  Github,
  Globe,
  GraduationCap,
  Linkedin,
  LoaderCircle,
  Lock,
  Mail,
  MapPin,
  Phone,
  RefreshCw,
  Sparkles,
  X,
  Zap
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { Badge } from '../common/Badge';
import {
  formatSemester,
  getResumeVisibilityMeta,
  isSafeHttpUrl
} from '../common/StudentProfileFields';

const accentRingClasses = {
  cyan: 'bg-[#00F2FE]/12 text-[#00F2FE] border-[#00F2FE]/45',
  emerald: 'bg-[#10B981]/12 text-[#10B981] border-[#10B981]/45',
  amber: 'bg-[#F59E0B]/12 text-[#F59E0B] border-[#F59E0B]/45',
  violet: 'bg-violet-400/12 text-violet-300 border-violet-400/45',
  pink: 'bg-[#FF007F]/12 text-[#FF4D9D] border-[#FF007F]/45'
};

const DetailField = ({ label, value, mono = false }) => (
  <div className="min-w-0">
    <span className="block text-[10px] uppercase tracking-wider text-[#94A3B8]">
      {label}
    </span>
    <span
      className={`mt-0.5 block break-words text-xs text-[#F1F5F9] ${
        mono ? 'font-mono-tabular' : ''
      }`}
    >
      {value || 'Not provided'}
    </span>
  </div>
);

const SectionCard = ({ icon: Icon, title, accent = 'cyan', badge = null, children }) => (
  <section className="glass-panel rounded-2xl border border-white/[0.08] p-4 space-y-3.5">
    <div className="flex items-center justify-between gap-2 pb-2.5 border-b border-white/[0.06]">
      <div className="flex items-center gap-2.5">
        <span
          className={`flex h-7 w-7 items-center justify-center rounded-lg border ${
            accent === 'teal'
              ? 'border-[#14B8A6]/30 bg-[#14B8A6]/10 text-[#14B8A6]'
              : accent === 'orange'
                ? 'border-[#FF6B00]/30 bg-[#FF6B00]/10 text-[#FF8533]'
                : 'border-[#00F2FE]/30 bg-[#00F2FE]/10 text-[#00F2FE]'
          }`}
        >
          <Icon className="h-3.5 w-3.5" strokeWidth={1.6} />
        </span>
        <h3 className="text-xs font-semibold uppercase tracking-wider text-white">
          {title}
        </h3>
      </div>
      {badge}
    </div>
    {children}
  </section>
);

const statusVariant = (project) => {
  if ((project.high_risk_count || 0) > 0) return 'coral';
  if (project.progress_assessment === 'Delayed') return 'coral';
  if (project.progress_assessment === 'At Risk') return 'amber';
  return 'teal';
};

export const StudentDetailModal = () => {
  const {
    selectedStudentDetailId,
    selectedStudentDetail,
    studentDetailLoading,
    studentDetailError,
    refreshStudentDetail,
    closeStudentDetail,
    liveSyncConnected
  } = useApp();

  const isOpen = Boolean(selectedStudentDetailId);
  const student = selectedStudentDetail?.student || null;
  const projects = selectedStudentDetail?.projects || [];
  const tokenTotals = selectedStudentDetail?.token_totals || {};

  const initials = (student?.name || 'S')
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase();
  const avatarClass =
    accentRingClasses[student?.avatar_accent] || accentRingClasses.cyan;
  const visibilityMeta = getResumeVisibilityMeta(student?.resume_visibility);
  const VisibilityIcon = visibilityMeta.icon;
  const visibilityVariant =
    student?.resume_visibility === 'public'
      ? 'green'
      : student?.resume_visibility === 'private'
        ? 'coral'
        : 'cyan';
  const canOpenResume = isSafeHttpUrl(student?.resume_url);

  return createPortal(
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-[85] !m-0 flex items-center justify-center bg-black/75 p-4 backdrop-blur-md"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) closeStudentDetail();
          }}
        >
          <motion.section
            role="dialog"
            aria-modal="true"
            aria-labelledby="student-detail-title"
            initial={{ opacity: 0, y: 14, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.98 }}
            className="glass-modal flex w-full max-w-5xl max-h-[92vh] flex-col overflow-hidden rounded-2xl border border-white/[0.14] shadow-2xl"
          >
            {/* Header */}
            <div className="flex flex-wrap items-start justify-between gap-4 border-b border-white/[0.08] bg-white/[0.02] px-6 py-4">
              <div className="flex items-center gap-3.5 min-w-0">
                <div
                  className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border text-sm font-bold ${avatarClass}`}
                >
                  {initials}
                </div>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2
                      id="student-detail-title"
                      className="truncate text-base font-bold text-white"
                    >
                      {student?.name || 'Student Details'}
                    </h2>
                    {student?.usn && (
                      <Badge variant="cyan" size="xs">
                        {student.usn}
                      </Badge>
                    )}
                    <span
                      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono-tabular text-[10px] ${
                        liveSyncConnected
                          ? 'border-[#14B8A6]/30 bg-[#14B8A6]/10 text-[#14B8A6]'
                          : 'border-[#FF6B00]/30 bg-[#FF6B00]/10 text-[#FF8533]'
                      }`}
                    >
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${
                          liveSyncConnected
                            ? 'bg-[#14B8A6] animate-pulse'
                            : 'bg-[#FF6B00]'
                        }`}
                      />
                      {liveSyncConnected ? 'Live' : 'Syncing'}
                    </span>
                  </div>
                  {student && (
                    <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[#94A3B8]">
                      <span className="inline-flex items-center gap-1 font-mono-tabular">
                        <Mail className="h-3 w-3" />
                        {student.email}
                      </span>
                      {student.department && (
                        <span>
                          {student.department}
                          {student.semester ? ` · ${formatSemester(student.semester)}` : ''}
                        </span>
                      )}
                    </p>
                  )}
                </div>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => refreshStudentDetail(selectedStudentDetailId)}
                  disabled={studentDetailLoading}
                  aria-label="Refresh student details"
                  className="rounded-lg border border-white/[0.1] bg-white/[0.03] p-2 text-[#CBD5E1] hover:border-[#00F2FE]/40 hover:text-[#00F2FE] transition-colors disabled:opacity-50"
                >
                  <RefreshCw
                    className={`h-4 w-4 ${studentDetailLoading ? 'animate-spin' : ''}`}
                  />
                </button>
                <button
                  type="button"
                  onClick={closeStudentDetail}
                  aria-label="Close student details"
                  className="rounded-lg p-2 text-[#94A3B8] hover:bg-white/[0.06] hover:text-white transition-colors"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {/* Body */}
            <div className="flex-1 overflow-y-auto p-6 space-y-5">
              {studentDetailLoading && !student && (
                <div className="flex items-center justify-center gap-2 py-16 text-xs text-[#94A3B8]">
                  <LoaderCircle className="h-4 w-4 animate-spin text-[#00F2FE]" />
                  Loading student profile and project telemetry…
                </div>
              )}

              {studentDetailError && (
                <div
                  role="alert"
                  className="rounded-xl border border-[#FF007F]/30 bg-[#FF007F]/10 px-4 py-3 text-xs text-[#FF9FC7] flex items-center gap-2"
                >
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  {studentDetailError}
                </div>
              )}

              {student && (
                <>
                  {/* Aggregate AI Token & Project Summary Strip */}
                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                    <div className="glass-panel rounded-xl border border-[#FF6B00]/25 bg-[#FF6B00]/[0.04] p-3.5 col-span-2 sm:col-span-2">
                      <span className="flex items-center gap-1.5 text-[10px] font-mono-tabular uppercase tracking-wider text-[#FF8533]">
                        <Zap className="h-3.5 w-3.5" />
                        Total AI Tokens Used
                      </span>
                      <span className="mt-1 block font-mono-tabular text-2xl font-bold text-[#FF6B00]">
                        {Number(tokenTotals.total_tokens || 0).toLocaleString()}
                      </span>
                      <span className="mt-0.5 block font-mono-tabular text-[10px] text-[#94A3B8]">
                        In: {Number(tokenTotals.prompt_tokens || 0).toLocaleString()} · Out:{' '}
                        {Number(tokenTotals.output_tokens || 0).toLocaleString()} ·{' '}
                        {Number(tokenTotals.calls_count || 0)} calls
                      </span>
                    </div>
                    <div className="glass-panel rounded-xl border border-white/[0.08] p-3.5">
                      <span className="block text-[10px] font-mono-tabular uppercase tracking-wider text-[#94A3B8]">
                        Projects
                      </span>
                      <span className="mt-1 block font-mono-tabular text-xl font-bold text-[#00F2FE]">
                        {tokenTotals.project_count ?? projects.length}
                      </span>
                    </div>
                    <div className="glass-panel rounded-xl border border-white/[0.08] p-3.5">
                      <span className="block text-[10px] font-mono-tabular uppercase tracking-wider text-[#94A3B8]">
                        Avg Feasibility
                      </span>
                      <span className="mt-1 block font-mono-tabular text-xl font-bold text-[#10B981]">
                        {tokenTotals.average_feasibility || 0}%
                      </span>
                    </div>
                    <div className="glass-panel rounded-xl border border-white/[0.08] p-3.5">
                      <span className="block text-[10px] font-mono-tabular uppercase tracking-wider text-[#94A3B8]">
                        Skills Listed
                      </span>
                      <span className="mt-1 block font-mono-tabular text-xl font-bold text-white">
                        {(student.skills || []).length}
                      </span>
                    </div>
                  </div>

                  {/* Exact 4-Section Profile Card Layout */}
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                    <SectionCard icon={GraduationCap} title="Academic Details" accent="cyan">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                        <DetailField label="Degree Program" value={student.program} />
                        <DetailField
                          label="USN / Registration Number"
                          value={student.usn || student.role_number}
                          mono
                        />
                        <DetailField label="College Name" value={student.college_name} />
                        <DetailField label="Department / Branch" value={student.department} />
                        <DetailField
                          label="Semester"
                          value={formatSemester(student.semester || student.academic_year)}
                        />
                        <DetailField label="Email" value={student.email} mono />
                      </div>
                    </SectionCard>

                    <SectionCard icon={MapPin} title="Location" accent="teal">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                        <div className="sm:col-span-2">
                          <DetailField label="Street Address" value={student.address} />
                        </div>
                        <DetailField label="City" value={student.city} />
                        <DetailField label="State" value={student.state} />
                        <DetailField label="Country" value={student.country} />
                      </div>
                    </SectionCard>

                    <SectionCard icon={Sparkles} title="Additional Info" accent="cyan">
                      <div className="space-y-3">
                        <div>
                          <span className="block text-[10px] uppercase tracking-wider text-[#94A3B8] mb-1.5">
                            Skills
                          </span>
                          {(student.skills || []).length > 0 ? (
                            <div className="flex flex-wrap gap-1.5">
                              {student.skills.map((skill) => (
                                <span
                                  key={skill}
                                  className="rounded-lg border border-[#00F2FE]/25 bg-[#00F2FE]/10 px-2 py-0.5 text-[11px] text-[#B9F8FB]"
                                >
                                  {skill}
                                </span>
                              ))}
                            </div>
                          ) : (
                            <p className="text-xs text-[#64748B]">No skills listed.</p>
                          )}
                        </div>

                        <div>
                          <span className="block text-[10px] uppercase tracking-wider text-[#94A3B8] mb-1.5">
                            Interests
                          </span>
                          {(student.interests || []).length > 0 ? (
                            <div className="flex flex-wrap gap-1.5">
                              {student.interests.map((interest) => (
                                <span
                                  key={interest}
                                  className="rounded-lg border border-[#14B8A6]/30 bg-[#14B8A6]/12 px-2 py-0.5 text-[11px] text-[#99F6E4]"
                                >
                                  {interest}
                                </span>
                              ))}
                            </div>
                          ) : (
                            <p className="text-xs text-[#64748B]">No interests listed.</p>
                          )}
                        </div>

                        {student.bio && (
                          <DetailField label="Bio" value={student.bio} />
                        )}

                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          {isSafeHttpUrl(student.linkedin_url) && (
                            <a
                              href={student.linkedin_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1.5 rounded-lg border border-[#3B82F6]/35 bg-[#3B82F6]/10 px-2.5 py-1.5 text-[11px] font-medium text-[#60A5FA] hover:bg-[#3B82F6]/20 transition-colors"
                            >
                              <Linkedin className="h-3.5 w-3.5" />
                              LinkedIn
                              <ExternalLink className="h-3 w-3" />
                            </a>
                          )}
                          {isSafeHttpUrl(student.github_url) && (
                            <a
                              href={student.github_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.12] bg-white/[0.04] px-2.5 py-1.5 text-[11px] text-[#F1F5F9] hover:border-[#00F2FE]/40 transition-colors"
                            >
                              <Github className="h-3.5 w-3.5" />
                              GitHub
                            </a>
                          )}
                          {isSafeHttpUrl(student.portfolio_url) && (
                            <a
                              href={student.portfolio_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.12] bg-white/[0.04] px-2.5 py-1.5 text-[11px] text-[#F1F5F9] hover:border-[#00F2FE]/40 transition-colors"
                            >
                              <Globe className="h-3.5 w-3.5" />
                              Portfolio
                            </a>
                          )}
                          {student.phone && (
                            <span className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.08] bg-white/[0.02] px-2.5 py-1.5 font-mono-tabular text-[11px] text-[#CBD5E1]">
                              <Phone className="h-3 w-3 text-[#94A3B8]" />
                              {student.phone}
                            </span>
                          )}
                        </div>
                      </div>
                    </SectionCard>

                    <SectionCard
                      icon={FileText}
                      title="Documents"
                      accent="orange"
                      badge={
                        <Badge variant={visibilityVariant} size="xs">
                          <VisibilityIcon className="h-3 w-3" />
                          {visibilityMeta.label}
                        </Badge>
                      }
                    >
                      <div className="space-y-3">
                        <p className="text-xs text-[#94A3B8] leading-relaxed">
                          {visibilityMeta.description}
                        </p>

                        {student.resume_visibility === 'private' ? (
                          <div className="flex items-center gap-2.5 rounded-xl border border-[#FF007F]/25 bg-[#FF007F]/[0.06] px-3.5 py-3 text-xs text-[#FF9FC7]">
                            <Lock className="h-4 w-4 shrink-0" />
                            <span>
                              This student has marked their resume as private. It is hidden from faculty view.
                            </span>
                          </div>
                        ) : canOpenResume ? (
                          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-white/[0.08] bg-black/25 px-3.5 py-3">
                            <div className="min-w-0 flex-1">
                              <span className="block text-xs font-semibold text-white">
                                Student Resume
                              </span>
                              <span className="block truncate font-mono-tabular text-[10px] text-[#94A3B8]">
                                {student.resume_url}
                              </span>
                            </div>
                            <a
                              href={student.resume_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-[#00F2FE] px-3.5 py-2 text-xs font-bold text-[#06070B] shadow-neon-cyan hover:bg-[#58F5FC] transition-colors"
                            >
                              <ExternalLink className="h-3.5 w-3.5" />
                              View Resume
                            </a>
                          </div>
                        ) : (
                          <div className="rounded-xl border border-dashed border-white/[0.1] bg-white/[0.02] px-3.5 py-3 text-xs text-[#94A3B8]">
                            No resume link has been uploaded by this student yet.
                          </div>
                        )}
                      </div>
                    </SectionCard>
                  </div>

                  {/* Projects & AI Token Usage Section */}
                  <section className="glass-panel rounded-2xl border border-white/[0.08] p-4 space-y-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2 pb-2.5 border-b border-white/[0.06]">
                      <div className="flex items-center gap-2.5">
                        <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-[#FF6B00]/30 bg-[#FF6B00]/10 text-[#FF8533]">
                          <FolderKanban className="h-3.5 w-3.5" strokeWidth={1.6} />
                        </span>
                        <div>
                          <h3 className="text-xs font-semibold uppercase tracking-wider text-white">
                            Projects & AI Token Usage
                          </h3>
                          <p className="text-[11px] text-[#94A3B8]">
                            Per-project progress, feasibility, latest check-in, and token breakdown
                          </p>
                        </div>
                      </div>
                      <span className="font-mono-tabular text-[11px] text-[#94A3B8]">
                        {projects.length} project{projects.length === 1 ? '' : 's'}
                      </span>
                    </div>

                    {projects.length === 0 ? (
                      <p className="py-6 text-center text-xs text-[#94A3B8]">
                        This student has not created any projects yet.
                      </p>
                    ) : (
                      <div className="overflow-x-auto rounded-xl border border-white/[0.06] bg-black/25">
                        <table className="w-full text-left text-xs">
                          <thead className="bg-white/[0.03] text-[#94A3B8] border-b border-white/[0.06] font-mono-tabular">
                            <tr>
                              <th className="py-2.5 px-3.5 font-medium">Project</th>
                              <th className="py-2.5 px-3 font-medium">Status</th>
                              <th className="py-2.5 px-3 font-medium text-right">Progress</th>
                              <th className="py-2.5 px-3 font-medium text-right">Feasibility</th>
                              <th className="py-2.5 px-3.5 font-medium">Latest Check-in</th>
                              <th className="py-2.5 px-3.5 font-medium text-right">
                                Tokens (In / Out / Total)
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-white/[0.04]">
                            {projects.map((proj) => {
                              const usage = proj.token_usage || {};
                              const reply =
                                proj.latest_checkin?.mentor_response?.mentor_reply ||
                                proj.latest_checkin?.student_message ||
                                'No check-ins yet';
                              return (
                                <tr
                                  key={proj.id}
                                  className="hover:bg-white/[0.02] transition-colors align-top"
                                >
                                  <td className="py-3 px-3.5 min-w-[180px]">
                                    <p className="font-semibold text-white">{proj.title}</p>
                                    <p className="mt-0.5 text-[10px] text-[#94A3B8]">
                                      {proj.domain || 'Unspecified domain'}
                                      {proj.target_duration_weeks
                                        ? ` · ${proj.target_duration_weeks}w`
                                        : ''}
                                    </p>
                                  </td>
                                  <td className="py-3 px-3 whitespace-nowrap">
                                    <Badge variant={statusVariant(proj)} size="xs">
                                      {proj.progress_assessment || 'On Track'}
                                    </Badge>
                                  </td>
                                  <td className="py-3 px-3 text-right font-mono-tabular text-[#00F2FE]">
                                    {proj.progress || 0}%
                                  </td>
                                  <td className="py-3 px-3 text-right font-mono-tabular text-[#10B981]">
                                    {proj.feasibility_score || 0}%
                                  </td>
                                  <td className="py-3 px-3.5 max-w-[240px]">
                                    <p className="text-[11px] text-[#CBD5E1] line-clamp-2">
                                      {reply}
                                    </p>
                                  </td>
                                  <td className="py-3 px-3.5 text-right font-mono-tabular whitespace-nowrap">
                                    <span className="block font-semibold text-[#FF6B00]">
                                      {Number(usage.total_tokens || 0).toLocaleString()} total
                                    </span>
                                    <span className="block text-[10px] text-[#94A3B8]">
                                      {Number(usage.prompt_tokens || 0).toLocaleString()} /{' '}
                                      {Number(usage.output_tokens || 0).toLocaleString()}
                                    </span>
                                    {usage.last_model && (
                                      <span className="block text-[9px] text-[#64748B]">
                                        {usage.last_model} · {usage.calls_count || 0} calls
                                      </span>
                                    )}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </section>
                </>
              )}
            </div>
          </motion.section>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body
  );
};
