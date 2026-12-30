import React from 'react';
import { LoginPage } from './LoginPage';

/**
 * Dedicated Get Started (Account Creation) page at /get-started.
 * Reuses the verified registration flow, role selection, invitation code enforcement,
 * idempotent request IDs, and mandatory student onboarding wizard.
 */
export const GetStartedPage = () => {
  return <LoginPage initialMode="register" activePath="/get-started" />;
};
