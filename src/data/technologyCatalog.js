export const MAX_ASSESSMENT_TECHNOLOGIES = 5;

export const QUESTION_COUNT_SCHEDULE = {
  1: 10,
  2: 12,
  3: 15,
  4: 20,
  5: 25,
};

export const FOUNDATIONAL_QUESTION_COUNT = 10;

export function getDynamicQuestionCount(techCount, noPriorKnowledge = false) {
  if (noPriorKnowledge || techCount <= 0) return FOUNDATIONAL_QUESTION_COUNT;
  return QUESTION_COUNT_SCHEDULE[techCount] || Math.min(25, Math.max(10, techCount * 5));
}

export const TECHNOLOGY_CATEGORIES = [
  {
    id: 'languages',
    label: 'Programming Languages',
    items: ['Java', 'Python', 'C', 'C++', 'JavaScript', 'TypeScript', 'Go', 'Rust', 'C#', 'PHP'],
  },
  {
    id: 'frontend',
    label: 'Frontend Development',
    items: ['HTML', 'CSS', 'React', 'Angular', 'Vue.js', 'Next.js', 'Tailwind CSS'],
  },
  {
    id: 'backend',
    label: 'Backend Development',
    items: ['Flask', 'Django', 'Node.js', 'Express.js', 'Spring Boot', 'FastAPI'],
  },
  {
    id: 'databases',
    label: 'Databases',
    items: ['MongoDB', 'MySQL', 'PostgreSQL', 'SQLite', 'Redis', 'Firebase'],
  },
  {
    id: 'domains',
    label: 'Domains & Specializations',
    items: [
      'Artificial Intelligence',
      'Machine Learning',
      'Cybersecurity',
      'Cloud Computing',
      'Data Science',
      'Internet of Things',
      'DevOps',
      'Mobile Development',
    ],
  },
];

export function getProficiencyBadgeStyle(level) {
  switch (level) {
    case 'Advanced':
      return 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300';
    case 'Intermediate':
      return 'bg-[#00F2FE]/15 border-[#00F2FE]/40 text-[#7DD3FC]';
    case 'Beginner':
      return 'bg-amber-500/15 border-amber-500/40 text-amber-300';
    case 'Insufficient Coverage':
    default:
      return 'bg-white/[0.06] border-white/[0.15] text-[#CBD5E1]';
  }
}
