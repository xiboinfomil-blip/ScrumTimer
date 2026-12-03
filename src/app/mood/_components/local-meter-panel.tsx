'use client';

import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/confirm-dialog';
import { localMeterTone, secondaryButton } from '@/components/ui/styles';
import { useLocalMeter } from '@/hooks/meeting/use-local-meter';
import { localMeters } from '@/lib/mood/local-meters';
import { useNotify } from '@/providers/notification-provider';
import { useTeam } from '@/providers/team-provider';
import { MoodIcon } from './mood-icon';

export function LocalMeterPanel({ onShowPeople }: { onShowPeople: () => void }) {
  const { activeTeamId, state } = useTeam();
  const { data, unavailable, update } = useLocalMeter(activeTeamId);
  const notify = useNotify();
  const [clearing, setClearing] = useState(false);
  const meter = localMeters.find(item => item.id === data?.meter);
  const present = state.roster.filter(person => person.present);
  if (!data || !meter) return null;

  return <>
    <section aria-labelledby="local-meter-title" data-activity-meter={meter.id} className="flex min-h-0 min-w-0 flex-1 flex-col gap-3 overflow-hidden rounded-lg border border-line border-t-2 border-t-accent bg-white p-4 max-[650px]:p-3 [@media(max-height:650px)]:gap-1 [@media(max-height:650px)]:p-2.5">
      <div className="shrink-0">
        <p className="text-[10px] font-semibold uppercase tracking-wide text-brand">Activité pour toute l’équipe</p>
        <h2 id="local-meter-title" className="text-lg font-bold">{meter.title}</h2>
        <p className="text-xs text-muted">{meter.description} Répondez pour chaque personne dans le panneau des humeurs.</p>
        <p className="mt-1 text-[10px] text-muted">Réponses enregistrées uniquement dans ce navigateur.</p>
        {unavailable && <p role="alert" className="mt-1 text-xs text-danger">Stockage indisponible : les réponses restent en mémoire seulement et seront perdues à la fermeture.</p>}
      </div>
      <ul className={`grid min-h-0 flex-1 list-none gap-2 overflow-y-auto p-0 ${meter.id === 'thermometer' ? 'grid-cols-1 sm:grid-cols-5' : meter.id === 'volume' || meter.id === 'battery' ? 'grid-cols-2 sm:grid-cols-4' : 'grid-cols-2 sm:grid-cols-3'}`} aria-label={`Choix : ${meter.title}`}>
        {meter.choices.map((choice, index) => {
          const count = present.filter(person => {
            const response = data.answers[person.id];
            return response && (response.choice === index || Boolean(response.notes?.[index]?.trim()));
          }).length;
          const separator = choice.indexOf(' ');
          return <li key={choice} className={`flex min-h-28 min-w-0 flex-col items-center justify-center gap-1 rounded-lg px-2 py-3 text-center text-ink ${localMeterTone(meter.id, index)}`}>
            <span aria-hidden="true" className="text-4xl leading-none sm:text-5xl">{choice.slice(0, separator)}</span>
            <span className="break-words text-sm font-bold">{choice.slice(separator + 1)}</span>
            <span className="text-xs text-muted">{count} réponse{count === 1 ? '' : 's'}</span>
            {meter.id === 'thermometer' && count > 0 && <span aria-hidden="true" data-temperature-markers className="flex flex-wrap justify-center gap-1">{Array.from({ length: Math.min(count, 6) }, (_, marker) => <span key={marker} className="size-2 rounded-full bg-brand" />)}</span>}
          </li>;
        })}
      </ul>
      <div className="flex shrink-0 flex-wrap gap-2">
        <Button type="button" variant="ghost" className={secondaryButton} disabled={!Object.keys(data.answers).length} onClick={() => setClearing(true)}>Effacer les réponses du jour</Button>
        <Button type="button" onClick={onShowPeople} className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-brand px-3 text-xs font-semibold text-white hover:bg-brand-dark min-[800px]:hidden" variant="ghost">Renseigner les réponses <MoodIcon name="arrow" className="size-4" /></Button>
      </div>
    </section>
    <ConfirmDialog open={clearing} title="Effacer les réponses ?" description="Les réponses de cette activité seront effacées sur ce navigateur." confirmLabel="Effacer" danger onClose={() => setClearing(false)} onConfirm={() => update(current => {
      if (current.meter !== meter.id) { notify('L’activité a changé. Réessayez.', 'warning'); return current; }
      return { ...current, answers: {} };
    })} />
  </>;
}
