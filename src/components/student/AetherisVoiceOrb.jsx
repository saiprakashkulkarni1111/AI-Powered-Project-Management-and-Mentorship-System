import React from 'react';

const STATE_CONFIG = {
  idle: {
    label: 'Ready',
    ring: 'from-indigo-500/40 via-violet-500/30 to-sky-400/40',
    core: 'from-indigo-500 via-violet-500 to-sky-400',
    glow: 'shadow-indigo-500/30',
    pulseClass: '',
    dot: 'bg-indigo-400',
  },
  listening: {
    label: 'Listening',
    ring: 'from-sky-400/60 via-cyan-400/50 to-indigo-500/50',
    core: 'from-cyan-400 via-sky-500 to-indigo-600',
    glow: 'shadow-cyan-400/50',
    pulseClass: 'animate-ping motion-reduce:animate-none',
    dot: 'bg-cyan-300',
  },
  processing: {
    label: 'Thinking',
    ring: 'from-violet-400/60 via-fuchsia-500/40 to-indigo-400/60',
    core: 'from-violet-500 via-indigo-500 to-blue-500',
    glow: 'shadow-violet-500/50',
    pulseClass: 'animate-spin motion-reduce:animate-none',
    dot: 'bg-violet-300',
  },
  speaking: {
    label: 'Speaking',
    ring: 'from-emerald-400/55 via-sky-400/45 to-violet-500/50',
    core: 'from-emerald-400 via-sky-400 to-indigo-500',
    glow: 'shadow-emerald-400/45',
    pulseClass: 'animate-pulse motion-reduce:animate-none',
    dot: 'bg-emerald-300',
  },
  error: {
    label: 'Voice Notice',
    ring: 'from-rose-500/60 via-orange-500/40 to-rose-400/50',
    core: 'from-rose-500 via-red-500 to-amber-500',
    glow: 'shadow-rose-500/40',
    pulseClass: '',
    dot: 'bg-rose-400',
  },
};

export const AetherisVoiceOrb = ({ state = 'idle', size = 'sm', showLabel = false, light = false }) => {
  const safeState = STATE_CONFIG[state] ? state : 'idle';
  const cfg = STATE_CONFIG[safeState];
  const isLg = size === 'lg';
  const showWave = safeState === 'listening' || safeState === 'speaking';

  return (
    <div
      role="status"
      aria-live="polite"
      data-testid="aetheris-voice-orb"
      data-state={safeState}
      className="inline-flex items-center gap-2.5 select-none"
    >
      <div className={`relative flex items-center justify-center ${isLg ? 'w-16 h-16' : 'w-9 h-9'}`}>
        {/* Outer reactive aura */}
        <div
          className={`absolute inset-0 rounded-full bg-gradient-to-tr ${cfg.ring} blur-md opacity-80 ${
            safeState === 'processing' ? 'animate-spin motion-reduce:animate-none' : ''
          }`}
        />
        {/* Animated outer ring only when actively engaged */}
        {cfg.pulseClass && (
          <div
            className={`absolute ${
              isLg ? '-inset-1' : '-inset-0.5'
            } rounded-full border border-white/25 bg-gradient-to-tr ${cfg.ring} opacity-40 ${cfg.pulseClass}`}
          />
        )}
        {/* Core gradient sphere */}
        <div
          className={`relative ${
            isLg ? 'w-12 h-12' : 'w-7 h-7'
          } rounded-full bg-gradient-to-br ${cfg.core} shadow-lg ${cfg.glow} flex items-center justify-center border border-white/30`}
        >
          {showWave ? (
            <div className={`flex items-center ${isLg ? 'gap-1 h-5' : 'gap-0.5 h-3'}`} aria-hidden="true">
              {[0.55, 1, 0.75, 0.9].map((h, idx) => (
                <span
                  key={idx}
                  className={`${
                    isLg ? 'w-1' : 'w-0.5'
                  } rounded-full bg-white/95 animate-pulse motion-reduce:animate-none`}
                  style={{
                    height: `${Math.round(h * 100)}%`,
                    animationDelay: `${idx * 120}ms`,
                  }}
                />
              ))}
            </div>
          ) : (
            <span
              className={`${isLg ? 'w-3 h-3' : 'w-1.5 h-1.5'} rounded-full bg-white/90 ${
                safeState === 'processing' ? 'animate-ping motion-reduce:animate-none' : ''
              }`}
            />
          )}
        </div>
      </div>

      {showLabel && (
        <div className="flex flex-col leading-tight">
          <span className={`text-[11px] font-semibold flex items-center gap-1.5 ${light ? 'text-slate-800' : 'text-slate-100'}`}>
            <span className={`w-1.5 h-1.5 rounded-full ${cfg.dot}`} />
            {cfg.label}
          </span>
          <span className={`text-[10px] ${light ? 'text-slate-500' : 'text-slate-400'}`}>
            AI Voice State
          </span>
        </div>
      )}
    </div>
  );
};
