'use client';


import { Dialog, DialogContent, DialogTitle, DialogFooter, DialogDescription } from '@/components/ui/dialog';
import { cn } from 'cn';



import { Button } from '@/components/ui/button';
import { MoodMeter } from '@/app/mood/_components/mood-meter';
import { PaginatedList } from '@/components/ui/paginated-list';
import { useTeam } from '@/providers/team-provider';
import type { Mood } from '@/types/team';
import type { StandupTimer } from './timer-page';
import { useLocalMeter } from '@/hooks/meeting/use-local-meter';
import { localMeters } from '@/lib/mood/local-meters';
import { useState } from 'react';

export function LateCheckinDialog({ timer, autoOpen = false }: { timer: StandupTimer; autoOpen?: boolean }) {
  const { dailyReady, cloudStatus, activeTeamId, legacySession, state } = useTeam();
  const { data: activity, unavailable, update: updateActivity } = useLocalMeter(activeTeamId);
  const activityOnly = Boolean(activity?.meter && !legacySession);
  const meter = activityOnly ? localMeters.find(item => item.id === activity?.meter) : undefined;
  const absent = state.roster.filter(person => !person.present && !timer.people.some(candidate => candidate.id === person.id));
  const [selectedId, setSelectedId] = useState('');
  const selected = absent.find(person => person.id === selectedId);
  const people = timer.people.filter(person => person.postponed && !person.done);
  const open = timer.lateChecking || autoOpen;
  function rejoinWithChoice(id: string, choice: number) {
    if (!meter || cloudStatus !== 'saved') return;
    updateActivity(current => current.meter === meter.id
      ? { ...current, answers: { ...current.answers, [id]: { choice, text: '' } } } : current);
    timer.rejoin(id);
  }
  return <Dialog open={open} onOpenChange={next => { if (!next) (autoOpen ? undefined : timer.closeLateCheckin)?.(); }}><DialogContent showCloseButton={false} className="min-h-0 w-[calc(100%_-_16px)] max-w-[1200px] h-[min(820px,_calc(100dvh_-_16px))] border-[1px_solid_#dce3e9] rounded-[14px]" aria-labelledby="late-checkin-title" aria-describedby="late-checkin-description">
    <DialogTitle id="late-checkin-title" className={cn("shrink-0 px-5 pt-5 pb-2", "border-t-2 border-t-accent pb-2! text-lg! font-bold!")}>Un instant pour votre humeur</DialogTitle>
    <DialogDescription id="late-checkin-description" className="shrink-0 px-6 pb-3 text-xs text-muted [@media(max-height:650px)]:sr-only">Le même baromètre, le même tour. Le minuteur est en pause et tous les passages sont conservés.</DialogDescription>
    <div className={cn("min-h-0 overflow-y-auto px-5 py-3", "flex min-h-0 flex-1 flex-col px-3! py-0! sm:px-5!")}>
      {open && <div className="grid min-h-0 flex-1 grid-cols-[minmax(0,1.5fr)_minmax(280px,.8fr)] gap-3 max-[800px]:grid-cols-1 max-[800px]:grid-rows-[minmax(0,1fr)_minmax(0,1fr)]">
        {activityOnly ? <div className="p-3 text-sm"><p>Activité du jour : {meter?.title}. Les personnes arrivées en retard choisissent leur réponse ci-dessous.</p>{unavailable && <p role="status" className="mt-2 text-warning">Réponse en mémoire seulement : le stockage du navigateur est indisponible.</p>}</div> : <MoodMeter locked className="[&_[id=meter-slide-stack]]:auto-rows-[minmax(44px,1fr)]" />}
        <div className="flex min-h-0 flex-col gap-3 overflow-y-auto" tabIndex={0} role="region" aria-label="Personnes à faire rejoindre">
        <section className={`flex shrink-0 flex-col overflow-hidden rounded-lg border border-line bg-white p-3 ${meter ? 'h-80' : people.length > 1 ? 'h-48' : 'h-40'} [@media(max-height:650px)]:p-2 [&_.list-pagination.invisible]:hidden [&_.late-checkin-list]:mt-1 [&_.late-checkin-list]:p-0`} aria-label="Humeurs des personnes reportées">
          <h2 className="shrink-0 text-sm font-bold">Rejoindre le tour · {people.length}</h2>
          {people.length ? <PaginatedList className="late-checkin-list" items={people} renderItem={person => <li key={person.id} className={`flex ${meter ? 'h-auto min-h-24 py-2' : 'h-24'} shrink-0 flex-col justify-center gap-2 rounded-xl border border-line bg-white px-3`}>
            <strong className="truncate text-sm" title={person.name}>{person.name}</strong>
            {person.mood || (activityOnly && activity?.answers[person.id]) ? <Button onClick={() => timer.rejoin(person.id)} disabled={(!activityOnly && !dailyReady) || cloudStatus !== 'saved'} aria-label={`Faire rejoindre ${person.name}`} variant="ghost" className="min-h-[44px] justify-start normal-case">Rejoindre le tour{person.mood ? ` · Humeur ${person.mood}` : ''}</Button> : meter ? <div className="flex flex-wrap gap-1" role="group" aria-label={`${meter.title} de ${person.name}`}>
              {meter.choices.map((choice, index) => <Button key={choice} type="button" variant="outline" disabled={cloudStatus !== 'saved'} aria-label={`${choice} pour ${person.name}`} title={meter.choiceDescriptions[index]} onClick={() => rejoinWithChoice(person.id, index)} className="min-h-11 whitespace-normal text-left text-xs">{choice}<span className="sr-only"> : {meter.choiceDescriptions[index]}</span></Button>)}
            </div> : <div className="flex gap-2" role="group" aria-label={`Humeur de ${person.name} : choisissez de 1 à 4`}>
              {([1, 2, 3, 4] as Mood[]).map(mood => <Button key={mood} type="button" className="grid size-11 shrink-0 place-items-center rounded-xl border border-line bg-white text-sm font-bold text-brand hover:border-brand hover:bg-blue-50 disabled:opacity-40" disabled={!dailyReady || cloudStatus !== 'saved'} aria-label={`Humeur ${mood} pour ${person.name}`} onClick={() => timer.rejoin(person.id, mood)} variant="ghost">{mood}</Button>)}
            </div>}
          </li>} /> : <p role="status" className="my-auto py-3 text-sm text-success">Toutes les personnes ont rejoint le tour. Reprenez lorsque vous êtes prêt.</p>}
        </section>
            {absent.length > 0 && <section aria-labelledby="late-arrival-title" className="shrink-0 rounded-lg border border-line bg-white p-3">
              <h2 id="late-arrival-title" className="text-sm font-bold">Ajouter une personne absente</h2>
              <p className="mt-1 text-xs text-muted">Elle rejoindra la fin du tour sans modifier les passages précédents.</p>
              <label htmlFor="late-arrival-person" className="mt-2 block text-xs font-semibold">Personne arrivée</label>
              <select id="late-arrival-person" value={selected?.id ?? ''} onChange={event => setSelectedId(event.target.value)} className="mt-1 min-h-11 w-full rounded-lg border border-line bg-white px-3 text-sm">
                <option value="">Choisir une personne</option>
                {absent.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}
              </select>
              {selected && <div role="group" aria-label={`Réponse de ${selected.name}`} className="mt-2 flex flex-wrap gap-2">
                {meter ? meter.choices.map((choice, index) => <Button key={choice} type="button" variant="outline" disabled={cloudStatus !== 'saved'} aria-label={`${choice} pour ${selected.name}`} title={meter.choiceDescriptions[index]} onClick={() => timer.addLate(selected.id, { choice: index })} className="min-h-11 whitespace-normal text-left text-xs">{choice}<span className="sr-only"> : {meter.choiceDescriptions[index]}</span></Button>)
                  : ([1, 2, 3, 4] as Mood[]).map(mood => <Button key={mood} type="button" variant="outline" disabled={!dailyReady || cloudStatus !== 'saved'} aria-label={`Humeur ${mood} pour ${selected.name}`} onClick={() => timer.addLate(selected.id, { mood })} className="min-h-11 min-w-11">{mood}</Button>)}
              </div>}
            </section>}
        </div>
      </div>}
    </div>
    <DialogFooter>{autoOpen ? <Button onClick={timer.finishWithoutPostponed} disabled={!timer.people.some(person => person.done && !person.postponed)} variant="ghost" className="min-h-[44px]">Terminer sans les personnes en attente</Button> : <Button onClick={timer.closeLateCheckin} variant="ghost" className="min-h-[44px]">Revenir au tour</Button>}</DialogFooter>
  </DialogContent></Dialog>;
}