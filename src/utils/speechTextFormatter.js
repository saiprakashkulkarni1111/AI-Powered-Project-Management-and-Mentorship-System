/**
 * Converts Markdown mentor replies into clean, natural spoken text for SpeechSynthesis,
 * omitting formatting symbols, raw code blocks, URLs, token metadata, and internal tool markers.
 */
export function markdownToSpeechText(rawInput) {
  if (!rawInput || typeof rawInput !== 'string') return '';

  let text = rawInput;

  // Replace literal escaped newlines if no real newlines exist
  if (!text.includes('\n') && text.includes('\\n')) {
    text = text.replace(/\\r\\n/g, '\n').replace(/\\n/g, '\n');
  }

  // Replace fenced code blocks with a brief spoken cue
  text = text.replace(/```[\s\S]*?```/g, ' I have included a code snippet in the chat. ');

  // Remove HTML tags safely
  text = text.replace(/<[^>]*>/g, ' ');

  // Replace markdown images ![alt](url) -> alt
  text = text.replace(/!\[([^\]]*)\]\([^)]+\)/g, '$1');

  // Replace markdown links [label](url) -> label
  text = text.replace(/\[([^\]]+)\]\((?:https?:\/\/|mailto:|\/)[^)]+\)/g, '$1');

  // Replace bare URLs with a spoken placeholder
  text = text.replace(/https?:\/\/[^\s)]+/gi, ' a link ');

  // Remove token metadata lines if any leaked into text
  text = text.replace(/\bTokens used this turn:[^\n]*/gi, '');
  text = text.replace(/\b(?:prompt_tokens|completion_tokens|total_tokens)\s*[:=]\s*\d+/gi, '');

  // Strip table separator rows (e.g. | --- | --- |) and convert pipes to pauses
  text = text.replace(/^\s*\|?(?:\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?\s*$/gm, ' ');
  text = text.replace(/\|/g, ', ');

  // Remove inline code backticks while preserving content
  text = text.replace(/`([^`]+)`/g, '$1');

  // Remove markdown heading hashes, blockquotes, horizontal rules, emphasis symbols
  text = text.replace(/^\s{0,3}#{1,6}\s+/gm, '');
  text = text.replace(/^\s*>\s?/gm, '');
  text = text.replace(/^\s*[-*_]{3,}\s*$/gm, ' ');
  text = text.replace(/\*\*([^*]+)\*\*/g, '$1');
  text = text.replace(/__([^_]+)__/g, '$1');
  text = text.replace(/\*([^*]+)\*/g, '$1');
  text = text.replace(/_([^_]+)_/g, '$1');
  text = text.replace(/~~([^~]+)~~/g, '$1');

  // Convert list bullets into natural pauses
  text = text.replace(/^\s*[-*•]\s+/gm, '. ');

  // Normalize punctuation and whitespace
  text = text
    .replace(/\r?\n+/g, '. ')
    .replace(/\s*\.\s*\./g, '.')
    .replace(/\s*,\s*,/g, ',')
    .replace(/\s{2,}/g, ' ')
    .replace(/^\.\s*/, '')
    .trim();

  return text;
}

/**
 * Splits long spoken text into sentence-bounded chunks to prevent browser SpeechSynthesis
 * from silently cutting off long utterances (common Chromium limitation).
 */
export function chunkSpeechText(text, maxChunkLength = 220) {
  const clean = (text || '').trim();
  if (!clean) return [];
  if (clean.length <= maxChunkLength) return [clean];

  const sentences = clean.match(/[^.!?]+[.!?]*\s*/g) || [clean];
  const chunks = [];
  let current = '';

  for (const rawSentence of sentences) {
    const sentence = rawSentence.trim();
    if (!sentence) continue;

    if ((current + ' ' + sentence).trim().length <= maxChunkLength) {
      current = (current + ' ' + sentence).trim();
    } else {
      if (current) chunks.push(current);
      if (sentence.length <= maxChunkLength) {
        current = sentence;
      } else {
        // Hard-split oversized sentence on word boundaries
        const words = sentence.split(/\s+/);
        let part = '';
        for (const w of words) {
          if ((part + ' ' + w).trim().length <= maxChunkLength) {
            part = (part + ' ' + w).trim();
          } else {
            if (part) chunks.push(part);
            part = w;
          }
        }
        current = part;
      }
    }
  }
  if (current) chunks.push(current);
  return chunks;
}
