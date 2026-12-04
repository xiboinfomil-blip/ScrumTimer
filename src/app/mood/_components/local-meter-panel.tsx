'use client';

import { useState } from 'react';
import { Button } from '@/components/ui/button';
import { ConfirmDialog } from '@/components/ui/confirm-dialog';
import { localMeterMotion, localMeterTone, secondaryButton } from '@/components/ui/styles';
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
  const answered = present.filter(person => Boolean(data.answers[person.id])).length;
  const columns = meter.choices.length === 3 ? '@min-[420px]:grid-cols-3' : meter.choices.length === 4 ? '@min-[520px]:grid-cols-4' : '@min-[420px]:grid-cols-3 @min-[680px]:grid-cols-5';

  return <>
    <section aria-labelledby="local-meter-title" data-activity-meter={meter.id} className="@container flex min-h-0 min-w-0 flex-1 flex-col gap-3 overflow-hidden rounded-xl border border-line border-t-2 border-t-accent bg-white p-4 shadow-sm max-[650px]:p-3 [@media(max-height:650px)]:gap-2 [@media(max-height:650px)]:p-2.5">
      <div className="shrink-0 rounded-lg bg-gradient-to-r from-blue-50 via-white to-orange-50 px-3 py-2">
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          <p className="text-[10px] font-bold uppercase tracking-wider text-brand">Activité pour toute l’équipe</p>
          <span className="rounded-full bg-white px-2 py-1 text-[10px] font-semibold text-brand ring-1 ring-brand/10" aria-live="polite">{answered} / {present.length} réponses</span>
        </div>
        <h2 id="local-meter-title" className="mt-1 text-lg font-bold tracking-tight">{meter.title}</h2>
        <p className="text-xs leading-snug text-muted">{meter.description}</p>
        <p className="mt-1 text-[10px] text-muted">Réponses enregistrées uniquement dans ce navigateur.</p>
        {unavailable && <p role="alert" className="mt-1 text-xs text-danger">Stockage indisponible : les réponses restent en mémoire seulement et seront perdues à la fermeture.</p>}
      </div>
      <ul tabIndex={0} className={`grid min-h-0 flex-1 list-none grid-cols-2 gap-2 overflow-y-auto p-0 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-brand ${columns}`} aria-label={`Choix : ${meter.title}`}>
        {meter.choices.map((choice, index) => {
          const count = present.filter(person => {
            const response = data.answers[person.id];
            return response && (response.choice === index || Boolean(response.notes?.[index]?.trim()));
          }).length;
          const separator = choice.indexOf(' ');
          return <li key={choice} className={`relative flex min-h-44 min-w-0 flex-col items-center justify-center gap-2 overflow-hidden rounded-xl border border-white/70 px-2 py-3 text-center text-ink shadow-sm ${localMeterTone(meter.id, index)}`}>
            <span aria-hidden="true" className="pointer-events-none absolute -top-8 -right-7 size-20 rounded-full bg-white/25" />
            <span aria-hidden="true" data-activity-icon className={`relative grid size-15 shrink-0 place-items-center rounded-2xl bg-white/60 text-4xl leading-none shadow-sm ${localMeterMotion(meter.id)} ${index % 2 ? 'motion-safe:[animation-delay:-1s]' : ''}`}>{choice.slice(0, separator)}</span>
            <span className="relative break-words text-sm font-bold leading-tight">{choice.slice(separator + 1)}</span>
            <span data-activity-choice-description className="relative break-words text-xs leading-snug">{meter.choiceDescriptions[index]}</span>
            <span key={count} className="relative rounded-full bg-white/75 px-2 py-1 text-[11px] font-semibold text-ink motion-safe:animate-activity-pop">{count} réponse{count === 1 ? '' : 's'}</span>
            {meter.id === 'thermometer' && count > 0 && <span aria-hidden="true" data-temperature-markers className="flex flex-wrap justify-center gap-1">{Array.from({ length: Math.min(count, 6) }, (_, marker) => <span key={marker} className="size-2 rounded-full bg-brand" />)}</span>}
          </li>;
        })}
      </ul>
      <div className="flex shrink-0 flex-wrap gap-2">
        <Button type="button" variant="ghost" aria-label="Effacer les réponses du jour" className={secondaryButton} disabled={!Object.keys(data.answers).length} onClick={() => setClearing(true)}><span className="sm:hidden">Effacer</span><span className="max-sm:hidden">Effacer les réponses du jour</span></Button>
        <Button type="button" onClick={onShowPeople} className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-brand px-3 text-xs font-semibold text-white hover:bg-brand-dark min-[800px]:hidden" variant="ghost">Renseigner les réponses <MoodIcon name="arrow" className="size-4" /></Button>
      </div>
    </section>
    <ConfirmDialog open={clearing} title="Effacer les réponses ?" description="Les réponses de cette activité seront effacées sur ce navigateur." confirmLabel="Effacer" danger onClose={() => setClearing(false)} onConfirm={() => update(current => {
      if (current.meter !== meter.id) { notify('L’activité a changé. Réessayez.', 'warning'); return current; }
      return { ...current, answers: {} };
    })} />
  </>;
}
