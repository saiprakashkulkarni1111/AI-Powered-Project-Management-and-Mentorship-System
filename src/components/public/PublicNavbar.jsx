import React, { useState } from 'react';
import { Menu, X, ArrowRight, LayoutDashboard } from 'lucide-react';
import { BrandMark } from '../ui/MotionPrimitives';
import { ThemeToggle } from '../common/ThemeToggle';
import { PublicLink, useRouter } from '../../context/RouterContext';

const PUBLIC_NAV_LINKS = [
  { to: '/', label: 'Home' },
  { to: '/login', label: 'Login' },
  { to: '/get-started', label: 'Get Started' },
];

export const PublicNavbar = ({ activePath = null, authUser = null }) => {
  const { pathname, navigate } = useRouter();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const currentPath = activePath || pathname || '/';

  const handleNavClick = (to) => {
    setMobileMenuOpen(false);
    navigate(to);
  };

  return (
    <header
      className="sticky top-0 z-40 w-full border-b border-white/[0.08] bg-[color:var(--ae-bg)]/80 backdrop-blur-xl transition-colors"
      data-testid="public-navbar"
    >
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
        {/* AETHERIS Logo */}
        <PublicLink
          to="/"
          aria-label="AETHERIS Home"
          className="focus:outline-none focus:ring-2 focus:ring-[#22D3EE] rounded-xl"
        >
          <BrandMark size="sm" showTagline compactTagline />
        </PublicLink>

        {/* Desktop Navigation Links */}
        <nav aria-label="Public navigation" className="hidden md:flex items-center gap-1.5">
          {PUBLIC_NAV_LINKS.map((item) => {
            const isActive = currentPath === item.to;
            const isPrimary = item.to === '/get-started';

            if (isPrimary) {
              return (
                <PublicLink
                  key={item.to}
                  to={item.to}
                  aria-current={isActive ? 'page' : undefined}
                  className={`ml-2 px-4 py-2 rounded-xl text-xs font-bold inline-flex items-center gap-1.5 transition-all ${
                    isActive
                      ? 'bg-[#00F2FE] text-[#06070B] shadow-md shadow-cyan-500/20'
                      : 'btn-neon-cyan'
                  }`}
                >
                  <span>{item.label}</span>
                  <ArrowRight className="w-3.5 h-3.5" strokeWidth={2.2} />
                </PublicLink>
              );
            }

            return (
              <PublicLink
                key={item.to}
                to={item.to}
                aria-current={isActive ? 'page' : undefined}
                className={`px-3.5 py-2 rounded-xl text-xs font-semibold transition-colors ${
                  isActive
                    ? 'bg-white/[0.1] text-[#00F2FE] border border-[#00F2FE]/35'
                    : 'text-[#CBD5E1] hover:text-white hover:bg-white/[0.06] border border-transparent'
                }`}
              >
                {item.label}
              </PublicLink>
            );
          })}

          {authUser && (
            <PublicLink
              to="/workspace"
              className="ml-1 px-3.5 py-2 rounded-xl text-xs font-semibold inline-flex items-center gap-1.5 border border-emerald-400/35 bg-emerald-500/12 text-emerald-300 hover:bg-emerald-500/20 transition-colors"
            >
              <LayoutDashboard className="w-3.5 h-3.5" />
              <span>Workspace</span>
            </PublicLink>
          )}

          <div className="ml-2 pl-2 border-l border-white/[0.1]">
            <ThemeToggle compact />
          </div>
        </nav>

        {/* Mobile / Tablet Controls */}
        <div className="flex md:hidden items-center gap-2">
          <ThemeToggle compact />
          <button
            type="button"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            aria-label={mobileMenuOpen ? 'Close public menu' : 'Open public menu'}
            aria-expanded={mobileMenuOpen}
            data-testid="public-mobile-menu-toggle"
            className="w-9 h-9 rounded-xl glass-panel flex items-center justify-center text-[#CBD5E1] hover:text-white"
          >
            {mobileMenuOpen ? <X className="w-4 h-4" /> : <Menu className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {/* Mobile Dropdown Navigation */}
      {mobileMenuOpen && (
        <div
          className="md:hidden border-t border-white/[0.08] bg-[color:var(--ae-bg-elevated)]/95 backdrop-blur-xl px-4 py-3 space-y-1.5"
          data-testid="public-mobile-menu"
        >
          {PUBLIC_NAV_LINKS.map((item) => {
            const isActive = currentPath === item.to;
            return (
              <button
                key={item.to}
                type="button"
                onClick={() => handleNavClick(item.to)}
                className={`w-full text-left px-3.5 py-2.5 rounded-xl text-xs font-semibold transition-colors ${
                  item.to === '/get-started'
                    ? 'btn-neon-cyan flex items-center justify-between'
                    : isActive
                    ? 'bg-[#00F2FE]/15 text-[#00F2FE] border border-[#00F2FE]/30'
                    : 'text-[#CBD5E1] hover:bg-white/[0.06] hover:text-white'
                }`}
              >
                <span>{item.label}</span>
                {item.to === '/get-started' && <ArrowRight className="w-3.5 h-3.5" />}
              </button>
            );
          })}
          {authUser && (
            <button
              type="button"
              onClick={() => handleNavClick('/workspace')}
              className="w-full text-left px-3.5 py-2.5 rounded-xl text-xs font-semibold border border-emerald-400/35 bg-emerald-500/12 text-emerald-300 flex items-center gap-2"
            >
              <LayoutDashboard className="w-3.5 h-3.5" />
              <span>Go to Workspace</span>
            </button>
          )}
        </div>
      )}
    </header>
  );
};
