import React, { useMemo, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { oneLight, vscDarkPlus } from 'react-syntax-highlighter/dist/esm/styles/prism';
import { Check, Copy } from 'lucide-react';

const SAFE_URL_PROTOCOLS = new Set(['http:', 'https:', 'mailto:']);

function sanitizeMarkdownUrl(url) {
  if (!url || typeof url !== 'string') return '';
  const trimmed = url.trim();
  if (trimmed.startsWith('#') || trimmed.startsWith('/')) {
    return trimmed;
  }
  try {
    const parsed = new URL(trimmed);
    return SAFE_URL_PROTOCOLS.has(parsed.protocol) ? trimmed : '';
  } catch {
    return '';
  }
}

function normalizeMarkdownText(raw) {
  if (raw === null || raw === undefined) return '';
  let text = String(raw);
  // Only fix double-escaped newlines if the string has literal \n sequences and zero real newlines
  if (!text.includes('\n') && text.includes('\\n')) {
    text = text.replace(/\\r\\n/g, '\n').replace(/\\n/g, '\n');
  }
  return text.replace(/\r\n/g, '\n');
}

const CodeBlock = ({ language, code, isLight }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard API unavailable in restricted contexts
    }
  };

  return (
    <div
      className={`my-3 rounded-xl overflow-hidden border ${
        isLight
          ? 'border-slate-200 bg-slate-50'
          : 'border-white/[0.1] bg-[#0B0E17]'
      }`}
    >
      <div
        className={`flex items-center justify-between px-3.5 py-1.5 text-[11px] font-mono-tabular border-b ${
          isLight
            ? 'bg-slate-100 border-slate-200 text-slate-600'
            : 'bg-white/[0.04] border-white/[0.08] text-[#94A3B8]'
        }`}
      >
        <span className="uppercase tracking-wider">{language || 'code'}</span>
        <button
          type="button"
          onClick={handleCopy}
          aria-label="Copy code block"
          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded transition-colors ${
            isLight
              ? 'hover:bg-slate-200 text-slate-700'
              : 'hover:bg-white/[0.08] text-[#CBD5E1]'
          }`}
        >
          {copied ? (
            <>
              <Check className="w-3 h-3 text-emerald-400" />
              <span className="text-emerald-400">Copied</span>
            </>
          ) : (
            <>
              <Copy className="w-3 h-3" />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <div className="overflow-x-auto">
        <SyntaxHighlighter
          language={language || 'text'}
          style={isLight ? oneLight : vscDarkPlus}
          PreTag="div"
          customStyle={{
            margin: 0,
            padding: '0.85rem 1rem',
            background: 'transparent',
            fontSize: '12px',
            lineHeight: '1.55',
          }}
          codeTagProps={{
            style: {
              fontFamily: "'JetBrains Mono', ui-monospace, SFMono-Regular, monospace",
            },
          }}
        >
          {code}
        </SyntaxHighlighter>
      </div>
    </div>
  );
};

export const MarkdownRenderer = ({ content, theme = 'dark', className = '' }) => {
  const isLight = theme === 'light';
  const normalized = useMemo(() => normalizeMarkdownText(content), [content]);

  const components = useMemo(
    () => ({
      h1: ({ children }) => (
        <h1
          className={`text-base font-bold mt-4 mb-2 pb-1 border-b ${
            isLight
              ? 'text-slate-900 border-slate-200'
              : 'text-white border-white/[0.1]'
          }`}
        >
          {children}
        </h1>
      ),
      h2: ({ children }) => (
        <h2
          className={`text-sm font-bold mt-3.5 mb-1.5 ${
            isLight ? 'text-slate-900' : 'text-white'
          }`}
        >
          {children}
        </h2>
      ),
      h3: ({ children }) => (
        <h3
          className={`text-[13px] font-semibold mt-3 mb-1 ${
            isLight ? 'text-slate-800' : 'text-[#F1F5F9]'
          }`}
        >
          {children}
        </h3>
      ),
      h4: ({ children }) => (
        <h4
          className={`text-xs font-semibold mt-2.5 mb-1 ${
            isLight ? 'text-slate-700' : 'text-[#CBD5E1]'
          }`}
        >
          {children}
        </h4>
      ),
      p: ({ children }) => (
        <p className="text-[13px] leading-[1.65] my-2 first:mt-0 last:mb-0">
          {children}
        </p>
      ),
      ul: ({ children }) => (
        <ul className="list-disc pl-5 my-2 space-y-1 text-[13px] leading-[1.6]">
          {children}
        </ul>
      ),
      ol: ({ children }) => (
        <ol className="list-decimal pl-5 my-2 space-y-1 text-[13px] leading-[1.6]">
          {children}
        </ol>
      ),
      li: ({ children }) => <li className="pl-0.5">{children}</li>,
      blockquote: ({ children }) => (
        <blockquote
          className={`my-2.5 pl-3.5 py-1 border-l-2 italic text-[13px] ${
            isLight
              ? 'border-sky-500 bg-sky-50/70 text-slate-700'
              : 'border-[#00F2FE]/60 bg-white/[0.03] text-[#CBD5E1]'
          }`}
        >
          {children}
        </blockquote>
      ),
      hr: () => (
        <hr
          className={`my-3.5 border-0 border-t ${
            isLight ? 'border-slate-200' : 'border-white/[0.1]'
          }`}
        />
      ),
      strong: ({ children }) => (
        <strong className={`font-semibold ${isLight ? 'text-slate-950' : 'text-white'}`}>
          {children}
        </strong>
      ),
      em: ({ children }) => <em className="italic">{children}</em>,
      a: ({ href, children }) => {
        const safeHref = sanitizeMarkdownUrl(href);
        if (!safeHref) {
          return <span className="underline decoration-dotted">{children}</span>;
        }
        return (
          <a
            href={safeHref}
            target="_blank"
            rel="noopener noreferrer"
            className={`underline underline-offset-2 transition-colors ${
              isLight
                ? 'text-sky-700 hover:text-sky-900'
                : 'text-[#38BDF8] hover:text-[#00F2FE]'
            }`}
          >
            {children}
          </a>
        );
      },
      table: ({ children }) => (
        <div
          className={`my-3 w-full overflow-x-auto rounded-xl border ${
            isLight ? 'border-slate-200' : 'border-white/[0.1]'
          }`}
        >
          <table className="min-w-full text-left border-collapse text-xs">
            {children}
          </table>
        </div>
      ),
      thead: ({ children }) => (
        <thead
          className={
            isLight
              ? 'bg-slate-100 text-slate-700 border-b border-slate-200'
              : 'bg-white/[0.05] text-[#CBD5E1] border-b border-white/[0.1]'
          }
        >
          {children}
        </thead>
      ),
      tbody: ({ children }) => (
        <tbody
          className={
            isLight
              ? 'divide-y divide-slate-200/80'
              : 'divide-y divide-white/[0.06]'
          }
        >
          {children}
        </tbody>
      ),
      tr: ({ children }) => (
        <tr
          className={
            isLight
              ? 'even:bg-slate-50/60 hover:bg-slate-100/70'
              : 'even:bg-white/[0.02] hover:bg-white/[0.04]'
          }
        >
          {children}
        </tr>
      ),
      th: ({ children }) => (
        <th className="px-3 py-2 font-semibold whitespace-nowrap">{children}</th>
      ),
      td: ({ children }) => (
        <td className="px-3 py-2 align-top">{children}</td>
      ),
      pre: ({ children }) => <>{children}</>,
      code: ({ className: codeClassName, children, ...rest }) => {
        const match = /language-([\w-]+)/.exec(codeClassName || '');
        const rawCode = String(children || '').replace(/\n$/, '');
        const isBlock = Boolean(match) || rawCode.includes('\n');

        if (isBlock) {
          return (
            <CodeBlock
              language={match ? match[1] : 'text'}
              code={rawCode}
              isLight={isLight}
            />
          );
        }

        return (
          <code
            {...rest}
            className={`px-1.5 py-0.5 rounded text-[11.5px] font-mono-tabular ${
              isLight
                ? 'bg-slate-100 text-slate-800 border border-slate-200'
                : 'bg-white/[0.08] text-[#7DD3FC] border border-white/[0.08]'
            }`}
          >
            {children}
          </code>
        );
      },
    }),
    [isLight]
  );

  return (
    <div
      className={`mentor-markdown break-words ${
        isLight ? 'text-slate-800' : 'text-[#E2E8F0]'
      } ${className}`}
    >
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        urlTransform={sanitizeMarkdownUrl}
        components={components}
      >
        {normalized}
      </ReactMarkdown>
    </div>
  );
};
