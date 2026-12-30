import React, { useState, useCallback, useEffect } from 'react';
import { AppProvider, useApp } from './context/AppContext';
import { RouterProvider, useRouter } from './context/RouterContext';
import { AmbientBackground } from './components/common/AmbientBackground';
import { AppSidebar } from './components/common/AppSidebar';
import { TopNavigation } from './components/common/TopNavigation';
import { CommandPalette } from './components/common/CommandPalette';
import { DocumentAnnotationModal } from './components/mentor/DocumentAnnotationModal';
import { CreateTaskModal } from './components/student/CreateTaskModal';
import { AuthModal } from './components/auth/AuthModal';
import { HomePage } from './components/public/HomePage';
import { LoginPage } from './components/auth/LoginPage';
import { GetStartedPage } from './components/auth/GetStartedPage';
import { StudentOnboardingWizard } from './components/auth/StudentOnboardingWizard';

import { StudentDashboard } from './components/student/StudentDashboard';
import { FloatingMentorLauncher } from './components/student/FloatingMentorLauncher';
import { MentorDashboard } from './components/mentor/MentorDashboard';
import { AdminDashboard } from './components/admin/AdminDashboard';

const PUBLIC_AUTH_ROUTES = new Set(['/login', '/get-started']);
const PROTECTED_WORKSPACE_ROUTES = new Set(['/workspace', '/dashboard', '/onboarding']);

const AppContent = () => {
  const { role, authUser, authLoading } = useApp();
  const { pathname, navigate } = useRouter();
  // Traditional hamburger navigation drawer: ALWAYS hidden by default across all viewports
  const [navDrawerOpen, setNavDrawerOpen] = useState(false);

  const toggleNavDrawer = useCallback(() => setNavDrawerOpen((prev) => !prev), []);
  const closeNavDrawer = useCallback(() => setNavDrawerOpen(false), []);

  const needsStudentOnboarding =
    Boolean(authUser) &&
    role === 'student' &&
    authUser.onboardingRequired &&
    !authUser.onboardingCompleted;

  useEffect(() => {
    if (authLoading) return;

    if (authUser) {
      // Redirect authenticated users away from Login / Get Started without dropping session
      if (PUBLIC_AUTH_ROUTES.has(pathname)) {
        navigate(needsStudentOnboarding ? '/onboarding' : '/workspace', { replace: true });
      }
      // Enforce mandatory student onboarding path when attempting to open workspace
      if (needsStudentOnboarding && (pathname === '/workspace' || pathname === '/dashboard')) {
        navigate('/onboarding', { replace: true });
      }
      // Once onboarding finishes, transition from /onboarding to /workspace
      if (!needsStudentOnboarding && pathname === '/onboarding') {
        navigate('/workspace', { replace: true });
      }
      return;
    }

    // Redirect unauthenticated users attempting to access protected workspace routes to /login
    if (PROTECTED_WORKSPACE_ROUTES.has(pathname)) {
      navigate('/login', { replace: true });
    }
  }, [authLoading, authUser, pathname, needsStudentOnboarding, navigate]);

  // Also clear drawer when navigating back to public pages
  useEffect(() => {
    if (pathname === '/' || PUBLIC_AUTH_ROUTES.has(pathname)) {
      setNavDrawerOpen(false);
    }
  }, [pathname]);

  const renderContent = () => {
    if (authLoading) {
      return (
        <div className="flex-1 flex flex-col items-center justify-center gap-3 text-xs text-[#94A3B8]">
          <div className="w-8 h-8 rounded-full border-2 border-[#00F2FE]/30 border-t-[#00F2FE] animate-spin" />
          <span>Loading AETHERIS Workspace...</span>
        </div>
      );
    }

    // Public Home page is the default landing page at "/" (preserves session if logged in)
    if (pathname === '/') {
      return <HomePage />;
    }

    // Unauthenticated public auth routes
    if (!authUser) {
      if (pathname === '/login') {
        return <LoginPage initialMode="login" activePath="/login" />;
      }
      if (pathname === '/get-started') {
        return <GetStartedPage />;
      }
      return <HomePage />;
    }

    // Authenticated user on /login or /get-started while redirect effect runs
    if (PUBLIC_AUTH_ROUTES.has(pathname)) {
      return null;
    }

    // Mandatory onboarding gate for newly registered students
    if (needsStudentOnboarding) {
      return <StudentOnboardingWizard isAuthenticated initialStep={2} />;
    }

    // Authenticated Role Workspace (Preserves traditional hamburger navigation)
    return (
      <div className="flex flex-col min-h-screen w-full">
        <TopNavigation isNavOpen={navDrawerOpen} onToggleNav={toggleNavDrawer} />

        <AppSidebar isOpen={navDrawerOpen} onClose={closeNavDrawer} />

        {/* Full-width workspace — zero reserved sidebar space */}
        <main className="flex-1 w-full max-w-[1600px] mx-auto px-4 sm:px-6 lg:px-8 py-6 pb-24">
          {role === 'student' && <StudentDashboard />}
          {(role === 'mentor' || role === 'faculty') && <MentorDashboard />}
          {role === 'admin' && <AdminDashboard />}
        </main>

        {/* Global Assistants & Modals */}
        <FloatingMentorLauncher />
        <CommandPalette />
        <DocumentAnnotationModal />
        <CreateTaskModal />
        <AuthModal />
      </div>
    );
  };

  return (
    <div className="relative min-h-screen flex flex-col font-sans selection:bg-[#38BDF8]/30 selection:text-white">
      <AmbientBackground />
      {renderContent()}
    </div>
  );
};

export default function App() {
  return (
    <RouterProvider>
      <AppProvider>
        <AppContent />
      </AppProvider>
    </RouterProvider>
  );
}
