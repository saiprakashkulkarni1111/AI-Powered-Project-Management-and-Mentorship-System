const PAGE_WIDTH = 210;
const PAGE_HEIGHT = 297;
const MARGIN_X = 18;
const MARGIN_TOP = 20;
const MARGIN_BOTTOM = 20;
const CONTENT_WIDTH = PAGE_WIDTH - MARGIN_X * 2;
const BOTTOM_LIMIT = PAGE_HEIGHT - MARGIN_BOTTOM;

const COLORS = {
  ink: [15, 23, 42],
  body: [30, 41, 59],
  muted: [100, 116, 139],
  accent: [14, 116, 144],
  rule: [203, 213, 225],
  surface: [241, 245, 249],
  surfaceBorder: [226, 232, 240],
  quoteBg: [248, 250, 252],
};

const normalizePdfText = (text = '') =>
  String(text)
    .replace(/\r\n/g, '\n')
    .replace(/\u2192/g, '->')
    .replace(/\u2190/g, '<-')
    .replace(/\u2194/g, '<->')
    .replace(/\u2264/g, '<=')
    .replace(/\u2265/g, '>=')
    .replace(/\u2260/g, '!=')
    .replace(/\u2248/g, '~=')
    .replace(/[\u2713\u2714\u2611]/g, '[x]')
    .replace(/[\u2610]/g, '[ ]')
    .replace(/\u00a0/g, ' ');

const sanitizeFileName = (value = 'document') =>
  value
    .trim()
    .replace(/[^a-z0-9-_]+/gi, '-')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '') || 'document';

const parseInlineRuns = (rawText) => {
  const text = normalizePdfText(rawText);
  const runs = [];
  const pattern =
    /(\*\*\*[^*]+\*\*\*|\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\*[^*\n]+\*|(?<!\w)_[^_\n]+_(?!\w)|\[[^\]]+\]\([^)]+\))/g;

  let lastIndex = 0;
  let match;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      runs.push({ text: text.slice(lastIndex, match.index), style: 'normal' });
    }
    const token = match[0];
    if (token.startsWith('***') && token.endsWith('***')) {
      runs.push({ text: token.slice(3, -3), style: 'bolditalic' });
    } else if (
      (token.startsWith('**') && token.endsWith('**')) ||
      (token.startsWith('__') && token.endsWith('__'))
    ) {
      runs.push({ text: token.slice(2, -2), style: 'bold' });
    } else if (token.startsWith('`') && token.endsWith('`')) {
      runs.push({ text: token.slice(1, -1), style: 'code' });
    } else if (
      (token.startsWith('*') && token.endsWith('*')) ||
      (token.startsWith('_') && token.endsWith('_'))
    ) {
      runs.push({ text: token.slice(1, -1), style: 'italic' });
    } else if (token.startsWith('[')) {
      const linkMatch = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(token);
      if (linkMatch) {
        runs.push({
          text: linkMatch[1],
          style: 'link',
          url: linkMatch[2],
        });
      } else {
        runs.push({ text: token, style: 'normal' });
      }
    }
    lastIndex = pattern.lastIndex;
  }

  if (lastIndex < text.length) {
    runs.push({ text: text.slice(lastIndex), style: 'normal' });
  }

  return runs.length ? runs : [{ text: '', style: 'normal' }];
};

const applyRunStyle = (doc, style, fontSize, baseColor) => {
  if (style === 'code') {
    doc.setFont('courier', 'normal');
    doc.setFontSize(Math.max(fontSize - 0.8, 7.5));
    doc.setTextColor(...COLORS.accent);
  } else if (style === 'bold') {
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(fontSize);
    doc.setTextColor(...COLORS.ink);
  } else if (style === 'italic') {
    doc.setFont('helvetica', 'italic');
    doc.setFontSize(fontSize);
    doc.setTextColor(...baseColor);
  } else if (style === 'bolditalic') {
    doc.setFont('helvetica', 'bolditalic');
    doc.setFontSize(fontSize);
    doc.setTextColor(...COLORS.ink);
  } else if (style === 'link') {
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(fontSize);
    doc.setTextColor(...COLORS.accent);
  } else {
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(fontSize);
    doc.setTextColor(...baseColor);
  }
};

const wrapStyledRuns = (doc, runs, maxWidth, fontSize) => {
  const segments = [];
  for (const run of runs) {
    const parts = run.text.split(/(\s+)/);
    for (const part of parts) {
      if (!part) continue;
      segments.push({ ...run, text: part, isSpace: /^\s+$/.test(part) });
    }
  }

  const lines = [];
  let currentLine = [];
  let currentWidth = 0;

  const pushLine = () => {
    while (currentLine.length && currentLine[currentLine.length - 1].isSpace) {
      currentLine.pop();
    }
    lines.push(currentLine);
    currentLine = [];
    currentWidth = 0;
  };

  for (const seg of segments) {
    applyRunStyle(doc, seg.style, fontSize, COLORS.body);
    let width = doc.getTextWidth(seg.text);

    if (seg.isSpace && currentLine.length === 0) {
      continue;
    }

    if (currentWidth + width <= maxWidth) {
      currentLine.push({ ...seg, width });
      currentWidth += width;
      continue;
    }

    if (seg.isSpace) {
      pushLine();
      continue;
    }

    if (currentLine.length > 0) {
      pushLine();
    }

    if (width <= maxWidth) {
      currentLine.push({ ...seg, width });
      currentWidth = width;
      continue;
    }

    // Break very long tokens (e.g. URLs or long identifiers) cleanly.
    let chunk = '';
    for (const char of seg.text) {
      const candidate = chunk + char;
      const candidateWidth = doc.getTextWidth(candidate);
      if (candidateWidth > maxWidth && chunk) {
        currentLine.push({ ...seg, text: chunk, width: doc.getTextWidth(chunk) });
        pushLine();
        chunk = char;
      } else {
        chunk = candidate;
      }
    }
    if (chunk) {
      width = doc.getTextWidth(chunk);
      currentLine.push({ ...seg, text: chunk, width });
      currentWidth = width;
    }
  }

  if (currentLine.length > 0) {
    pushLine();
  }

  return lines.length ? lines : [[]];
};

const isTableSeparator = (line) =>
  /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$/.test(line);

const splitTableRow = (line) =>
  line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => cell.trim());

const parseBlocks = (markdown) => {
  const lines = normalizePdfText(markdown).split('\n');
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Fenced code block
    if (trimmed.startsWith('```')) {
      const language = trimmed.slice(3).trim();
      const codeLines = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      blocks.push({ type: 'code', language, lines: codeLines });
      continue;
    }

    // Horizontal rule
    if (/^(-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
      blocks.push({ type: 'hr' });
      i += 1;
      continue;
    }

    // Heading
    const headingMatch = /^(#{1,6})\s+(.+)$/.exec(trimmed);
    if (headingMatch) {
      blocks.push({
        type: 'heading',
        level: headingMatch[1].length,
        text: headingMatch[2].trim(),
      });
      i += 1;
      continue;
    }

    // Pipe table
    if (
      line.includes('|') &&
      i + 1 < lines.length &&
      isTableSeparator(lines[i + 1])
    ) {
      const headers = splitTableRow(line);
      const rows = [];
      i += 2;
      while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
        rows.push(splitTableRow(lines[i]));
        i += 1;
      }
      blocks.push({ type: 'table', headers, rows });
      continue;
    }

    // Blockquote
    if (trimmed.startsWith('>')) {
      const quoteLines = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ''));
        i += 1;
      }
      blocks.push({ type: 'quote', text: quoteLines.join(' ') });
      continue;
    }

    // Unordered or ordered list item
    const ulMatch = /^(\s*)[-*+]\s+(.+)$/.exec(line);
    const olMatch = /^(\s*)(\d+)\.\s+(.+)$/.exec(line);
    if (ulMatch || olMatch) {
      const indentSpaces = (ulMatch || olMatch)[1].length;
      const level = Math.min(Math.floor(indentSpaces / 2), 3);
      const marker = olMatch ? `${olMatch[2]}.` : level === 0 ? '\u2022' : 'o';
      const itemLines = [ulMatch ? ulMatch[2] : olMatch[3]];
      i += 1;
      while (i < lines.length) {
        const nextLine = lines[i];
        const nextTrimmed = nextLine.trim();
        if (
          !nextTrimmed ||
          nextTrimmed.startsWith('#') ||
          nextTrimmed.startsWith('```') ||
          nextTrimmed.startsWith('>') ||
          /^(\s*)[-*+]\s+/.test(nextLine) ||
          /^(\s*)\d+\.\s+/.test(nextLine) ||
          /^(-{3,}|\*{3,}|_{3,})$/.test(nextTrimmed)
        ) {
          break;
        }
        itemLines.push(nextTrimmed);
        i += 1;
      }
      blocks.push({
        type: 'list-item',
        ordered: Boolean(olMatch),
        marker,
        level,
        text: itemLines.join(' '),
      });
      continue;
    }

    // Paragraph
    const paragraphLines = [trimmed];
    i += 1;
    while (i < lines.length) {
      const nextLine = lines[i];
      const nextTrimmed = nextLine.trim();
      if (
        !nextTrimmed ||
        nextTrimmed.startsWith('#') ||
        nextTrimmed.startsWith('```') ||
        nextTrimmed.startsWith('>') ||
        /^(\s*)[-*+]\s+/.test(nextLine) ||
        /^(\s*)\d+\.\s+/.test(nextLine) ||
        /^(-{3,}|\*{3,}|_{3,})$/.test(nextTrimmed) ||
        (nextLine.includes('|') &&
          i + 1 < lines.length &&
          isTableSeparator(lines[i + 1]))
      ) {
        break;
      }
      paragraphLines.push(nextTrimmed);
      i += 1;
    }
    blocks.push({ type: 'paragraph', text: paragraphLines.join(' ') });
  }

  return blocks;
};

export const downloadMarkdownAsPdf = async ({
  title = 'Project Document',
  summary = '',
  docType = '',
  generatedAt = '',
  markdown = '',
}) => {
  const { jsPDF } = await import('jspdf');
  const doc = new jsPDF({
    orientation: 'portrait',
    unit: 'mm',
    format: 'a4',
  });

  let y = MARGIN_TOP;

  const addPage = () => {
    doc.addPage();
    y = MARGIN_TOP;
  };

  const ensureSpace = (needed) => {
    if (y + needed > BOTTOM_LIMIT) {
      addPage();
    }
  };

  const drawStyledLine = (line, x, baselineY, fontSize, baseColor) => {
    let cursorX = x;
    for (const seg of line) {
      applyRunStyle(doc, seg.style, fontSize, baseColor);
      if (seg.style === 'code' && !seg.isSpace) {
        doc.setFillColor(...COLORS.surface);
        doc.roundedRect(
          cursorX - 0.5,
          baselineY - fontSize * 0.34,
          seg.width + 1,
          fontSize * 0.48,
          0.6,
          0.6,
          'F'
        );
      }
      doc.text(seg.text, cursorX, baselineY);
      if (seg.style === 'link' && !seg.isSpace) {
        doc.setDrawColor(...COLORS.accent);
        doc.setLineWidth(0.2);
        doc.line(cursorX, baselineY + 0.6, cursorX + seg.width, baselineY + 0.6);
      }
      cursorX += seg.width;
    }
  };

  // Document header strip
  doc.setFillColor(...COLORS.accent);
  doc.rect(0, 0, PAGE_WIDTH, 3, 'F');

  const formattedType = docType
    ? normalizePdfText(docType).replace(/_/g, ' ').toUpperCase()
    : 'ACADEMIC DOCUMENT';
  const formattedDate = generatedAt
    ? new Date(generatedAt).toLocaleDateString(undefined, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
      })
    : new Date().toLocaleDateString(undefined, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
      });

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(8.5);
  doc.setTextColor(...COLORS.accent);
  doc.text(`AETHERIS OS  |  ${formattedType}`, MARGIN_X, y);

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(8.5);
  doc.setTextColor(...COLORS.muted);
  doc.text(`Generated ${formattedDate}`, PAGE_WIDTH - MARGIN_X, y, {
    align: 'right',
  });

  y += 3.5;
  doc.setDrawColor(...COLORS.rule);
  doc.setLineWidth(0.35);
  doc.line(MARGIN_X, y, PAGE_WIDTH - MARGIN_X, y);
  y += 7;

  const blocks = parseBlocks(markdown);
  const firstHeadingMatchesTitle =
    blocks.length > 0 &&
    blocks[0].type === 'heading' &&
    blocks[0].level === 1;

  if (!firstHeadingMatchesTitle && title) {
    doc.setFont('helvetica', 'bold');
    doc.setFontSize(17);
    doc.setTextColor(...COLORS.ink);
    const titleLines = doc.splitTextToSize(normalizePdfText(title), CONTENT_WIDTH);
    for (const line of titleLines) {
      ensureSpace(8);
      doc.text(line, MARGIN_X, y);
      y += 7;
    }
    y += 1.5;
  }

  if (summary && summary.trim() && summary.trim() !== title.trim()) {
    const summaryRuns = parseInlineRuns(summary.trim());
    const summaryLines = wrapStyledRuns(doc, summaryRuns, CONTENT_WIDTH - 8, 9.5);
    const boxHeight = summaryLines.length * 4.8 + 6;
    ensureSpace(boxHeight + 4);
    doc.setFillColor(...COLORS.quoteBg);
    doc.setDrawColor(...COLORS.surfaceBorder);
    doc.setLineWidth(0.25);
    doc.roundedRect(MARGIN_X, y - 3.5, CONTENT_WIDTH, boxHeight, 1.5, 1.5, 'FD');
    let sy = y + 1;
    for (const line of summaryLines) {
      drawStyledLine(line, MARGIN_X + 4, sy, 9.5, COLORS.muted);
      sy += 4.8;
    }
    y += boxHeight + 3;
  }

  for (const block of blocks) {
    if (block.type === 'heading') {
      const config =
        block.level === 1
          ? { size: 16.5, lineHeight: 7, spaceBefore: 4, spaceAfter: 3, underline: true }
          : block.level === 2
            ? { size: 12.5, lineHeight: 5.8, spaceBefore: 6, spaceAfter: 2.5, underline: true }
            : block.level === 3
              ? { size: 10.8, lineHeight: 5.2, spaceBefore: 4.5, spaceAfter: 2, underline: false }
              : { size: 10, lineHeight: 4.8, spaceBefore: 3.5, spaceAfter: 1.5, underline: false };

      if (y > MARGIN_TOP + 10) {
        y += config.spaceBefore;
      }
      doc.setFont('helvetica', 'bold');
      doc.setFontSize(config.size);
      const wrapped = doc.splitTextToSize(block.text, CONTENT_WIDTH);
      ensureSpace(wrapped.length * config.lineHeight + 10);

      doc.setTextColor(...(block.level === 2 ? COLORS.accent : COLORS.ink));
      for (const line of wrapped) {
        doc.text(line, MARGIN_X, y);
        y += config.lineHeight;
      }
      if (config.underline) {
        doc.setDrawColor(
          ...(block.level === 1 ? COLORS.accent : COLORS.surfaceBorder)
        );
        doc.setLineWidth(block.level === 1 ? 0.5 : 0.3);
        doc.line(MARGIN_X, y - 1.2, PAGE_WIDTH - MARGIN_X, y - 1.2);
        y += 1.5;
      }
      y += config.spaceAfter;
      continue;
    }

    if (block.type === 'hr') {
      ensureSpace(6);
      y += 2;
      doc.setDrawColor(...COLORS.rule);
      doc.setLineWidth(0.3);
      doc.line(MARGIN_X, y, PAGE_WIDTH - MARGIN_X, y);
      y += 5;
      continue;
    }

    if (block.type === 'paragraph') {
      const fontSize = 10;
      const lineHeight = 5;
      const runs = parseInlineRuns(block.text);
      const lines = wrapStyledRuns(doc, runs, CONTENT_WIDTH, fontSize);
      for (const line of lines) {
        ensureSpace(lineHeight + 1);
        drawStyledLine(line, MARGIN_X, y, fontSize, COLORS.body);
        y += lineHeight;
      }
      y += 2.8;
      continue;
    }

    if (block.type === 'list-item') {
      const fontSize = 9.8;
      const lineHeight = 4.9;
      const indent = MARGIN_X + 4 + block.level * 5;
      const textX = indent + (block.ordered ? 6 : 4);
      const maxWidth = PAGE_WIDTH - MARGIN_X - textX;
      const runs = parseInlineRuns(block.text);
      const lines = wrapStyledRuns(doc, runs, maxWidth, fontSize);

      ensureSpace(lineHeight + 1);
      doc.setFont('helvetica', 'bold');
      doc.setFontSize(fontSize);
      doc.setTextColor(...COLORS.accent);
      doc.text(block.marker, indent, y);

      for (const line of lines) {
        ensureSpace(lineHeight + 1);
        drawStyledLine(line, textX, y, fontSize, COLORS.body);
        y += lineHeight;
      }
      y += 1.3;
      continue;
    }

    if (block.type === 'quote') {
      const fontSize = 9.6;
      const lineHeight = 4.8;
      const runs = parseInlineRuns(block.text);
      const lines = wrapStyledRuns(doc, runs, CONTENT_WIDTH - 9, fontSize);
      const boxHeight = lines.length * lineHeight + 4;
      ensureSpace(boxHeight + 2);
      doc.setFillColor(...COLORS.quoteBg);
      doc.rect(MARGIN_X, y - 3.3, CONTENT_WIDTH, boxHeight, 'F');
      doc.setFillColor(...COLORS.accent);
      doc.rect(MARGIN_X, y - 3.3, 1.2, boxHeight, 'F');
      for (const line of lines) {
        drawStyledLine(line, MARGIN_X + 5, y, fontSize, COLORS.muted);
        y += lineHeight;
      }
      y += 4;
      continue;
    }

    if (block.type === 'code') {
      const fontSize = 8.2;
      const lineHeight = 4.1;
      doc.setFont('courier', 'normal');
      doc.setFontSize(fontSize);

      const wrappedCodeLines = [];
      for (const rawLine of block.lines) {
        const split = doc.splitTextToSize(rawLine || ' ', CONTENT_WIDTH - 8);
        wrappedCodeLines.push(...split);
      }

      const paddingY = 3.5;
      let startIndex = 0;
      while (startIndex < wrappedCodeLines.length) {
        const availableHeight = BOTTOM_LIMIT - y - paddingY * 2;
        if (availableHeight < lineHeight * 2) {
          addPage();
          continue;
        }
        const fitCount = Math.max(
          1,
          Math.floor(availableHeight / lineHeight)
        );
        const slice = wrappedCodeLines.slice(startIndex, startIndex + fitCount);
        const boxHeight = slice.length * lineHeight + paddingY * 2;

        doc.setFillColor(...COLORS.surface);
        doc.setDrawColor(...COLORS.surfaceBorder);
        doc.setLineWidth(0.25);
        doc.roundedRect(MARGIN_X, y - 3, CONTENT_WIDTH, boxHeight, 1.2, 1.2, 'FD');

        doc.setFont('courier', 'normal');
        doc.setFontSize(fontSize);
        doc.setTextColor(...COLORS.ink);
        let cy = y + 1;
        for (const codeLine of slice) {
          doc.text(codeLine, MARGIN_X + 4, cy);
          cy += lineHeight;
        }
        y += boxHeight + 2;
        startIndex += slice.length;
      }
      y += 2;
      continue;
    }

    if (block.type === 'table') {
      const colCount = Math.max(block.headers.length, 1);
      const colWidth = CONTENT_WIDTH / colCount;
      const fontSize = 8.8;
      const lineHeight = 4.2;

      const drawTableRow = (cells, isHeader) => {
        const wrappedCells = cells.map((cell) => {
          doc.setFont('helvetica', isHeader ? 'bold' : 'normal');
          doc.setFontSize(fontSize);
          return doc.splitTextToSize(
            normalizePdfText(cell || '').replace(/\*\*/g, ''),
            colWidth - 4
          );
        });
        const maxLines = Math.max(...wrappedCells.map((c) => c.length), 1);
        const rowHeight = maxLines * lineHeight + 3.5;

        ensureSpace(rowHeight + 1);
        if (isHeader) {
          doc.setFillColor(...COLORS.surface);
          doc.rect(MARGIN_X, y - 3, CONTENT_WIDTH, rowHeight, 'F');
        }
        doc.setDrawColor(...COLORS.rule);
        doc.setLineWidth(0.2);

        for (let c = 0; c < colCount; c += 1) {
          const cellX = MARGIN_X + c * colWidth;
          doc.rect(cellX, y - 3, colWidth, rowHeight, 'S');
          doc.setFont('helvetica', isHeader ? 'bold' : 'normal');
          doc.setFontSize(fontSize);
          doc.setTextColor(...(isHeader ? COLORS.ink : COLORS.body));
          const cellLines = wrappedCells[c] || [''];
          let ty = y + 0.8;
          for (const line of cellLines) {
            doc.text(line, cellX + 2, ty);
            ty += lineHeight;
          }
        }
        y += rowHeight;
      };

      drawTableRow(block.headers, true);
      for (const row of block.rows) {
        drawTableRow(row, false);
      }
      y += 4;
    }
  }

  // Page footers
  const pageCount = doc.getNumberOfPages();
  for (let page = 1; page <= pageCount; page += 1) {
    doc.setPage(page);
    doc.setDrawColor(...COLORS.surfaceBorder);
    doc.setLineWidth(0.25);
    doc.line(MARGIN_X, PAGE_HEIGHT - 14, PAGE_WIDTH - MARGIN_X, PAGE_HEIGHT - 14);
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(8);
    doc.setTextColor(...COLORS.muted);
    doc.text(
      normalizePdfText(title).slice(0, 70),
      MARGIN_X,
      PAGE_HEIGHT - 9.5
    );
    doc.text(
      `Page ${page} of ${pageCount}`,
      PAGE_WIDTH - MARGIN_X,
      PAGE_HEIGHT - 9.5,
      { align: 'right' }
    );
  }

  doc.save(`${sanitizeFileName(title)}.pdf`);
};
