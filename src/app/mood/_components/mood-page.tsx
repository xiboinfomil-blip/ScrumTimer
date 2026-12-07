'use client';

import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { useEffect, useState } from 'react';
import { ScreenTabs } from '@/components/ui/screen-tabs';
import { segmentedTabs } from '@/components/ui/styles';
import { useTeam } from '@/providers/team-provider';
import { useStepGuard } from '@/hooks/team/use-step-guard';
import { MoodMeter } from './mood-meter';
import { MoodCheckin } from './mood-checkin';
import { MoodIcon } from './mood-icon';
import { useViewMotion } from '@/hooks/motion/use-view-motion';
import { WorkflowHeading } from '@/components/ui/workflow-heading';
import { prepareRandomActivity, useLocalMeter } from '@/hooks/meeting/use-local-meter';
import { localMeters } from '@/lib/mood/local-meters';
import { LocalMeterPanel } from './local-meter-panel';
import { useNotify } from '@/providers/notification-provider';

export function MoodPage() {
  const allowed = useStepGuard('mood');
  const { activeTeamId, legacySession, state } = useTeam();
  const params = useSearchParams();
  const { data } = useLocalMeter(activeTeamId);
  const notify = useNotify();
  const [preparedDay, setPreparedDay] = useState<string | null>(null);
  const preparationKey = activeTeamId && data ? `${activeTeamId}:${data.day}` : null;
  const activity = legacySession && params.get('resume') === 'timer' ? undefined : localMeters.find(item => item.id === data?.meter);
  const [view, setView] = useState<'meter' | 'people'>('meter');
  const panels = useViewMotion(view);
  useEffect(() => {
    if (!allowed || !activeTeamId || !data || preparedDay === preparationKey) return;
    const preserve = Boolean(state.session.length || (!data.meter && state.roster.some(person => person.mood !== null)));
    const prepared = prepareRandomActivity(activeTeamId, preserve);
    if (prepared.unavailable) notify('Activité enregistrée en mémoire seulement : le stockage de ce navigateur est indisponible.', 'warning');
    setPreparedDay(preparationKey);
  }, [allowed, activeTeamId, data, state.session.length, state.roster, notify, preparedDay, preparationKey]);
  if (!allowed || !preparationKey || preparedDay !== preparationKey) return null;
  return (
    <div id="mood-page" className="mx-auto flex min-h-0 w-full flex-1 flex-col gap-3 overflow-y-auto text-ink max-[650px]:gap-2 [@media(max-height:650px)]:gap-1">
      <WorkflowHeading step={2} title="Humeurs" description={activity ? 'Activité du jour' : 'Le baromètre du jour'} action={<Link href={`/participants?team=${activeTeamId}`} aria-label="Retour aux participants" className="inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-lg border border-line bg-white px-3 text-xs font-semibold text-muted hover:border-brand/30 hover:bg-blue-50 hover:text-brand"><MoodIcon name="back" /><span className="max-[650px]:sr-only">Participants</span></Link>} />
      <ScreenTabs
        className={`${segmentedTabs} h-13 border border-slate-200/70 p-1 [&>button]:min-h-11 min-[800px]:hidden [@media(max-height:650px)]:h-11 [@media(max-height:650px)]:border-0 [@media(max-height:650px)]:p-0`}
        label="Panneau du bilan" value={view} onChange={setView}
        tabs={[{ value: 'meter', label: activity ? 'Activité' : 'Baromètre' }, { value: 'people', label: 'Humeurs de l’équipe' }]} />
      <div ref={panels} className={`grid min-h-0 min-w-0 flex-1 grid-cols-[minmax(0,1.5fr)_minmax(340px,.85fr)] items-stretch gap-4 max-[800px]:grid-cols-[minmax(0,1fr)] max-[650px]:gap-2 ${activity ? view === 'people' ? 'min-h-[540px] shrink-0' : 'min-h-[520px] shrink-0 min-[800px]:min-h-[540px]' : view === 'people' ? 'min-h-[480px] shrink-0 min-[800px]:[@media(max-height:650px)]:min-h-0 min-[800px]:[@media(max-height:650px)]:shrink' : 'min-[800px]:min-h-[480px] min-[800px]:shrink-0 min-[800px]:[@media(max-height:650px)]:min-h-0 min-[800px]:[@media(max-height:650px)]:shrink'}`} data-view={view}>
        {data && (activity ? <div className={`flex min-h-0 min-w-0 flex-1 flex-col gap-2 ${view === 'meter' ? '' : 'max-[800px]:hidden'}`}>
          <LocalMeterPanel onShowPeople={() => setView('people')} />
        </div> : <MoodMeter mobileVisible={view === 'meter'} onShowPeople={() => setView('people')} className={view === 'meter' ? '' : 'max-[800px]:hidden'} />)}
        <MoodCheckin className={view === 'people' ? '' : 'max-[800px]:hidden'} />
      </div>
    </div>
  );
}