/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        space: {
          dark: '#06070B',
          purple: '#181224',
          modal: 'rgba(28, 20, 42, 0.82)',
          panel: 'rgba(24, 18, 36, 0.58)',
        },
        cyan: {
          vibrant: '#00F2FE',
          glow: 'rgba(0, 242, 254, 0.35)',
        },
        teal: {
          track: '#14B8A6',
        },
        accent: {
          green: '#10B981',
          pink: '#FF007F',
          orange: '#FF6B00',
          blue: '#3B82F6',
          gold: '#F59E0B',
          indigo: '#6366F1',
        },
        ae: {
          bg: 'var(--ae-bg)',
          surface: 'var(--ae-surface)',
          text: 'var(--ae-text)',
          muted: 'var(--ae-text-muted)',
          border: 'var(--ae-border)',
          accent: 'var(--ae-accent)',
        }
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      boxShadow: {
        'neon-cyan': '0 0 24px -2px rgba(0, 242, 254, 0.45)',
        'neon-cyan-lg': '0 0 36px 0 rgba(0, 242, 254, 0.65)',
        'neon-pink': '0 0 20px -2px rgba(255, 0, 127, 0.4)',
        'warm-orange': '0 0 20px -2px rgba(255, 107, 0, 0.4)',
        'glass-panel': 'var(--ae-shadow-panel)',
        'glass-modal': 'var(--ae-shadow-modal)',
      },
      animation: {
        'mesh-slow': 'mesh 25s ease-in-out infinite alternate',
        'pulse-subtle': 'pulse 3s cubic-bezier(0.4, 0, 6, 1) infinite',
        'orbit-slow': 'ae-spin 42s linear infinite',
        'orbit-reverse': 'ae-spin-reverse 56s linear infinite',
        'float-gentle': 'ae-float 7s ease-in-out infinite',
      },
      keyframes: {
        mesh: {
          '0%': { transform: 'scale(1) translate(0px, 0px) rotate(0deg)' },
          '50%': { transform: 'scale(1.08) translate(30px, -20px) rotate(3deg)' },
          '100%': { transform: 'scale(1) translate(-20px, 15px) rotate(-2deg)' },
        },
        'ae-spin': {
          '0%': { transform: 'rotate(0deg)' },
          '100%': { transform: 'rotate(360deg)' },
        },
        'ae-spin-reverse': {
          '0%': { transform: 'rotate(360deg)' },
          '100%': { transform: 'rotate(0deg)' },
        },
        'ae-float': {
          '0%, 100%': { transform: 'translateY(0px)' },
          '50%': { transform: 'translateY(-8px)' },
        },
      }
    },
  },
  plugins: [],
}
