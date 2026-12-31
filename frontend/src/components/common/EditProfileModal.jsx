import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Check,
  ExternalLink,
  FileText,
  GraduationCap,
  MapPin,
  Sparkles,
  UserRound,
  X
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import {
  ResumeVisibilitySelector,
  SEMESTER_OPTIONS,
  TagChipInput,
  formatSemester,
  isSafeHttpUrl
} from './StudentProfileFields';

const accentOptions = [
  { id: 'cyan', label: 'Cyan', className: 'bg-[#00F2FE]' },
  { id: 'emerald', label: 'Emerald', className: 'bg-[#10B981]' },
  { id: 'amber', label: 'Amber', className: 'bg-[#F59E0B]' },
  { id: 'violet', label: 'Violet', className: 'bg-violet-400' },
  { id: 'pink', label: 'Pink', className: 'bg-[#FF007F]' }
];

const accountIdFor = (user, role) => {
  if (role === 'student') return user.usn || user.role_number;
  if (role === 'mentor') return user.faculty_id;
  return user.admin_id;
};

const TextField = ({
  label,
  value,
  onChange,
  type = 'text',
  readOnly = false,
  placeholder = '',
  mono = false
}) => (
  <label className="space-y-1.5">
    <span className="text-[11px] text-[#CBD5E1]">{label}</span>
    <input
      type={type}
      value={value || ''}
      onChange={(event) => onChange?.(event.target.value)}
      readOnly={readOnly}
      placeholder={placeholder}
      className={`w-full rounded-xl px-3 py-2.5 text-xs ${mono ? 'font-mono-tabular' : ''} ${
        readOnly
          ? 'bg-white/[0.025] text-[#94A3B8] border border-white/[0.07] cursor-not-allowed'
          : 'glass-input text-white'
      }`}
    />
  </label>
);

const SectionCard = ({ icon: Icon, title, accent = 'cyan', children }) => (
  <section className="glass-panel rounded-2xl border border-white/[0.08] p-4 space-y-3.5">
    <div className="flex items-center gap-2.5 pb-2.5 border-b border-white/[0.06]">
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
    {children}
  </section>
);

export const EditProfileModal = ({ isOpen, onClose }) => {
  const { currentUser, role, updateProfile } = useApp();
  const profile = currentUser.profile || {};
  const [form, setForm] = useState({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    const currentProfile = currentUser.profile || {};
    setForm({
      full_name: currentUser.name || currentUser.full_name || '',
      phone: currentProfile.phone || '',
      bio: currentProfile.bio || '',
      avatar_accent: currentProfile.avatar_accent || 'cyan',
      github_url: currentProfile.github_url || '',
      linkedin_url: currentProfile.linkedin_url || '',
      portfolio_url: currentProfile.portfolio_url || '',
      department: currentProfile.department || '',
      program: currentProfile.program || '',
      semester: currentProfile.semester || currentProfile.academic_year || '',
      address: currentProfile.address || '',
      country: currentProfile.country || '',
      state: currentProfile.state || '',
      city: currentProfile.city || '',
      skills: currentProfile.skills || [],
      interests: currentProfile.interests || [],
      resume_visibility: currentProfile.resume_visibility || 'faculty_only',
      resume_url: currentProfile.resume_url || '',
      designation: currentProfile.designation || '',
      research_areas: currentProfile.research_areas || [],
      college_address: currentProfile.college_address || ''
    });
    setError('');
    setSaved(false);
  }, [isOpen, currentUser.id]);

  const changeField = (key, value) => {
    setForm((current) => ({ ...current, [key]: value }));
    setSaved(false);
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError('');
    setSaved(false);
    try {
      const fields = [
        'full_name',
        'phone',
        'bio',
        'avatar_accent',
        'github_url',
        'linkedin_url',
        'portfolio_url'
      ];
      if (role === 'student') {
        fields.push(
          'department',
          'program',
          'semester',
          'address',
          'country',
          'state',
          'city',
          'skills',
          'interests',
          'resume_visibility',
          'resume_url'
        );
      } else if (role === 'mentor') {
        fields.push('department', 'designation', 'research_areas');
      } else {
        fields.push('designation', 'college_address');
      }
      const payload = Object.fromEntries(fields.map((field) => [field, form[field]]));
      if (role === 'student' && form.semester) {
        payload.academic_year = form.semester;
      }
      await updateProfile(payload);
      setSaved(true);
    } catch (saveError) {
      setError(saveError.message);
    } finally {
      setSaving(false);
    }
  };

  const accountId = accountIdFor(currentUser, role) || 'Not assigned';
  const canViewResume = isSafeHttpUrl(form.resume_url);

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-[80] flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !saving) onClose();
          }}
        >
          <motion.section
            role="dialog"
            aria-modal="true"
            aria-labelledby="edit-profile-title"
            initial={{ opacity: 0, y: 14, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.98 }}
            className="glass-modal w-full max-w-3xl max-h-[92vh] overflow-hidden rounded-2xl border border-white/[0.14] shadow-2xl"
          >
            <div className="flex items-center justify-between gap-3 border-b border-white/[0.08] px-5 py-4">
              <div className="flex items-center gap-3">
                <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#00F2FE]/10 text-[#00F2FE] border border-[#00F2FE]/20">
                  <UserRound className="h-4 w-4" />
                </span>
                <div>
                  <h2 id="edit-profile-title" className="text-sm font-semibold text-white">
                    Edit profile
                  </h2>
                  <p className="text-[11px] text-[#94A3B8]">
                    Update your academic workspace details.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={onClose}
                disabled={saving}
                className="rounded-lg p-2 text-[#94A3B8] hover:bg-white/[0.06] hover:text-white disabled:opacity-50"
                aria-label="Close profile editor"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleSubmit} className="max-h-[calc(92vh-74px)] overflow-y-auto">
              <div className="space-y-4 p-5">
                {role === 'student' ? (
                  <>
                    <SectionCard icon={GraduationCap} title="Academic Details" accent="cyan">
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <TextField
                          label="Full name"
                          value={form.full_name}
                          onChange={(value) => changeField('full_name', value)}
                        />
                        <TextField
                          label="Email (read only)"
                          value={currentUser.email}
                          readOnly
                        />
                        <TextField
                          label="Degree Program"
                          value={form.program}
                          onChange={(value) => changeField('program', value)}
                          placeholder="e.g. Bachelor of Engineering (B.E/B.Tech)"
                        />
                        <TextField
                          label="USN / Registration Number (read only)"
                          value={accountId}
                          readOnly
                          mono
                        />
                        <TextField
                          label="College Name (read only)"
                          value={profile.college_name || currentUser.college_name}
                          readOnly
                        />
                        <TextField
                          label="Department / Branch"
                          value={form.department}
                          onChange={(value) => changeField('department', value)}
                          placeholder="e.g. Artificial Intelligence and Machine Learning"
                        />
                        <label className="space-y-1.5 sm:col-span-2">
                          <span className="text-[11px] text-[#CBD5E1]">Semester</span>
                          <select
                            value={form.semester || ''}
                            onChange={(event) => changeField('semester', event.target.value)}
                            className="w-full rounded-xl px-3 py-2.5 text-xs text-white glass-input"
                          >
                            <option value="" className="bg-[#11141C]">Select semester</option>
                            {SEMESTER_OPTIONS.map((sem) => (
                              <option key={sem} value={sem} className="bg-[#11141C]">
                                {formatSemester(sem)}
                              </option>
                            ))}
                            {form.semester &&
                              !SEMESTER_OPTIONS.includes(form.semester) && (
                                <option value={form.semester} className="bg-[#11141C]">
                                  {formatSemester(form.semester)}
                                </option>
                              )}
                          </select>
                        </label>
                      </div>
                    </SectionCard>

                    <SectionCard icon={MapPin} title="Location" accent="teal">
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <div className="sm:col-span-2">
                          <TextField
                            label="Street Address"
                            value={form.address}
                            onChange={(value) => changeField('address', value)}
                            placeholder="Street / Area / Landmark"
                          />
                        </div>
                        <TextField
                          label="Country"
                          value={form.country}
                          onChange={(value) => changeField('country', value)}
                          placeholder="e.g. India"
                        />
                        <TextField
                          label="State"
                          value={form.state}
                          onChange={(value) => changeField('state', value)}
                          placeholder="e.g. Karnataka"
                        />
                        <div className="sm:col-span-2">
                          <TextField
                            label="City"
                            value={form.city}
                            onChange={(value) => changeField('city', value)}
                            placeholder="e.g. Bengaluru Urban"
                          />
                        </div>
                      </div>
                    </SectionCard>

                    <SectionCard icon={Sparkles} title="Additional Info" accent="cyan">
                      <TagChipInput
                        label="Skills"
                        values={form.skills || []}
                        onChange={(value) => changeField('skills', value)}
                        placeholder="e.g. Google Cloud, Machine learning, MongoDB"
                        maxItems={50}
                        tone="cyan"
                      />
                      <TagChipInput
                        label="Interests"
                        values={form.interests || []}
                        onChange={(value) => changeField('interests', value)}
                        placeholder="e.g. Artificial Intelligence, Data Science"
                        maxItems={25}
                        tone="teal"
                      />
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <TextField
                          label="LinkedIn Profile URL"
                          type="url"
                          value={form.linkedin_url}
                          onChange={(value) => changeField('linkedin_url', value)}
                          placeholder="https://linkedin.com/in/your-handle"
                        />
                        <TextField
                          label="Phone"
                          type="tel"
                          value={form.phone}
                          onChange={(value) => changeField('phone', value)}
                        />
                        <TextField
                          label="GitHub URL"
                          type="url"
                          value={form.github_url}
                          onChange={(value) => changeField('github_url', value)}
                        />
                        <TextField
                          label="Portfolio URL"
                          type="url"
                          value={form.portfolio_url}
                          onChange={(value) => changeField('portfolio_url', value)}
                        />
                      </div>
                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        <label className="block space-y-1.5 sm:col-span-2">
                          <span className="text-[11px] text-[#CBD5E1]">Bio</span>
                          <textarea
                            rows={2}
                            maxLength={400}
                            value={form.bio || ''}
                            onChange={(event) => changeField('bio', event.target.value)}
                            className="w-full resize-y rounded-xl px-3 py-2.5 text-xs text-white glass-input"
                          />
                        </label>
                        <div className="space-y-1.5 sm:col-span-2">
                          <span className="text-[11px] text-[#CBD5E1]">Avatar accent</span>
                          <div className="flex h-[42px] items-center gap-2 rounded-xl glass-input px-3">
                            {accentOptions.map((accent) => (
                              <button
                                key={accent.id}
                                type="button"
                                onClick={() => changeField('avatar_accent', accent.id)}
                                aria-label={`${accent.label} avatar accent`}
                                aria-pressed={form.avatar_accent === accent.id}
                                className={`h-5 w-5 rounded-full ${accent.className} ${
                                  form.avatar_accent === accent.id
                                    ? 'ring-2 ring-white ring-offset-2 ring-offset-[#12101A]'
                                    : 'opacity-70 hover:opacity-100'
                                }`}
                              />
                            ))}
                          </div>
                        </div>
                      </div>
                    </SectionCard>

                    <SectionCard icon={FileText} title="Documents" accent="orange">
                      <div className="space-y-1.5">
                        <span className="text-[11px] text-[#CBD5E1]">Resume Visibility</span>
                        <ResumeVisibilitySelector
                          value={form.resume_visibility || 'faculty_only'}
                          onChange={(value) => changeField('resume_visibility', value)}
                        />
                      </div>
                      <div className="flex flex-col sm:flex-row sm:items-end gap-3">
                        <div className="flex-1">
                          <TextField
                            label="Resume URL"
                            type="url"
                            value={form.resume_url}
                            onChange={(value) => changeField('resume_url', value)}
                            placeholder="https://drive.google.com/... or hosted PDF link"
                          />
                        </div>
                        {canViewResume && (
                          <a
                            href={form.resume_url.trim()}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex h-[40px] shrink-0 items-center justify-center gap-1.5 rounded-xl border border-[#00F2FE]/40 bg-[#00F2FE]/10 px-4 text-xs font-semibold text-[#00F2FE] hover:bg-[#00F2FE]/20 transition-colors"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                            View Resume
                          </a>
                        )}
                      </div>
                    </SectionCard>
                  </>
                ) : (
                  <>
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <TextField
                        label="Full name"
                        value={form.full_name}
                        onChange={(value) => changeField('full_name', value)}
                      />
                      <TextField label="Email (read only)" value={currentUser.email} readOnly />
                      <TextField
                        label="College (read only)"
                        value={profile.college_name || currentUser.college_name}
                        readOnly
                      />
                      <TextField label="Academic ID (read only)" value={accountId} readOnly mono />
                      <TextField
                        label="Phone"
                        type="tel"
                        value={form.phone}
                        onChange={(value) => changeField('phone', value)}
                      />
                      <div className="space-y-1.5">
                        <span className="text-[11px] text-[#CBD5E1]">Avatar accent</span>
                        <div className="flex h-[42px] items-center gap-2 rounded-xl glass-input px-3">
                          {accentOptions.map((accent) => (
                            <button
                              key={accent.id}
                              type="button"
                              onClick={() => changeField('avatar_accent', accent.id)}
                              aria-label={`${accent.label} avatar accent`}
                              aria-pressed={form.avatar_accent === accent.id}
                              className={`h-5 w-5 rounded-full ${accent.className} ${
                                form.avatar_accent === accent.id
                                  ? 'ring-2 ring-white ring-offset-2 ring-offset-[#12101A]'
                                  : 'opacity-70 hover:opacity-100'
                              }`}
                            />
                          ))}
                        </div>
                      </div>
                    </div>

                    <label className="block space-y-1.5">
                      <span className="text-[11px] text-[#CBD5E1]">Bio</span>
                      <textarea
                        rows={2}
                        maxLength={400}
                        value={form.bio || ''}
                        onChange={(event) => changeField('bio', event.target.value)}
                        className="w-full resize-y rounded-xl px-3 py-2.5 text-xs text-white glass-input"
                      />
                    </label>

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <TextField
                        label="GitHub URL"
                        type="url"
                        value={form.github_url}
                        onChange={(value) => changeField('github_url', value)}
                      />
                      <TextField
                        label="LinkedIn URL"
                        type="url"
                        value={form.linkedin_url}
                        onChange={(value) => changeField('linkedin_url', value)}
                      />
                      <TextField
                        label="Portfolio URL"
                        type="url"
                        value={form.portfolio_url}
                        onChange={(value) => changeField('portfolio_url', value)}
                      />
                    </div>

                    {role === 'mentor' && (
                      <div className="space-y-3 border-t border-white/[0.07] pt-4">
                        <h3 className="text-xs font-semibold uppercase tracking-wider text-[#00F2FE]">
                          Faculty details
                        </h3>
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                          <TextField
                            label="Department"
                            value={form.department}
                            onChange={(value) => changeField('department', value)}
                          />
                          <TextField
                            label="Designation"
                            value={form.designation}
                            onChange={(value) => changeField('designation', value)}
                          />
                        </div>
                        <TagChipInput
                          label="Research areas"
                          values={form.research_areas || []}
                          onChange={(value) => changeField('research_areas', value)}
                          placeholder="Add an area and press Enter"
                          maxItems={25}
                        />
                      </div>
                    )}

                    {role === 'admin' && (
                      <div className="space-y-3 border-t border-white/[0.07] pt-4">
                        <h3 className="text-xs font-semibold uppercase tracking-wider text-[#00F2FE]">
                          Administrator details
                        </h3>
                        <TextField
                          label="Designation"
                          value={form.designation}
                          onChange={(value) => changeField('designation', value)}
                        />
                        <label className="block space-y-1.5">
                          <span className="text-[11px] text-[#CBD5E1]">College address</span>
                          <textarea
                            rows={2}
                            maxLength={500}
                            value={form.college_address || ''}
                            onChange={(event) => changeField('college_address', event.target.value)}
                            className="w-full resize-y rounded-xl px-3 py-2.5 text-xs text-white glass-input"
                          />
                        </label>
                      </div>
                    )}
                  </>
                )}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.08] bg-white/[0.015] px-5 py-4">
                <div aria-live="polite">
                  {error && <p role="alert" className="text-xs text-[#F43F5E]">{error}</p>}
                  {saved && (
                    <p role="status" className="flex items-center gap-1.5 text-xs text-[#10B981]">
                      <Check className="h-3.5 w-3.5" /> Profile saved.
                    </p>
                  )}
                </div>
                <div className="ml-auto flex items-center gap-2">
                  <button
                    type="button"
                    onClick={onClose}
                    disabled={saving}
                    className="rounded-xl border border-white/[0.1] px-4 py-2 text-xs text-[#CBD5E1] hover:bg-white/[0.05] disabled:opacity-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={saving}
                    className="rounded-xl bg-[#00F2FE] px-4 py-2 text-xs font-semibold text-[#06070B] shadow-[0_0_18px_rgba(0,242,254,0.2)] hover:bg-[#65F7FF] disabled:opacity-50"
                  >
                    {saving ? 'Saving…' : 'Save profile'}
                  </button>
                </div>
              </div>
            </form>
          </motion.section>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
