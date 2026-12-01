import React, { useMemo, useState } from 'react';
import { Plus, Search, X } from 'lucide-react';

export const SKILL_CATALOG = [
  {
    category: 'Programming Languages',
    skills: ['Python', 'Java', 'C++', 'JavaScript', 'TypeScript', 'C', 'Go', 'SQL'],
  },
  {
    category: 'Frameworks & Libraries',
    skills: [
      'React',
      'Flask',
      'Django',
      'Node.js',
      'Express',
      'Next.js',
      'Tailwind CSS',
      'FastAPI',
    ],
  },
  {
    category: 'Databases',
    skills: ['MongoDB', 'MySQL', 'PostgreSQL', 'SQLite', 'Redis'],
  },
  {
    category: 'AI & Machine Learning',
    skills: [
      'Machine Learning',
      'Deep Learning',
      'Natural Language Processing',
      'Computer Vision',
      'Scikit-learn',
      'TensorFlow',
      'PyTorch',
      'LLM / GenAI APIs',
    ],
  },
  {
    category: 'Development Tools',
    skills: [
      'HTML',
      'CSS',
      'Git',
      'Docker',
      'Cloud Computing',
      'REST APIs',
      'AWS',
      'Linux',
    ],
  },
];

const PROFICIENCY_LEVELS = ['Beginner', 'Intermediate', 'Advanced'];

export const TechnicalSkillsSelector = ({
  skills = [],
  onChange,
  compact = false,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [activeCategory, setActiveCategory] = useState('All');
  const [customSkill, setCustomSkill] = useState('');
  const [customCategory, setCustomCategory] = useState('Development Tools');
  const [customProficiency, setCustomProficiency] = useState('Beginner');

  const selectedMap = useMemo(() => {
    const map = new Map();
    skills.forEach((s) => map.set(s.name.toLowerCase(), s));
    return map;
  }, [skills]);

  const filteredCatalog = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();
    return SKILL_CATALOG.filter(
      (group) => activeCategory === 'All' || group.category === activeCategory
    )
      .map((group) => ({
        ...group,
        skills: group.skills.filter((s) => !query || s.toLowerCase().includes(query)),
      }))
      .filter((group) => group.skills.length > 0);
  }, [activeCategory, searchTerm]);

  const toggleSkill = (name, category) => {
    const key = name.toLowerCase();
    if (selectedMap.has(key)) {
      onChange(skills.filter((s) => s.name.toLowerCase() !== key));
    } else {
      onChange([...skills, { name, category, proficiency: 'Beginner' }]);
    }
  };

  const addCustomSkill = () => {
    const cleaned = customSkill.trim();
    if (!cleaned) return;
    const key = cleaned.toLowerCase();
    if (!selectedMap.has(key)) {
      onChange([
        ...skills,
        { name: cleaned, category: customCategory, proficiency: customProficiency },
      ]);
    }
    setCustomSkill('');
  };

  const updateProficiency = (name, proficiency) => {
    const key = name.toLowerCase();
    onChange(
      skills.map((s) => (s.name.toLowerCase() === key ? { ...s, proficiency } : s))
    );
  };

  const removeSkill = (name) => {
    const key = name.toLowerCase();
    onChange(skills.filter((s) => s.name.toLowerCase() !== key));
  };

  return (
    <div className="space-y-3 rounded-2xl bg-white/[0.02] border border-white/[0.08] p-3.5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <span className="text-xs font-semibold text-white block">Technical Skills</span>
          <span className="text-[11px] text-[#94A3B8]">
            Select your existing skills and proficiency level (Beginner, Intermediate, Advanced)
          </span>
        </div>
        <span className="text-[10px] font-mono-tabular px-2 py-0.5 rounded bg-[#00F2FE]/10 text-[#00F2FE] border border-[#00F2FE]/25 w-fit">
          {skills.length} selected
        </span>
      </div>

      {/* Search & Category Filter */}
      <div className="flex flex-col sm:flex-row gap-2">
        <div className="relative flex-1">
          <Search className="w-3.5 h-3.5 text-[#94A3B8] absolute left-2.5 top-2.5" />
          <input
            type="text"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Search skills (Python, React, MongoDB...)"
            className="w-full text-xs pl-8 pr-3 py-1.5 rounded-lg glass-input"
          />
        </div>
        <select
          aria-label="Filter skill category"
          value={activeCategory}
          onChange={(e) => setActiveCategory(e.target.value)}
          className="text-xs px-2.5 py-1.5 rounded-lg glass-input"
        >
          <option value="All" className="bg-[#11141C]">All Categories</option>
          {SKILL_CATALOG.map((g) => (
            <option key={g.category} value={g.category} className="bg-[#11141C]">
              {g.category}
            </option>
          ))}
        </select>
      </div>

      {/* Multi-Select Catalog */}
      <div className={`space-y-2.5 overflow-y-auto pr-1 ${compact ? 'max-h-36' : 'max-h-52'}`}>
        {filteredCatalog.map((group) => (
          <div key={group.category} className="space-y-1">
            <span className="text-[10px] font-mono-tabular uppercase tracking-wider text-[#94A3B8]">
              {group.category}
            </span>
            <div className="flex flex-wrap gap-1.5">
              {group.skills.map((skillName) => {
                const isSelected = selectedMap.has(skillName.toLowerCase());
                return (
                  <button
                    key={skillName}
                    type="button"
                    onClick={() => toggleSkill(skillName, group.category)}
                    className={`px-2.5 py-1 rounded-full text-[11px] border transition-all ${
                      isSelected
                        ? 'bg-[#00F2FE]/15 border-[#00F2FE]/50 text-[#00F2FE] font-medium'
                        : 'bg-white/[0.03] border-white/[0.08] text-[#CBD5E1] hover:border-white/25'
                    }`}
                  >
                    {isSelected ? '✓ ' : '+ '}
                    {skillName}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>

      {/* Custom Skill Entry */}
      <div className="grid grid-cols-1 sm:grid-cols-12 gap-2 pt-2 border-t border-white/[0.06]">
        <input
          type="text"
          value={customSkill}
          onChange={(e) => setCustomSkill(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault();
              addCustomSkill();
            }
          }}
          placeholder="Add custom skill (e.g. FastAPI, GraphQL)"
          className="sm:col-span-5 text-xs px-2.5 py-1.5 rounded-lg glass-input"
        />
        <select
          aria-label="Custom skill category"
          value={customCategory}
          onChange={(e) => setCustomCategory(e.target.value)}
          className="sm:col-span-3 text-[11px] px-2 py-1.5 rounded-lg glass-input"
        >
          {SKILL_CATALOG.map((g) => (
            <option key={g.category} value={g.category} className="bg-[#11141C]">
              {g.category}
            </option>
          ))}
        </select>
        <select
          aria-label="Custom skill proficiency"
          value={customProficiency}
          onChange={(e) => setCustomProficiency(e.target.value)}
          className="sm:col-span-2 text-[11px] px-2 py-1.5 rounded-lg glass-input"
        >
          {PROFICIENCY_LEVELS.map((p) => (
            <option key={p} value={p} className="bg-[#11141C]">
              {p}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={addCustomSkill}
          disabled={!customSkill.trim()}
          className="sm:col-span-2 px-2.5 py-1.5 rounded-lg bg-[#00F2FE]/15 hover:bg-[#00F2FE]/25 text-[#00F2FE] border border-[#00F2FE]/30 text-xs font-semibold flex items-center justify-center gap-1 disabled:opacity-40"
        >
          <Plus className="w-3.5 h-3.5" />
          Add
        </button>
      </div>

      {/* Selected Skills with Proficiency Selector */}
      {skills.length > 0 && (
        <div className="space-y-1.5 pt-2 border-t border-white/[0.06] max-h-40 overflow-y-auto pr-1">
          {skills.map((s) => (
            <div
              key={s.name}
              className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-white/[0.03] border border-white/[0.06] text-xs"
            >
              <div className="min-w-0">
                <span className="text-white font-medium truncate block">{s.name}</span>
                <span className="text-[10px] text-[#94A3B8]">{s.category}</span>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <select
                  aria-label={`Proficiency for ${s.name}`}
                  value={s.proficiency}
                  onChange={(e) => updateProficiency(s.name, e.target.value)}
                  className="text-[11px] px-2 py-1 rounded glass-input"
                >
                  {PROFICIENCY_LEVELS.map((lvl) => (
                    <option key={lvl} value={lvl} className="bg-[#11141C]">
                      {lvl}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => removeSkill(s.name)}
                  aria-label={`Remove ${s.name}`}
                  className="p-1 text-[#94A3B8] hover:text-[#F43F5E]"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
