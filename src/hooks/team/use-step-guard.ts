'use client';

import { useEffect } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { useTeam } from '@/providers/team-provider';
import { hasValidSession } from '@/lib/team/team-storage';
import { useLocalMeter } from '@/hooks/meeting/use-local-meter';

export function useStepGuard(step: 'mood' | 'timer') {
  const { state, ready, activeTeamId, sessionMatchesActivity, legacySession } = useTeam();
  const { data: activity } = useLocalMeter(activeTeamId);
  const router = useRouter();
  const pathname = usePathname();
  const hasPeople = state.roster.some(person => person.present);
  const allowed = ready && hasPeople && (step !== 'timer' || (activity !== null && sessionMatchesActivity() && hasValidSession(state, legacySession ? null : activity)));
  useEffect(() => {
    // Native context navigation can precede Next's replacement of old children.
    if (!ready || (step === 'timer' && !activity) || pathname !== `/${step}` || window.location.pathname !== `/${step}`) return;
    if (!hasPeople) router.replace('/participants');
    else if (step === 'timer' && (!sessionMatchesActivity() || !hasValidSession(state, legacySession ? null : activity))) router.replace('/mood');
  }, [ready, hasPeople, state, step, router, pathname, activity, sessionMatchesActivity, legacySession]);
  return allowed;
}