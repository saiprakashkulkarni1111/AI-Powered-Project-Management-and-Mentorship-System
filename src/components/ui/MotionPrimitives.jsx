import React from 'react';
import { motion } from 'framer-motion';

export const AE_SPRING = { type: 'spring', stiffness: 320, damping: 28, mass: 0.9 };
export const AE_EASE = [0.16, 1, 0.3, 1];

export const SectionCard = ({
  children,
  className = '',
  interactive = false,
  delay = 0,
  ...props
}) => (
  <motion.div
    initial={{ opacity: 0, y: 8 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.28, delay, ease: AE_EASE }}
    className={`rounded-2xl ${interactive ? 'glass-panel-interactive' : 'glass-panel'} ${className}`}
    {...props}
  >
    {children}
  </motion.div>
);

export const BrandMark = ({ size = 'md', showTagline = false, compactTagline = false }) => {
  const dims = size === 'sm' ? 'w-8 h-8' : size === 'lg' ? 'w-11 h-11' : 'w-9 h-9';
  return (
    <div className="flex items-center gap-2.5 shrink-0 min-w-0">
      <div
        className={`relative ${dims} rounded-xl bg-gradient-to-br from-[#00F2FE] via-indigo-500 to-violet-600 p-[1px] shadow-lg shadow-indigo-500/20 shrink-0`}
      >
        <div className="w-full h-full rounded-[11px] bg-[#0B0F1E] flex items-center justify-center">
          <svg
            viewBox="0 0 24 24"
            className={size === 'sm' ? 'w-4 h-4' : 'w-5 h-5'}
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M12 2.5L20.5 7.5V16.5L12 21.5L3.5 16.5V7.5L12 2.5Z"
              stroke="url(#ae-mark-grad)"
              strokeWidth="1.6"
              strokeLinejoin="round"
            />
            <path
              d="M12 6.5L16.5 15.5H7.5L12 6.5Z"
              fill="url(#ae-mark-grad)"
              fillOpacity="0.88"
            />
            <circle cx="12" cy="13" r="1.4" fill="#0B0F1E" />
            <defs>
              <linearGradient id="ae-mark-grad" x1="3" y1="2" x2="21" y2="22" gradientUnits="userSpaceOnUse">
                <stop stopColor="#00F2FE" />
                <stop offset="0.55" stopColor="#818CF8" />
                <stop offset="1" stopColor="#C084FC" />
              </linearGradient>
            </defs>
          </svg>
        </div>
      </div>
      <div className="min-w-0">
        <div className="flex items-center gap-1.5">
          <span className="font-extrabold tracking-[0.14em] text-sm text-white leading-tight">
            AETHERIS
          </span>
        </div>
        {showTagline && (
          <p
            className={`text-[10px] leading-snug text-[#94A3B8] ${
              compactTagline ? 'hidden xl:block whitespace-nowrap' : 'whitespace-normal'
            }`}
          >
            AI-Powered Project Management &amp; Mentorship
          </p>
        )}
      </div>
    </div>
  );
};
