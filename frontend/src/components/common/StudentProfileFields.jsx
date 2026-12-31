import React, { useState } from 'react';
import { Globe, Lock, Plus, ShieldCheck, X } from 'lucide-react';

export const SEMESTER_OPTIONS = [
  '1',
  '2',
  '3',
  '4',
  '5',
  '6',
  '7',
  '8',
  'Postgraduate'
];

export const RESUME_VISIBILITY_OPTIONS = [
  {
    id: 'public',
    label: 'Public',
    description: 'Visible to everyone in the workspace',
    icon: Globe
  },
  {
    id: 'faculty_only',
    label: 'Faculty Only',
    description: 'Visible to faculty mentors & admins',
    icon: ShieldCheck
  },
  {
    id: 'private',
    label: 'Private',
    description: 'Hidden from faculty and other users',
    icon: Lock
  }
];

export const formatSemester = (value) => {
  if (!value) return '';
  const text = String(value).trim();
  if (!text) return '';
  if (/^postgraduate$/i.test(text)) return 'Postgraduate';
  if (/^sem/i.test(text)) return text;
  return `Sem ${text}`;
};

export const isSafeHttpUrl = (value) => {
  if (!value || typeof value !== 'string') return false;
  const trimmed = value.trim().toLowerCase();
  return trimmed.startsWith('http://') || trimmed.startsWith('https://');
};

export const getResumeVisibilityMeta = (visibility) =>
  RESUME_VISIBILITY_OPTIONS.find((item) => item.id === visibility) ||
  RESUME_VISIBILITY_OPTIONS[1];

export const TagChipInput = ({
  label,
  values = [],
  onChange,
  placeholder,
  maxItems = 50,
  tone = 'cyan',
  helperText = ''
}) => {
  const [inputValue, setInputValue] = useState('');

  const chipClasses =
    tone === 'teal'
      ? 'bg-[#14B8A6]/12 border-[#14B8A6]/30 text-[#99F6E4]'
      : 'bg-[#00F2FE]/10 border-[#00F2FE]/25 text-[#B9F8FB]';

  const addTags = (raw = inputValue) => {
    const incoming = raw
      .split(',')
      .map((item) => item.trim())
      .filter(Boolean);
    if (!incoming.length) {
      setInputValue('');
      return;
    }
    const existing = new Set(values.map((item) => item.toLowerCase()));
    const next = [...values];
    for (const item of incoming) {
      if (next.length >= maxItems) break;
      if (!existing.has(item.toLowerCase())) {
        existing.add(item.toLowerCase());
        next.push(item);
      }
    }
    onChange(next);
    setInputValue('');
  };

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-medium text-[#CBD5E1]">{label}</span>
        <span className="font-mono-tabular text-[10px] text-[#94A3B8]">
          {values.length}/{maxItems}
        </span>
      </div>
      <div className="min-h-11 rounded-xl glass-input px-2.5 py-2 flex flex-wrap gap-1.5">
        {values.map((value) => (
          <span
            key={value}
            className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] ${chipClasses}`}
          >
            {value}
            <button
              type="button"
              onClick={() => onChange(values.filter((item) => item !== value))}
              aria-label={`Remove ${value}`}
              className="text-[#94A3B8] hover:text-white transition-colors"
            >
              <X className="w-3 h-3" />
            </button>
          </span>
        ))}
        <input
          value={inputValue}
          onChange={(event) => setInputValue(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' || event.key === ',') {
              event.preventDefault();
              addTags();
            }
          }}
          onBlur={() => addTags()}
          placeholder={placeholder}
          className="min-w-32 flex-1 bg-transparent px-1 py-1 text-xs text-white outline-none placeholder:text-[#64748B]"
          aria-label={label}
        />
        <button
          type="button"
          onClick={() => addTags()}
          className="self-center rounded-md p-1 text-[#00F2FE] hover:bg-[#00F2FE]/10 transition-colors"
          aria-label={`Add ${label.toLowerCase()}`}
        >
          <Plus className="w-3.5 h-3.5" />
        </button>
      </div>
      {helperText && (
        <p className="text-[10px] text-[#64748B]">{helperText}</p>
      )}
    </div>
  );
};

export const ResumeVisibilitySelector = ({ value = 'faculty_only', onChange }) => (
  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
    {RESUME_VISIBILITY_OPTIONS.map((option) => {
      const Icon = option.icon;
      const isActive = value === option.id;
      const activeClasses =
        option.id === 'public'
          ? 'border-[#10B981]/50 bg-[#10B981]/12 text-[#10B981]'
          : option.id === 'private'
            ? 'border-[#FF007F]/50 bg-[#FF007F]/12 text-[#FF4D9D]'
            : 'border-[#00F2FE]/50 bg-[#00F2FE]/12 text-[#00F2FE]';

      return (
        <button
          key={option.id}
          type="button"
          onClick={() => onChange(option.id)}
          aria-pressed={isActive}
          className={`flex items-start gap-2.5 rounded-xl border px-3 py-2.5 text-left transition-all ${
            isActive
              ? activeClasses
              : 'border-white/[0.08] bg-white/[0.02] text-[#CBD5E1] hover:border-white/[0.18] hover:bg-white/[0.04]'
          }`}
        >
          <Icon className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.6} />
          <span className="min-w-0">
            <span className="block text-xs font-semibold leading-tight">
              {option.label}
            </span>
            <span className="block text-[10px] text-[#94A3B8] mt-0.5 leading-snug">
              {option.description}
            </span>
          </span>
        </button>
      );
    })}
  </div>
);
