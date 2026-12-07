'use client';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';


import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { useTeam } from '@/providers/team-provider';
import { AttendanceList } from './attendance-list';
import { ParticipantsActions, ParticipantsHeading } from './participants-controls';
import { ParticipantIcon } from './participant-icon';
import { LineupRevealDialog, type RevealPerson } from '@/components/ui/lineup-reveal-dialog';
import { shuffle } from '@/lib/team/shuffle';
import { useViewMotion } from '@/hooks/motion/use-view-motion';
import { toggleAttendance as toggleTeamAttendance } from '@/lib/team/attendance';
import { useRemotePage } from '@/providers/remote-host-provider';
import { prepareRandomActivity, readLocalMeter } from '@/hooks/meeting/use-local-meter';
import { localMeters } from '@/lib/mood/local-meters';
import { useNotify } from '@/providers/notification-provider';

export function ParticipantsPage() {
  const { state, activeTeamId, todayRound, updateTeam, participantOrder, setParticipantOrder } = useTeam();
  const router = useRouter();
  const notify = useNotify();
  const [reveal, setReveal] = useState<{ teamId: string; people: RevealPerson[]; order: string[]; snapshot: string; activity?: { people: RevealPerson[]; order: string[] } } | null>(null);
  const [attendanceView, setAttendanceView] = useState(true);
  const panels = useViewMotion(attendanceView);
  const [query, setQuery] = useState('');
  const present = state.roster.filter(person => person.present);
  const absent = state.roster.filter(person => !person.present);
  const remotePeople = [...present, ...absent];
  const [remoteId, setRemoteId] = useState<string | null>(null);
  useEffect(() => {
    if (!state.roster.some(person => person.id === remoteId)) {
      setRemoteId(state.roster.find(person => person.present)?.id ?? state.roster.find(person => !person.present)?.id ?? null);
    }
  }, [state.roster, remoteId]);
  const remoteIndex = remotePeople.findIndex(person => person.id === remoteId);
  const remotePerson = remoteIndex >= 0 ? remotePeople[remoteIndex] : null;
  const searchable = (value: string) => value.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase('fr-FR');
  const matches = (name: string) => searchable(name).includes(searchable(query.trim()));
  function toggleAttendance(id: string) {
    const person = state.roster.find(person => person.id === id);
    if (!person) return;
    updateTeam(current => toggleTeamAttendance(current, id));
  }
  function continueToMood() {
    if (reveal || !present.length || !activeTeamId) return;
    const current = readLocalMeter(activeTeamId).data;
    const preserve = Boolean(state.session.length || (!current.meter && state.roster.some(person => person.mood !== null)));
    const activity = prepareRandomActivity(activeTeamId, preserve);
    if (activity.unavailable) notify('Activité enregistrée en mémoire seulement : le stockage de ce navigateur est indisponible.', 'warning');
    const ids = present.map(person => person.id);
    const previous = participantOrder.length === ids.length && ids.every(id => participantOrder.includes(id)) ? participantOrder : ids;
    setReveal({ teamId: activeTeamId, people: previous.map(id => ({ id, name: present.find(person => person.id === id)!.name, postponed: false })), order: shuffle(previous, true), snapshot: JSON.stringify(activity.data) });
  }
  useRemotePage({
    page: 'participants', speaker: remotePerson?.name ?? '', nextSpeaker: remotePeople[remoteIndex + 1]?.name ?? '',
    teamName: '', activeId: remotePerson?.id ?? null, participants: remotePeople.map((person, index) => ({
      name: person.name, present: person.present, mood: person.mood, done: false, postponed: false, active: index === remoteIndex,
    })), participantPresent: remotePerson?.present ?? false,
    participantMood: remotePerson?.mood ?? null, participantIndex: Math.max(0, remoteIndex), participantCount: remotePeople.length,
    canVote: false, canPostpone: false, canContinue: present.length > 0 && !todayRound && !reveal,
    running: false, remaining: 0, deadline: 0, completed: 0, total: remotePeople.length,
    blocked: Boolean(todayRound) || Boolean(reveal),
  }, (action, targetIndex) => {
    if (action === 'participant-previous' && remotePeople.length > 1) setRemoteId(remotePeople[(remoteIndex - 1 + remotePeople.length) % remotePeople.length].id);
    else if (action === 'participant-next' && remotePeople.length > 1) setRemoteId(remotePeople[(remoteIndex + 1) % remotePeople.length].id);
    else if (action === 'attendance-toggle' && targetIndex !== undefined && remotePeople[targetIndex]) {
      const person = remotePeople[targetIndex];
      setRemoteId(person.id);
      toggleAttendance(person.id);
    }
    else if (action === 'participant-continue') continueToMood();
  }, remotePeople.map(person => person.id));
  return <div id="participants-page" className={`mx-auto flex min-h-0 w-full flex-1 flex-col gap-4 max-[650px]:gap-2 [@media(max-height:650px)]:gap-2 [@media(max-height:450px)]:overflow-y-auto [@media(max-height:450px)]:[&>.participants-panel]:min-h-80 [@media(max-height:450px)]:[&>.participants-panel]:shrink-0 ${todayRound ? 'overflow-y-auto [&>.participants-panel]:min-h-96 [&>.participants-panel]:shrink-0' : ''}`}>
    <ParticipantsHeading total={state.roster.length} present={present.length} />
    {todayRound && <div className="flex shrink-0 flex-wrap items-center justify-between gap-x-3 rounded-xl border border-green-200 bg-success-soft px-3 text-xs text-success"><p>Point quotidien déjà terminé aujourd’hui.</p><Link href={`/timer?team=${activeTeamId}`} className="inline-flex min-h-11 items-center rounded-lg font-semibold hover:underline">Voir le bilan ou réinitialiser</Link></div>}
    <section className="participants-panel flex min-h-0 w-full flex-1 flex-col overflow-hidden rounded-lg border border-line bg-white" aria-label="Les participants">
      <div className="flex shrink-0 items-center justify-between gap-3 border-b border-line px-4 py-2 max-[650px]:px-3">
        <div className="min-w-0"><h2 className="text-sm font-bold text-ink">Présences du jour</h2><p className="mt-1 text-xs text-muted max-[650px]:hidden [@media(max-height:650px)]:hidden">Une absence aujourd’hui ne retire personne de l’équipe.</p></div>
        <p className="text-right text-xs text-muted">Activité tirée au hasard</p>
      </div>
      {state.roster.length > 0 && <div className="flex shrink-0 items-center gap-2 border-b border-line px-4 py-1 max-[650px]:px-3">
        <ParticipantIcon name="people" className="size-4 shrink-0 text-muted" />
        <label htmlFor="attendance-search" className="sr-only">Rechercher un participant</label>
        <Input id="attendance-search" type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Rechercher une personne…" className="min-h-11 min-w-0 flex-1 rounded-lg bg-transparent px-2 text-sm text-ink placeholder:text-muted focus:bg-slate-50" />
        <span role="status" aria-live="polite" className="sr-only">{state.roster.filter(person => matches(person.name)).length} résultat(s).</span>
      </div>}
      <div className="mx-3 mt-2 hidden shrink-0 gap-1 rounded-xl bg-slate-100 p-1 max-[650px]:flex" role="group" aria-label="Afficher les présences">{[true, false].map(attendance => <Button key={String(attendance)} type="button" aria-pressed={attendanceView === attendance} aria-controls={attendance ? 'attendance-present' : 'attendance-absent'} onClick={() => setAttendanceView(attendance)} className={`flex min-h-11 min-w-0 flex-1 items-center justify-center gap-2 rounded-lg text-xs font-semibold ${attendanceView === attendance ? `bg-white shadow-sm ${attendance ? 'text-success' : 'text-ink'}` : 'text-muted hover:bg-white/60'}`} variant="ghost"><span aria-hidden="true" className={`size-1.5 rounded-full ${attendance ? 'bg-success' : 'bg-slate-400'}`} />{attendance ? 'Présents' : 'Absents'}<span className="rounded-md bg-slate-100 px-1.5 py-0.5 tabular-nums">{attendance ? present.length : absent.length}</span></Button>)}</div>
      {state.roster.length ? <div ref={panels} className="attendance-columns grid min-h-0 flex-1 grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] gap-5 px-4 py-2 max-[650px]:grid-cols-1 max-[650px]:px-3 min-[651px]:[&>section+section]:border-l min-[651px]:[&>section+section]:border-line min-[651px]:[&>section+section]:pl-5">{[true, false].map(attendance => <AttendanceList key={`${attendance}-${query}`} people={(attendance ? present : absent).filter(person => matches(person.name))} total={(attendance ? present : absent).length} searching={!!query.trim()} present={attendance} mobileVisible={attendanceView === attendance} onToggle={toggleAttendance} />)}</div> : <div className="flex min-h-0 flex-1 flex-col items-center justify-center gap-2 px-4 py-3 text-center">
        <span aria-hidden="true" className="grid size-10 place-items-center rounded-2xl bg-blue-50 text-brand [@media(max-height:650px)]:hidden"><ParticipantIcon name="people" /></span><p className="text-sm font-semibold text-ink">Votre équipe vous attend.</p><p className="max-w-72 text-xs leading-relaxed text-muted">Ajoutez vos membres dans Gérer l’équipe, puis retrouvez-les ici pour les présences.</p>
      </div>}
      <ParticipantsActions present={present.length} onContinue={continueToMood} />
    </section>
    {reveal && <LineupRevealDialog key={reveal.activity ? 'activity' : 'people'} activity={Boolean(reveal.activity)} people={reveal.activity?.people ?? reveal.people} order={reveal.activity?.order ?? reveal.order} onCancel={() => setReveal(null)} onComplete={skipped => {
      const ids = state.roster.filter(person => person.present).map(person => person.id);
      if (activeTeamId !== reveal.teamId || ids.length !== reveal.order.length || ids.some(id => !reveal.order.includes(id))) {
        setReveal(null);
        notify('L’équipe ou les présences ont changé. Recommencez la préparation.', 'warning');
        return;
      }
      if (reveal.snapshot !== JSON.stringify(readLocalMeter(reveal.teamId).data)) {
        setReveal(null);
        notify('L’activité ou ses réponses ont changé. Recommencez la préparation.', 'warning');
        return;
      }
      if (!reveal.activity && !skipped) {
        const data = readLocalMeter(reveal.teamId).data;
        const selected = data.meter ?? (data.preference === 'original' ? 'barometer-original' : 'barometer-day');
        const people: RevealPerson[] = [
          ...(selected === 'barometer-day' ? [{ id: 'barometer-day', name: 'Baromètre du jour', symbol: '🎯', postponed: false }] : []),
          { id: 'barometer-original', name: 'Baromètre original demandé', symbol: '🎯', postponed: false },
          ...localMeters.map(meter => ({ id: meter.id, name: meter.title, symbol: meter.choices[0].split(' ')[0], postponed: false })),
        ];
        setReveal({ ...reveal, activity: { people, order: [selected, ...shuffle(people.map(person => person.id).filter(id => id !== selected), true)] } });
        return;
      }
      setReveal(null);
      setParticipantOrder(reveal.order);
      router.push(`/mood?team=${reveal.teamId}`);
    }} />}
  </div>;
}