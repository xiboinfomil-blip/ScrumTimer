'use client';
import { Button } from '@/components/ui/button';


import { useRouter, useSearchParams } from 'next/navigation';
import { useId, useRef, useState } from 'react';
import { PaginatedList } from '@/components/ui/paginated-list';
import { useTeam } from '@/providers/team-provider';
import type { Mood } from '@/types/team';
import { MoodIcon } from './mood-icon';
import { useRemotePage } from '@/providers/remote-host-provider';
import { useLocalMeter } from '@/hooks/meeting/use-local-meter';
import { localMeters } from '@/lib/mood/local-meters';
import { field, localMeterTone } from '@/components/ui/styles';
import { useNotify } from '@/providers/notification-provider';
import { canStartSession } from '@/lib/team/team-storage';
import { toggleAttendance } from '@/lib/team/attendance';

const moodChoices: { value: Mood; description: string; tone: string }[] = [
  { value: 1, description: 'Mauvaise humeur, énergie élevée. Cliquer de nouveau annule le choix.', tone: 'border-red-600 bg-white text-red-900 hover:bg-red-50 aria-pressed:border-red-800 aria-pressed:bg-red-700 aria-pressed:text-white' },
  { value: 2, description: 'Mauvaise humeur, énergie basse. Cliquer de nouveau annule le choix.', tone: 'border-blue-700 bg-white text-blue-900 hover:bg-blue-50 aria-pressed:border-blue-800 aria-pressed:bg-blue-700 aria-pressed:text-white' },
  { value: 3, description: 'Bonne humeur, énergie basse. Cliquer de nouveau annule le choix.', tone: 'border-green-700 bg-white text-green-900 hover:bg-green-50 aria-pressed:border-green-800 aria-pressed:bg-green-700 aria-pressed:text-white' },
  { value: 4, description: 'Bonne humeur, énergie élevée. Cliquer de nouveau annule le choix.', tone: 'border-yellow-600 bg-white text-yellow-950 hover:bg-yellow-50 aria-pressed:border-yellow-700 aria-pressed:bg-yellow-400 aria-pressed:text-yellow-950' },
];

export function MoodCheckin({ className = '' }: { className?: string }) {
  const { state, updateTeam, dailyReady, participantOrder, getTimerCheckpoint, rejoinLateParticipant, activeTeamId, legacySession } = useTeam();
  const activity = useLocalMeter(activeTeamId);
  const notify = useNotify();
  const params = useSearchParams();
  const checkpoint = params.get('resume') === 'timer' ? getTimerCheckpoint() : null;
  const resuming = Boolean(checkpoint);
  const meter = resuming && legacySession ? undefined : localMeters.find(item => item.id === activity.data?.meter);
  const ready = Boolean(activity.data && (meter || dailyReady));
  const router = useRouter();
  const heading = useRef<HTMLHeadingElement>(null);
  const descriptionId = useId();
  const present = state.roster.filter(person => person.present).sort((a, b) => {
    const rank = (id: string) => participantOrder.includes(id) ? participantOrder.indexOf(id) : participantOrder.length;
    return rank(a.id) - rank(b.id);
  });
  const displayed = resuming ? present.filter(person => checkpoint!.timer.people.some(candidate => candidate.id === person.id && !candidate.done && candidate.postponed)) : present;
  const [remoteId, setRemoteId] = useState<string | null>(null);
  const remoteIndex = Math.max(0, displayed.findIndex(person => person.id === remoteId));
  const remotePerson = displayed[remoteIndex] ?? null;
  const answered = (id: string, mood: Mood | null) => meter ? Boolean(activity.data?.answers[id]) : mood !== null;
  const checked = present.filter(person => answered(person.id, person.mood)).length;
  const canStart = Boolean(activity.data && canStartSession(state, activity.data));
  function start() {
    if (resuming) { router.push(`/timer?team=${activeTeamId}`); return; }
    if (state.session.length) { router.push(`/timer?team=${activeTeamId}`); return; }
    if (!ready || !canStart) return;
    if (updateTeam(current => ({ ...current, session: present.map(person => person.id) }))) router.push('/timer');
  }
  function postpone(personId: string) {
    if (resuming || state.session.length || !displayed.some(person => person.id === personId)) return;
    updateTeam(current => ({ ...current, session: [], postponed: current.postponed?.includes(personId)
      ? current.postponed.filter(id => id !== personId) : [...(current.postponed ?? []), personId] }));
  }
  function chooseMood(personId: string, value: Mood) {
    const person = displayed.find(candidate => candidate.id === personId);
    if (!person || !ready || meter) return;
    if (resuming) { rejoinLateParticipant(person.id, value); return; }
    const removing = person.mood === value;
    const timestamp = new Date().toISOString();
    updateTeam(current => ({ ...current, session: [], usedMoodMeters: removing ? current.usedMoodMeters ?? [] : [...new Set([...(current.usedMoodMeters ?? []), ...(current.currentMoodSlide?.meterId ? [current.currentMoodSlide.meterId] : [])])], roster: current.roster.map(p => p.id === person.id ? { ...p, mood: removing ? null : value, moodUpdatedAt: removing ? null : timestamp, moodSlide: removing ? null : current.currentMoodSlide ?? null } : p) }));
  }
  function chooseActivity(personId: string, index: number) {
    if (!meter || !displayed.some(person => person.id === personId) || !Number.isInteger(index) || index < 0 || index >= meter.choices.length) return;
    activity.update(current => {
      if (current.meter !== meter.id) { notify('L’activité a changé. Réessayez votre réponse.', 'warning'); return current; }
      const previous = current.answers[personId];
      const notes = meter.id === 'rose' ? previous?.notes ?? ['', '', ''] : undefined;
      return { ...current, answers: { ...current.answers, [personId]: { choice: index, text: notes?.[index] ?? '', ...(notes ? { notes } : {}) } } };
    });
  }
  function updateActivityText(personId: string, text: string, expectedChoice?: number) {
    if (meter?.id !== 'rose' || !displayed.some(person => person.id === personId) || text.length > 160) return;
    activity.update(current => {
      if (current.meter !== meter.id || !current.answers[personId] || (expectedChoice !== undefined && current.answers[personId].choice !== expectedChoice)) { notify('L’activité ou la réponse a changé. Réessayez.', 'warning'); return current; }
      const answer = current.answers[personId];
      const notes = [...(answer.notes ?? ['', '', ''])];
      notes[answer.choice] = text;
      return { ...current, answers: { ...current.answers, [personId]: { ...answer, text, notes } } };
    });
  }
  useRemotePage({
    page: 'mood', speaker: remotePerson?.name ?? '', nextSpeaker: displayed[remoteIndex + 1]?.name ?? '', teamName: '',
    activeId: remotePerson?.id ?? null, participants: displayed.map((person, index) => ({
      name: person.name, present: person.present, mood: meter ? null : person.mood, done: false,
      postponed: Boolean(state.postponed?.includes(person.id)), active: index === remoteIndex,
    })), participantPresent: remotePerson?.present ?? false, participantMood: meter ? null : remotePerson?.mood ?? null,
    participantIndex: remotePerson ? remoteIndex : 0, participantCount: displayed.length,
    canVote: ready && !meter, canPostpone: ready && !resuming && !state.session.length, canContinue: ready && (resuming || Boolean(state.session.length) || canStart), activityLocal: Boolean(meter),
    ...(meter ? { activity: { title: meter.title, choices: [...meter.choices], selected: displayed.map(person => activity.data?.answers[person.id]?.choice ?? null), textEnabled: meter.id === 'rose', text: remotePerson ? activity.data?.answers[remotePerson.id]?.text ?? '' : '' } } : {}),
    running: false, remaining: 0, deadline: 0, completed: 0, total: displayed.length,
    blocked: false,
  }, (action, targetIndex, choiceIndex, text) => {
    if (action === 'participant-previous' && displayed.length > 1) setRemoteId(displayed[(remoteIndex - 1 + displayed.length) % displayed.length].id);
    else if (action === 'participant-next' && displayed.length > 1) setRemoteId(displayed[(remoteIndex + 1) % displayed.length].id);
    else if (action.startsWith('mood-') && action !== 'mood-continue' && targetIndex !== undefined && displayed[targetIndex]) {
      const person = displayed[targetIndex];
      setRemoteId(person.id);
      if (action === 'mood-postpone') postpone(person.id);
      else chooseMood(person.id, Number(action.slice(5)) as Mood);
    }
    else if (action.startsWith('activity-') && targetIndex !== undefined && displayed[targetIndex]) {
      const person = displayed[targetIndex];
      setRemoteId(person.id);
      if (action === 'activity-choice' && choiceIndex !== undefined) chooseActivity(person.id, choiceIndex);
      else if (action === 'activity-text' && text !== undefined && choiceIndex !== undefined) updateActivityText(person.id, text, choiceIndex);
    }
    else if (action === 'mood-continue') start();
  }, displayed.map(person => person.id));
  return (
    <section className={`flex min-w-0 flex-1 flex-col overflow-hidden rounded-lg border border-line bg-white ${meter && (activity.unavailable || !dailyReady) ? 'min-h-[608px]' : 'min-h-0'} ${className}`} aria-labelledby="mood-team-title">
      <div className="sr-only">
        {meter ? meter.choiceDescriptions.map((description, index) => <span key={index} id={`${descriptionId}-activity-${index}`}>{description}</span>)
          : moodChoices.map(choice => <span key={choice.value} id={`${descriptionId}-mood-${choice.value}`}>{choice.description}</span>)}
      </div>
      <div className="shrink-0 border-b border-line px-4 py-3 max-[650px]:px-3">
        <div className="flex min-h-8 items-center justify-between gap-2">
          <h2 ref={heading} tabIndex={-1} id="mood-team-title" className="min-w-0 rounded text-lg font-bold tracking-tight max-[650px]:text-base">Réponses de l’équipe</h2>
          <span className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-semibold tabular-nums ${checked === present.length ? 'bg-success-soft text-success' : 'bg-blue-50 text-brand'}`} aria-live="polite" aria-label={`${checked} réponses sur ${present.length} personnes présentes`}><MoodIcon name={checked === present.length ? 'check' : 'clock'} className="size-3.5" />{checked} / {present.length}</span>
        </div>
        {resuming && <p className="mt-1 text-xs leading-relaxed text-muted">Tour conservé · Personnes reportées uniquement.</p>}
        {!resuming && state.session.length > 0 && <p className="mt-1 text-xs leading-relaxed text-muted">Tour en cours : gérez les reports sur le minuteur pour conserver la progression.</p>}
        {meter && <p className="mt-1 text-xs text-muted">{meter.title} · chaque personne présente choisit une réponse.</p>}
        {meter && activity.unavailable && <p role="alert" className="mt-1 text-xs text-danger">Stockage indisponible : réponses en mémoire seulement.</p>}
        <div className="mt-2 grid h-1 grid-flow-col gap-1 overflow-hidden rounded-full" aria-hidden="true">{present.map(person => <span key={person.id} className={`rounded-full ${answered(person.id, person.mood) ? 'bg-success' : 'bg-slate-100'}`} />)}</div>
      </div>
      <div className="flex min-h-0 flex-1 flex-col px-3 pb-2 [&_.checkin-list]:gap-2 [&_.checkin-list]:py-0 [&_.paginated-list]:@container max-[650px]:px-2">
      <PaginatedList syncKey="mood" activeId={remotePerson?.id} className="checkin-list" items={displayed} renderItem={person => (
        <li key={person.id} className={`checkin-person flex shrink-0 flex-wrap content-center items-center gap-x-1 gap-y-1 rounded-md border-b px-2 motion-safe:animate-enter ${meter ? meter.id === 'rose' ? 'h-80 @min-[400px]:h-72' : 'h-80 @min-[400px]:h-64' : 'h-36'} ${answered(person.id, person.mood) ? 'border-success/20 bg-success-soft/30' : 'border-line bg-white hover:bg-slate-50'}`}>
          <strong className="flex min-w-0 basis-full items-center gap-2 text-sm font-semibold" title={person.name}><span aria-hidden="true" className={`grid size-6 shrink-0 place-items-center rounded-lg text-[10px] font-bold ${answered(person.id, person.mood) ? 'bg-success-soft text-success' : 'bg-blue-50 text-brand'}`}>{answered(person.id, person.mood) ? <MoodIcon name="check" className="size-3.5" /> : Array.from(person.name)[0]?.toLocaleUpperCase('fr-FR')}</span><span className="min-w-0 flex-1 truncate">{person.name}</span>
            <span className="shrink-0 text-[10px] font-medium text-muted">{answered(person.id, person.mood) ? meter ? 'Réponse enregistrée' : `Humeur ${person.mood}` : 'À vous'}</span></strong>
          {!meter && <div className="flex shrink-0 items-center gap-1" role="group" aria-label={`Humeur de ${person.name} : choisissez de 1 à 4`}>
            {moodChoices.map(choice => (
              <Button key={choice.value} type="button" className={`relative grid size-11 shrink-0 place-items-center rounded-md border-2 text-sm font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink aria-pressed:ring-2 aria-pressed:ring-brand/15 aria-pressed:ring-offset-1 motion-reduce:transition-none disabled:cursor-not-allowed disabled:opacity-45 ${choice.tone}`}
                disabled={!dailyReady} aria-label={`Humeur ${choice.value} pour ${person.name}`} aria-describedby={`${descriptionId}-mood-${choice.value}`} aria-pressed={person.mood === choice.value}
                onClick={() => chooseMood(person.id, choice.value)} variant="ghost">
                {choice.value}
              </Button>
            ))}
          </div>}
          {meter && <div role="group" aria-label={`${meter.title} de ${person.name}`} data-activity-choices={meter.id} className="grid min-w-0 basis-full grid-cols-2 gap-1 @min-[400px]:grid-cols-3">
            {meter.choices.map((choice, index) => <Button key={choice} type="button" variant="ghost" title={meter.choiceDescriptions[index]} aria-label={`${choice} pour ${person.name}`} aria-describedby={`${descriptionId}-activity-${index}`} aria-pressed={activity.data?.answers[person.id]?.choice === index} onClick={() => chooseActivity(person.id, index)} className={`flex min-h-11 min-w-0 items-center justify-center whitespace-normal rounded-lg border-2 border-transparent px-1 py-1 text-center text-xs leading-tight text-ink hover:border-brand/40 aria-pressed:border-brand aria-pressed:ring-2 aria-pressed:ring-brand/20 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand motion-safe:aria-pressed:animate-activity-pop ${localMeterTone(meter.id, index)}`}>{choice}</Button>)}
          </div>}
          {meter && activity.data?.answers[person.id] && <p className="basis-full px-1 text-xs leading-snug text-muted">{meter.choiceDescriptions[activity.data.answers[person.id].choice]}</p>}
          {meter?.id === 'rose' && <input className={`${field} w-full text-xs`} aria-label={`Précision pour ${person.name}`} placeholder="Précision facultative" maxLength={160} disabled={!activity.data?.answers[person.id]} value={activity.data?.answers[person.id]?.text ?? ''} onChange={event => {
            updateActivityText(person.id, event.target.value);
          }} />}
          {!resuming && <div className="flex min-w-0 basis-full flex-wrap gap-1">
            <Button type="button" variant="ghost" disabled={Boolean(state.session.length)} aria-pressed={Boolean(state.postponed?.includes(person.id))} aria-label={`${state.postponed?.includes(person.id) ? 'Annuler le report du passage de' : 'Reporter le passage de'} ${person.name}`} onClick={() => postpone(person.id)} className="min-h-11 rounded-lg px-2 text-xs font-semibold text-brand hover:bg-blue-50 disabled:opacity-50">{state.postponed?.includes(person.id) ? 'Annuler le report' : 'Reporter le passage'}</Button>
            <Button type="button" variant="ghost" aria-label={`Marquer ${person.name} absent`} onClick={() => updateTeam(current => toggleAttendance(current, person.id))} className="min-h-11 rounded-lg px-2 text-xs font-semibold text-muted hover:bg-slate-100">Absent</Button>
          </div>}
        </li>
      )} />
      </div>
      <div className="shrink-0 border-t border-line bg-slate-50/50 p-3">
        <p className={`mb-2 text-xs leading-snug ${canStart && ready ? 'text-success' : 'text-muted'}`} role="status">{!ready ? 'Le baromètre du jour doit être disponible avant de continuer.' : canStart ? <><MoodIcon name="check" className="inline-block size-3.5" /> Le tour peut commencer.</> : checked < present.length ? 'Chaque personne présente doit répondre ou être reportée. Si une personne est absente, marquez-la absente.' : 'Au moins une personne doit avoir un passage non reporté.'}</p>
        <Button type="button" className="group inline-flex min-h-11 w-full items-center justify-between gap-2 rounded-xl bg-brand px-3 text-sm font-semibold text-white hover:bg-brand-dark disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-muted" disabled={!ready || !(resuming || state.session.length || canStart)} onClick={start} variant="ghost">{resuming || state.session.length ? 'Reprendre le tour en cours' : 'Continuer vers le minuteur'} <MoodIcon name="arrow" className="size-4 shrink-0 motion-safe:transition-transform motion-safe:group-hover:translate-x-1" /></Button>
      </div>
    </section>
  );
}