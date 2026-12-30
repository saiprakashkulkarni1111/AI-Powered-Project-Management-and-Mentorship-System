import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';

export function normalizePathname(rawPath = '/') {
  if (!rawPath || typeof rawPath !== 'string') return '/';
  const clean = rawPath.split('?')[0].split('#')[0].trim();
  if (!clean || clean === '/') return '/';
  const withLead = clean.startsWith('/') ? clean : `/${clean}`;
  return withLead.length > 1 ? withLead.replace(/\/+$/, '') : '/';
}

const RouterContext = createContext(null);

export const RouterProvider = ({ children, initialPath = null }) => {
  const [pathname, setPathname] = useState(() => {
    if (initialPath !== null) return normalizePathname(initialPath);
    if (typeof window === 'undefined') return '/';
    return normalizePathname(window.location.pathname);
  });

  useEffect(() => {
    if (typeof window === 'undefined') return undefined;
    const handlePopState = () => {
      setPathname(normalizePathname(window.location.pathname));
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  const navigate = useCallback((to, { replace = false } = {}) => {
    const target = normalizePathname(to);
    if (typeof window !== 'undefined' && window.history) {
      const current = normalizePathname(window.location.pathname);
      if (current !== target) {
        if (replace) {
          window.history.replaceState({}, '', target);
        } else {
          window.history.pushState({}, '', target);
        }
      }
      if (!replace) {
        window.scrollTo?.({ top: 0, behavior: 'auto' });
      }
    }
    setPathname(target);
  }, []);

  const value = useMemo(
    () => ({
      pathname,
      navigate,
    }),
    [pathname, navigate]
  );

  return <RouterContext.Provider value={value}>{children}</RouterContext.Provider>;
};

export function useRouter() {
  const ctx = useContext(RouterContext);
  if (ctx) return ctx;

  // Safe fallback when a component is rendered standalone in unit tests without RouterProvider
  return {
    pathname: typeof window !== 'undefined' ? normalizePathname(window.location.pathname) : '/',
    navigate: (to, { replace = false } = {}) => {
      const target = normalizePathname(to);
      if (typeof window !== 'undefined' && window.history) {
        if (replace) {
          window.history.replaceState({}, '', target);
        } else {
          window.history.pushState({}, '', target);
        }
      }
    },
  };
}

export const PublicLink = ({
  to,
  replace = false,
  onClick,
  children,
  className = '',
  ...rest
}) => {
  const { navigate } = useRouter();
  const href = normalizePathname(to);

  const handleClick = (e) => {
    if (typeof onClick === 'function') {
      onClick(e);
    }
    if (
      e.defaultPrevented ||
      e.button !== 0 ||
      e.metaKey ||
      e.ctrlKey ||
      e.shiftKey ||
      e.altKey
    ) {
      return;
    }
    e.preventDefault();
    navigate(href, { replace });
  };

  return (
    <a href={href} onClick={handleClick} className={className} {...rest}>
      {children}
    </a>
  );
};
