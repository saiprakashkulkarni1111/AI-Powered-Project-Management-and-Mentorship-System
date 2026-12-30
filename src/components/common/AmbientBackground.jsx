import React from 'react';
import { useTheme } from '../../context/ThemeContext';

export const AmbientBackground = () => {
  const { isDark } = useTheme();

  if (!isDark) {
    return (
      <div className="fixed inset-0 pointer-events-none -z-10 overflow-hidden bg-[#F4F7FB] transition-colors duration-300">
        <div
          className="absolute -top-[18%] left-1/2 -translate-x-1/2 w-[90vw] h-[55vw] rounded-full blur-[130px] opacity-60 animate-mesh-slow"
          style={{
            background: 'radial-gradient(circle, rgba(99, 102, 241, 0.16) 0%, rgba(56, 189, 248, 0.10) 45%, rgba(244, 247, 251, 0) 75%)',
          }}
        />
        <div
          className="absolute -bottom-[20%] -left-[10%] w-[60vw] h-[60vw] rounded-full blur-[130px] opacity-55 animate-mesh-slow"
          style={{
            background: 'radial-gradient(circle, rgba(14, 165, 233, 0.14) 0%, rgba(20, 184, 166, 0.08) 50%, rgba(244, 247, 251, 0) 75%)',
            animationDelay: '-10s',
          }}
        />
        <div
          className="absolute -bottom-[15%] -right-[8%] w-[55vw] h-[55vw] rounded-full blur-[130px] opacity-50 animate-mesh-slow"
          style={{
            background: 'radial-gradient(circle, rgba(124, 58, 237, 0.12) 0%, rgba(16, 185, 129, 0.06) 55%, rgba(244, 247, 251, 0) 80%)',
            animationDelay: '-18s',
          }}
        />
        <div
          className="absolute inset-0 opacity-[0.4]"
          style={{
            backgroundImage: 'linear-gradient(rgba(15, 23, 42, 0.03) 1px, transparent 1px), linear-gradient(90deg, rgba(15, 23, 42, 0.03) 1px, transparent 1px)',
            backgroundSize: '48px 48px',
          }}
        />
      </div>
    );
  }

  return (
    <div className="fixed inset-0 pointer-events-none -z-10 overflow-hidden bg-[#06070B] transition-colors duration-300">
      <div
        className="absolute -top-[10%] left-1/2 -translate-x-1/2 w-[90vw] h-[55vw] rounded-full blur-[140px] opacity-45 mix-blend-screen animate-mesh-slow"
        style={{
          background: 'radial-gradient(circle, #38125E 0%, #200B3B 50%, rgba(15, 6, 28, 0) 75%)',
        }}
      />
      <div
        className="absolute -bottom-[15%] -left-[10%] w-[65vw] h-[65vw] rounded-full blur-[150px] opacity-40 mix-blend-screen animate-mesh-slow"
        style={{
          background: 'radial-gradient(circle, #0F328C 0%, #09205C 45%, rgba(6, 15, 48, 0) 75%)',
          animationDelay: '-10s',
        }}
      />
      <div
        className="absolute -bottom-[10%] -right-[8%] w-[60vw] h-[60vw] rounded-full blur-[140px] opacity-35 mix-blend-screen animate-mesh-slow"
        style={{
          background: 'radial-gradient(circle, #0891B2 0%, #0E7490 35%, #064E3B 65%, rgba(6, 78, 59, 0) 80%)',
          animationDelay: '-18s',
        }}
      />
      <div className="absolute inset-0 noise-overlay opacity-80" />
      <div
        className="absolute inset-0 opacity-[0.025]"
        style={{
          backgroundImage: 'linear-gradient(rgba(255, 255, 255, 0.1) 1px, transparent 1px), linear-gradient(90deg, rgba(255, 255, 255, 0.1) 1px, transparent 1px)',
          backgroundSize: '48px 48px',
        }}
      />
    </div>
  );
};
