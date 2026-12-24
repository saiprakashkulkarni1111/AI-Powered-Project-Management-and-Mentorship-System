/**
 * Shared styling & formatting helpers for Automated Mentor Summaries.
 */

export function getPriorityMeta(level) {
  const clean = String(level || 'low').toLowerCase();
  if (clean === 'high') {
    return {
      level: 'high',
      label: 'High Priority',
      badgeVariant: 'coral',
      barClass: 'bg-[#F43F5E]',
      cardBorder: 'border-[#F43F5E]/35 bg-[#F43F5E]/[0.04]',
      textClass: 'text-[#FDA4AF]',
      dotClass: 'bg-[#F43F5E]',
    };
  }
  if (clean === 'medium') {
    return {
      level: 'medium',
      label: 'Medium Priority',
      badgeVariant: 'amber',
      barClass: 'bg-[#F59E0B]',
      cardBorder: 'border-[#F59E0B]/35 bg-[#F59E0B]/[0.04]',
      textClass: 'text-[#FBBF24]',
      dotClass: 'bg-[#F59E0B]',
    };
  }
  return {
    level: 'low',
    label: 'Low Priority – On Track',
    badgeVariant: 'green',
    barClass: 'bg-[#10B981]',
    cardBorder: 'border-[#10B981]/30 bg-[#10B981]/[0.03]',
    textClass: 'text-[#6EE7B7]',
    dotClass: 'bg-[#10B981]',
  };
}

export function formatTimestamp(ts) {
  if (!ts) return 'No recorded activity';
  try {
    const dt = new Date(ts);
    if (Number.isNaN(dt.getTime())) return String(ts);
    return dt.toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return String(ts);
  }
}

export function formatShortDate(ts) {
  if (!ts) return 'Not set';
  try {
    const dt = new Date(ts);
    if (Number.isNaN(dt.getTime())) return String(ts).slice(0, 10);
    return dt.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
  } catch {
    return String(ts).slice(0, 10);
  }
}
