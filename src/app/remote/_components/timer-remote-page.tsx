'use client';


import { Dialog, DialogContent, DialogTitle, DialogFooter } from '@/components/ui/dialog';


import { useEffect, useRef, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { Play as PlayArrowRounded } from 'lucide-react';
import { Pause as PauseRounded } from 'lucide-react';
import { SkipBack as SkipPreviousRounded } from 'lucide-react';
import { SkipForward as SkipNextRounded } from 'lucide-react';
import { Smartphone as SmartphoneRounded } from 'lucide-react';
import { Unlink as LinkOffRounded } from 'lucide-react';
import { Shield as ShieldOutlined } from 'lucide-react';
import { RotateCcw as RestartAltRounded } from 'lucide-react';
import { TriangleAlert as WarningAmberRounded } from 'lucide-react';
import { Monitor as DesktopWindowsRounded } from 'lucide-react';
import { ChevronUp as KeyboardArrowUpRounded } from 'lucide-react';
import { ChevronDown as KeyboardArrowDownRounded } from 'lucide-react';

import { Button } from '@/components/ui/button';
import { type RemoteCommand } from '@/lib/remote/timer-remote';
import { type RemoteSnapshot, type RemoteStatus, type RemoteTransport } from '@/lib/remote/timer-remote';
import { CompanionInstall } from '@/components/remote/companion-install';
import { COMPANION_PAIRING_KEY, COMPANION_PHONE_KEY, resolveCompanionPairing } from '@/lib/remote/companion-pairing';

interface Connection { snapshot: RemoteSnapshot | null; status: RemoteStatus; transport: RemoteTransport; serverNow: number; receivedMono: number; roundTripMs: number }
interface Credentials { id: string; token: string; phoneId: string }

const MotionButton = motion.create(Button);

function newPhoneId() {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function validPhoneId(value: string | null): value is string {
  return typeof value === 'string' && /^[A-Za-z0-9_-]{43}$/.test(value);
}

function ActivityText({ name, initial, disabled, save }: { name: string; initial: string; disabled: boolean; save: (text: string) => void }) {
  const [text, setText] = useState(initial);
  return <div className="mt-2 flex gap-2">
    <input aria-label={`Précision pour ${name}`} maxLength={160} value={text} onChange={event => setText(event.target.value)} disabled={disabled} className="min-h-11 min-w-0 flex-1 rounded-lg border border-slate-400 px-2 text-sm" placeholder="Précision facultative" />
    <Button type="button" disabled={disabled || text === initial} onClick={() => save(text)} className="min-h-11 rounded-lg bg-brand px-3 text-xs font-bold text-white disabled:bg-slate-100 disabled:text-slate-600">Enregistrer</Button>
  </div>;
}

export function TimerRemotePage() {
  const reducedMotion = useReducedMotion();
  const credentials = useRef<Credentials | null>(null);
  const [connection, setConnection] = useState<Connection | null>(null);
  const [message, setMessage] = useState('Connexion au minuteur…');
  const [invalid, setInvalid] = useState(false);
  const [storageNotice, setStorageNotice] = useState('');
  const [pending, setPending] = useState(false);
  const pendingRef = useRef(false);
  const awaitingVersion = useRef<string | null>(null);
  const [now, setNow] = useState(0);
  const [confirmNext, setConfirmNext] = useState<string | null>(null);
  const [confirmRestart, setConfirmRestart] = useState<string | null>(null);
  const [confirmPenalty, setConfirmPenalty] = useState<string | null>(null);
  const mounted = useRef(false);
  const refresh = useRef<() => Promise<void>>(async () => {});

  useEffect(() => {
    mounted.current = true;
    // Fragment capabilities are never included in HTTP URLs or referrers.
    let stored: string | null = null;
    try { stored = localStorage.getItem(COMPANION_PAIRING_KEY); } catch { /* Pairing still works for this visit. */ }
    const pairing = resolveCompanionPairing(location.hash, stored);
    if (!pairing) {
      setInvalid(true); setMessage('Ce lien est incomplet. Scannez le QR code affiché sur le minuteur.');
      return () => { mounted.current = false; };
    }
    const { id, token } = pairing;
    let phoneId: string | null = null;
    try { phoneId = localStorage.getItem(COMPANION_PHONE_KEY); } catch { /* Use an in-memory identity when storage is blocked. */ }
    if (!validPhoneId(phoneId)) {
      phoneId = newPhoneId();
      try { localStorage.setItem(COMPANION_PHONE_KEY, phoneId); } catch { /* The phone can still control this visit. */ }
    }
    try { localStorage.setItem(COMPANION_PAIRING_KEY, `${id}.${token}`); }
    catch { setStorageNotice('Association non mémorisée : le stockage du navigateur est bloqué. Conservez le lien ou scannez à nouveau le QR code à la prochaine ouverture.'); }
    credentials.current = { id, token, phoneId };
    let stopped = false;
    let busy = false;
    const controller = new AbortController();
    async function read() {
      if (busy || stopped || document.hidden) return;
      busy = true;
      try {
        const sentAt = performance.now();
        const response = await fetch(`/api/timer-remote?id=${encodeURIComponent(id)}`, { headers: { Authorization: `Bearer ${token}`, 'X-Remote-Phone-Id': phoneId! }, cache: 'no-store', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(4000)]) });
        const body = await response.json();
        if (stopped) return;
        if (response.status === 409 && body.code === 'REMOTE_PHONE_IN_USE') {
          setConnection(null);
          setMessage('Un autre téléphone est déjà connecté. Demandez à l’ordinateur de le déconnecter.');
          return;
        }
        if (response.status === 409 && body.code === 'REMOTE_PHONE_DISCONNECTED') {
          setConnection(null);
          setMessage('Cette télécommande a été déconnectée depuis l’ordinateur. Attendez sa réactivation.');
          return;
        }
        if (response.status === 401 || response.status === 404) {
          stopped = true; setInvalid(true); setConnection(null); setMessage('Ce lien n’est plus valide. Scannez le QR code actuel de votre équipe.'); return;
        }
        if (!response.ok) throw new Error();
        const receivedMono = performance.now();
        const roundTripMs = receivedMono - sentAt;
        // Approximate the return trip; the computer remains authoritative.
        setConnection({ snapshot: body.snapshot, status: body.status, transport: body.transport, serverNow: body.serverNow + roundTripMs / 2, receivedMono, roundTripMs });
        setMessage(body.status === 'online' ? '' : 'Votre équipe est associée. Activez la télécommande sur le minuteur de l’ordinateur pour commencer.');
        setNow(performance.now());
      } catch { if (!stopped) { setConnection(null); setMessage('Connexion interrompue. Reconnexion automatique…'); } }
      finally { busy = false; }
    }
    refresh.current = read;
    const visible = () => { if (!document.hidden) void read(); };
    const poll = setInterval(() => void read(), 500);
    const clock = setInterval(() => { if (!document.hidden) setNow(performance.now()); }, 250);
    const leave = () => {
      stopped = true;
      void fetch('/api/timer-remote', {
        method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}`, 'X-Remote-Phone-Id': phoneId! },
        body: JSON.stringify({ operation: 'phone-leave', id }), keepalive: true,
      }).catch(() => {});
    };
    const resume = () => { stopped = false; void read(); };
    document.addEventListener('visibilitychange', visible);
    window.addEventListener('online', visible);
    window.addEventListener('pagehide', leave);
    window.addEventListener('pageshow', resume);
    void read();
    return () => { mounted.current = false; stopped = true; controller.abort(); clearInterval(poll); clearInterval(clock); document.removeEventListener('visibilitychange', visible); window.removeEventListener('online', visible); window.removeEventListener('pagehide', leave); window.removeEventListener('pageshow', resume); };
  }, []);

  const snapshot = connection?.snapshot;
  const fresh = Boolean(connection && connection.status === 'online' && now - connection.receivedMono < 3500);
  const usable = fresh && Boolean(snapshot?.activeId) && !snapshot?.blocked && !pending && !invalid;
  const remaining = snapshot ? snapshot.running && fresh ? (snapshot.deadline - connection!.serverNow - (now - connection!.receivedMono)) / 1000 : snapshot.remaining : 0;
  const seconds = Math.ceil(Math.abs(remaining));
  const time = `${remaining < 0 ? '+' : ''}${Math.floor(seconds / 60).toString().padStart(2, '0')}:${(seconds % 60).toString().padStart(2, '0')}`;
  const finished = Boolean(snapshot && snapshot.completed === snapshot.total && snapshot.total > 0);
  const people = snapshot?.participants ?? [];
  const visibleIndices = snapshot?.lists?.length ? snapshot.lists.flatMap(list => list.indices) : people.slice(0, 3).map((_, index) => index);
  const visiblePeople = [...new Set(visibleIndices)].flatMap(index => people[index] ? [{ person: people[index], index }] : []);
  const canPrevious = Boolean(snapshot?.page === 'timer' && snapshot.participants.slice(0, snapshot.participantIndex).some(person => !person.postponed));

  useEffect(() => {
    if (!pending) return;
    if (awaitingVersion.current && snapshot?.version !== awaitingVersion.current) {
      awaitingVersion.current = null; pendingRef.current = false; setPending(false);
      return;
    }
    const timeout = setTimeout(() => {
      awaitingVersion.current = null; pendingRef.current = false; setPending(false);
      setMessage('Confirmation tardive. Vérifiez l’ordinateur avant de réessayer.');
    }, 5500);
    return () => clearTimeout(timeout);
  }, [pending, snapshot?.version]);

  async function command(action: RemoteCommand['action'], targetIndex?: number, choiceIndex?: number, text?: string) {
    if (!usable || !snapshot || !credentials.current || pendingRef.current || (snapshot.blackScreen && action !== 'black-screen' && action !== 'start')) return;
    pendingRef.current = true; setPending(true); setConfirmNext(null);
    setConfirmRestart(null);
    setConfirmPenalty(null);
    try {
      // getRandomValues also works on an HTTP LAN preview, unlike randomUUID.
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      bytes[6] = (bytes[6] & 15) | 64; bytes[8] = (bytes[8] & 63) | 128;
      const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
      const requestId = `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
      const response = await fetch('/api/timer-remote', { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${credentials.current.token}`, 'X-Remote-Phone-Id': credentials.current.phoneId }, body: JSON.stringify({ operation: 'command', id: credentials.current.id, command: { requestId, action, version: snapshot.version, ...(targetIndex === undefined ? {} : { targetIndex }), ...(choiceIndex === undefined ? {} : { choiceIndex }), ...(text === undefined ? {} : { text }) } }), signal: AbortSignal.timeout(5000) });
      if (!mounted.current) return;
      if (response.ok) awaitingVersion.current = snapshot.version;
      setMessage(response.ok ? 'Commande envoyée · en attente du minuteur.' : response.status === 409 ? 'Le minuteur a changé. Réessayez après synchronisation.' : 'Commande non envoyée. Vérifiez la connexion.');
      await refresh.current();
    } catch { if (mounted.current) setMessage('Envoi non confirmé. Vérifiez le minuteur avant de réessayer.'); }
    finally { if (!awaitingVersion.current) { pendingRef.current = false; if (mounted.current) setPending(false); } }
  }

  function pageNavigation() {
    return snapshot?.lists?.map((list, index) => {
      const label = list.key === 'mood' ? 'Humeurs' : list.key === 'timer' ? 'Tour de parole' : list.key.includes('absent') ? 'Absents' : 'Présents';
      return list.pages > 1 && <nav key={list.key} aria-label={`Pages · ${label}`} className="flex items-center justify-between gap-2 rounded-2xl border border-blue-100 bg-blue-50/70 p-2">
        <Button type="button" aria-label={`Page précédente · ${label}`} title="Page précédente" disabled={!usable || snapshot.blackScreen || list.page === 0} onClick={() => void command('list-previous', index)} className="grid size-12 shrink-0 place-items-center rounded-xl border border-control bg-white text-brand active:scale-95 motion-reduce:transition-none disabled:bg-slate-100 disabled:text-slate-500" variant="ghost"><KeyboardArrowUpRounded aria-hidden="true" /></Button>
        <span className="min-w-0 text-center text-xs font-semibold tabular-nums text-ink" role="status"><span className="block text-[10px] font-medium text-slate-600">Liste sur l’écran principal</span>{label} · {list.page + 1} / {list.pages}</span>
        <Button type="button" aria-label={`Page suivante · ${label}`} title="Page suivante" disabled={!usable || snapshot.blackScreen || list.page + 1 >= list.pages} onClick={() => void command('list-next', index)} className="grid size-12 shrink-0 place-items-center rounded-xl border border-control bg-white text-brand active:scale-95 motion-reduce:transition-none disabled:bg-slate-100 disabled:text-slate-500" variant="ghost"><KeyboardArrowDownRounded aria-hidden="true" /></Button>
      </nav>;
    });
  }
  function screenScrollControls() {
    return snapshot?.scroll && <section aria-label="Défilement de l’écran principal" className="rounded-2xl border border-blue-100 bg-white p-3 shadow-sm shadow-blue-900/5">
      <div className="mb-2 flex items-center gap-2"><DesktopWindowsRounded size={18} className="text-brand" aria-hidden="true" /><div><h2 className="text-sm font-bold text-ink">Écran principal</h2><p className="text-xs text-slate-600">Faire défiler l’ordinateur</p></div></div>
      <div className="grid grid-cols-2 gap-2">
        <Button type="button" aria-label="Faire défiler l’écran principal vers le haut" disabled={!usable || snapshot.blackScreen || !snapshot.scroll.up} onClick={() => void command('scroll-up')} className="min-h-12 rounded-xl border border-control bg-white text-sm font-bold text-brand active:scale-[.98] motion-reduce:transition-none disabled:bg-slate-100 disabled:text-slate-500" variant="ghost"><KeyboardArrowUpRounded aria-hidden="true" /> Monter</Button>
        <Button type="button" aria-label="Faire défiler l’écran principal vers le bas" disabled={!usable || snapshot.blackScreen || !snapshot.scroll.down} onClick={() => void command('scroll-down')} className="min-h-12 rounded-xl border border-control bg-white text-sm font-bold text-brand active:scale-[.98] motion-reduce:transition-none disabled:bg-slate-100 disabled:text-slate-500" variant="ghost"><KeyboardArrowDownRounded aria-hidden="true" /> Descendre</Button>
      </div>
    </section>;
  }
  return <div className="relative flex min-h-0 flex-1 justify-center overflow-y-auto overscroll-contain bg-[#f3f7fb] px-3 pt-[max(10px,env(safe-area-inset-top))] sm:px-6">
    <div className="flex min-h-full w-full max-w-xl flex-col">
      <header className="sticky top-0 z-20 -mx-3 flex shrink-0 items-center justify-between gap-3 border-b border-blue-100 bg-[#f8fbff]/95 px-4 py-2.5 backdrop-blur-md sm:-mx-6 sm:px-6">
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-brand text-white shadow-sm shadow-blue-900/20"><SmartphoneRounded size={20} aria-hidden="true" /></span>
          <div className="min-w-0"><p className="text-[11px] font-extrabold text-brand">INFOMIL<span className="text-accent">.</span></p><h1 className="truncate text-sm font-bold text-ink">Télécommande</h1></div>
        </div>
        <span className={`inline-flex shrink-0 items-center gap-2 rounded-full border px-3 py-2 text-xs font-semibold ${fresh ? 'border-emerald-200 bg-emerald-50 text-emerald-900' : invalid ? 'border-red-200 bg-red-50 text-red-900' : 'border-slate-300 bg-white text-slate-700'}`} role="status" aria-live="polite">
          <span className={`size-2 rounded-full ${fresh ? 'bg-emerald-600' : invalid ? 'bg-red-600' : 'bg-slate-500'}`} />{fresh ? 'En ligne' : invalid ? 'Lien invalide' : 'Hors ligne'}
        </span>
      </header>

      <div className="flex flex-1 flex-col gap-4 py-4">
        {snapshot?.page !== 'timer' && screenScrollControls()}
        {snapshot?.page === 'participants' && <section aria-labelledby="remote-presence-title" className="flex flex-col gap-3">
          <div className="flex items-end justify-between gap-3 px-1">
            <div><p className="text-[10px] font-bold uppercase text-brand">Étape 1 · Présences</p><h2 id="remote-presence-title" className="text-xl font-bold text-ink">Toute l’équipe</h2></div>
            <span className="shrink-0 rounded-full bg-white px-3 py-1.5 text-xs font-semibold text-slate-700">{people.filter(person => person.present).length} présents · {people.length} personnes</span>
          </div>
          {pageNavigation()}
          <ol aria-label="Présences de l’équipe" className="flex flex-col gap-2">
            {visiblePeople.map(({ person, index }) => <li key={`${index}-${person.name}`} aria-current={person.active ? 'true' : undefined} data-remote-active={person.active ? 'true' : undefined} className={`flex min-h-[76px] items-center gap-3 rounded-2xl border bg-white p-3 shadow-sm shadow-blue-900/5 ${person.active ? 'border-brand ring-2 ring-brand/15' : 'border-[#dce4e1]'}`}>
              <span aria-hidden="true" className={`grid size-10 shrink-0 place-items-center rounded-full text-sm font-bold ${person.present ? 'bg-[#e6f4ed] text-[#176b49]' : 'bg-slate-100 text-slate-600'}`}>{Array.from(person.name)[0]?.toLocaleUpperCase('fr-FR')}</span>
              <div className="min-w-0 flex-1"><p className="truncate text-sm font-bold text-ink">{person.name}</p><p className={`mt-0.5 text-xs font-medium ${person.present ? 'text-[#176b49]' : 'text-slate-600'}`}>{person.present ? 'Présent(e)' : 'Absent(e)'}{person.active ? ' · Sélectionné(e)' : ''}</p></div>
              <Button type="button" aria-pressed={person.present} aria-label={`${person.present ? 'Marquer absent(e)' : 'Marquer présent(e)'} · ${person.name}`} disabled={!usable || pending} onClick={() => void command('attendance-toggle', index)} className={`min-h-11 min-w-11 rounded-lg border px-3 text-xs font-bold focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-brand disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-600 ${person.present ? 'border-slate-400 bg-white text-ink' : 'border-[#176b49] bg-[#176b49] text-white hover:bg-[#12583c]'}`} variant="ghost">{person.present ? 'Absent(e)' : 'Présent(e)'}</Button>
            </li>)}
          </ol>
          {!people.length && <p className="rounded-lg border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-700">Aucune personne dans l’équipe.</p>}
        </section>}

        {snapshot?.page === 'mood' && <section aria-labelledby="remote-mood-title" className="flex flex-col gap-3">
          <div className="flex items-end justify-between gap-3 px-1">
            <div><p className="text-[10px] font-bold uppercase text-brand">Étape 2 · Humeurs</p><h2 id="remote-mood-title" className="text-xl font-bold text-ink">Toute l’équipe</h2></div>
            {!snapshot.activityLocal && <span className="shrink-0 rounded-full bg-white px-3 py-1.5 text-xs font-semibold text-slate-700">{people.filter(person => person.mood !== null).length} / {people.length} prêtes</span>}
          </div>
          <p className="px-1 text-xs leading-relaxed text-slate-700">{snapshot.activity ? `${snapshot.activity.title} · choisissez une réponse pour chaque personne présente.` : snapshot.activityLocal ? 'L’activité est en cours de chargement.' : 'Choisissez une humeur pour chaque personne présente.'}</p>
          {pageNavigation()}
          <ol aria-label="Humeurs de l’équipe" className="flex flex-col gap-2">
            {visiblePeople.map(({ person, index }) => <li key={`${index}-${person.name}`} aria-current={person.active ? 'true' : undefined} data-remote-active={person.active ? 'true' : undefined} className={`rounded-2xl border bg-white p-3 shadow-sm shadow-blue-900/5 ${person.active ? 'border-brand ring-2 ring-brand/15' : 'border-[#dce4e1]'}`}>
              <div className="mb-2 flex min-w-0 items-center gap-2">
                <span aria-hidden="true" className={`grid size-9 shrink-0 place-items-center rounded-full text-sm font-bold ${person.postponed ? 'bg-amber-100 text-amber-900' : person.mood !== null ? 'bg-[#e6f4ed] text-[#176b49]' : 'bg-blue-50 text-brand'}`}>{Array.from(person.name)[0]?.toLocaleUpperCase('fr-FR')}</span>
                <div className="min-w-0 flex-1"><p className="truncate text-sm font-bold text-ink">{person.name}</p>{!snapshot.activityLocal && <p className="text-xs text-slate-700">{person.mood !== null ? `Humeur ${person.mood} sur 4` : 'Humeur à renseigner'}{person.postponed ? ' · Passage reporté' : ''}</p>}</div>
                {snapshot.canPostpone && <Button type="button" aria-pressed={person.postponed} aria-label={`${person.postponed ? 'Annuler le report du passage de' : 'Reporter le passage de'} ${person.name}`} disabled={!usable || !person.present || pending} onClick={() => void command('mood-postpone', index)} className="min-h-11 max-w-28 shrink-0 rounded-lg border border-amber-700 bg-amber-50 px-3 text-xs font-bold text-amber-950 focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-amber-800 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-600" variant="ghost">{person.postponed ? 'Reprendre' : 'Reporter passage'}</Button>}
              </div>
              {!snapshot.activityLocal && <div className="grid grid-cols-4 gap-2" role="group" aria-label={`Humeur de ${person.name}`}>
                {([
                  ['1', 'mood-1', 'border-red-700 bg-red-50 text-red-950 aria-pressed:bg-red-700 aria-pressed:text-white'],
                  ['2', 'mood-2', 'border-blue-700 bg-blue-50 text-blue-950 aria-pressed:bg-blue-700 aria-pressed:text-white'],
                  ['3', 'mood-3', 'border-green-700 bg-green-50 text-green-950 aria-pressed:bg-green-700 aria-pressed:text-white'],
                  ['4', 'mood-4', 'border-yellow-700 bg-yellow-50 text-yellow-950 aria-pressed:bg-yellow-400 aria-pressed:text-yellow-950'],
                ] as const).map(([value, action, color]) => <Button key={value} type="button" aria-label={`Humeur ${value} pour ${person.name}`} aria-pressed={person.mood === Number(value)} disabled={!usable || !person.present || !snapshot.canVote || pending} onClick={() => void command(action, index)} className={`min-h-11 rounded-lg border-2 text-sm font-extrabold focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-600 ${color}`} variant="ghost">{value}</Button>)}
              </div>}
              {snapshot.activity && <div className="grid grid-cols-2 gap-2" role="group" aria-label={`${snapshot.activity.title} de ${person.name}`}>
                {snapshot.activity.choices.map((choice, choiceIndex) => <Button key={choice} type="button" aria-label={`${choice} pour ${person.name}`} aria-pressed={snapshot.activity!.selected[index] === choiceIndex} disabled={!usable || !person.present || pending} onClick={() => void command('activity-choice', index, choiceIndex)} className="min-h-11 rounded-lg border-2 border-control bg-white px-2 text-xs font-bold text-ink aria-pressed:border-brand aria-pressed:bg-blue-50 disabled:bg-slate-100 disabled:text-slate-600" variant="ghost">{choice}</Button>)}
              </div>}
              {snapshot.activity?.textEnabled && snapshot.activity.selected[index] !== null && (person.active
                ? <ActivityText key={`${index}-${snapshot.activity.selected[index]}-${snapshot.activity.text}`} name={person.name} initial={snapshot.activity.text} disabled={!usable || pending} save={text => void command('activity-text', index, snapshot.activity!.selected[index] ?? undefined, text)} />
                : <Button type="button" disabled={!usable || pending} onClick={() => void command('activity-select', index)} className="mt-2 min-h-11 rounded-lg border border-control px-3 text-xs font-bold text-brand" variant="ghost">Modifier la précision</Button>)}
            </li>)}
          </ol>
          {!people.length && <p className="rounded-lg border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-700">Aucune personne présente.</p>}
        </section>}

        {snapshot?.page === 'timer' && <>
          <section aria-label="Passage en cours" className="relative overflow-hidden rounded-3xl border border-blue-100 bg-white p-5 shadow-sm shadow-blue-900/10 before:absolute before:inset-x-0 before:top-0 before:h-1 before:bg-linear-to-r before:from-brand before:via-[#75a8d1] before:to-accent">
            <div className="flex items-center justify-between gap-3"><p className="truncate text-xs font-semibold text-slate-700">{snapshot.teamName || 'Point quotidien'}</p><span className={`shrink-0 rounded-full px-2.5 py-1 text-[11px] font-bold ${snapshot.running && fresh ? 'bg-[#e6f4ed] text-[#176b49]' : finished ? 'bg-[#e6f4ed] text-[#176b49]' : 'bg-amber-50 text-amber-950'}`}>{finished ? 'Terminé' : snapshot.running ? 'En cours' : 'En pause'}</span></div>
            <p className="mt-4 text-[10px] font-bold uppercase text-brand">{finished ? 'Merci à toute l’équipe' : 'La parole est à'}</p>
            <h2 className="mt-1 wrap-anywhere text-2xl leading-tight font-bold text-ink">{snapshot.speaker || (finished ? 'Bravo !' : 'À vous de jouer')}</h2>
            <div className="mt-4 flex items-center justify-between gap-3 rounded-2xl bg-[#f1f6fc] px-4 py-3"><span className="text-xs font-semibold text-slate-700">{remaining < 0 && fresh ? 'Dépassement' : 'Temps restant'}</span><span aria-label="Temps restant" className={`text-4xl font-extrabold tracking-tight tabular-nums ${remaining < 0 && fresh ? 'text-red-800' : 'text-brand'}`}>{fresh && snapshot ? time : '—:—'}</span></div>
            {snapshot.blackScreen && <p className="mt-3 rounded-md bg-slate-100 p-2 text-xs font-semibold text-slate-800">Économiseur actif · minuteur en pause.</p>}
          </section>
          {screenScrollControls()}
          <section aria-labelledby="remote-lineup-title" className="flex flex-col gap-2">
            <div className="flex items-end justify-between gap-3 px-1"><div><p className="text-[10px] font-bold uppercase text-brand">Étape 3 · Passage</p><h2 id="remote-lineup-title" className="text-lg font-bold text-ink">Ordre de parole</h2></div><span className="shrink-0 text-xs font-semibold text-slate-700">{snapshot.completed} / {snapshot.total} terminés</span></div>
            {pageNavigation()}
            <ol aria-label="Ordre de parole" className="flex flex-col gap-2">
              {visiblePeople.map(({ person, index }) => <li key={`${index}-${person.name}`} aria-current={person.active ? 'step' : undefined} data-remote-active={person.active ? 'true' : undefined} className={`scroll-m-3 flex min-h-14 items-center gap-3 rounded-lg border px-3 py-2 ${person.active ? 'border-brand bg-[#eaf2f8] ring-2 ring-brand/15' : person.done ? 'border-[#b9daca] bg-[#edf7f1]' : 'border-[#dce4e1] bg-white'}`}>
                <span aria-hidden="true" className={`grid size-8 shrink-0 place-items-center rounded-full text-xs font-bold ${person.active ? 'bg-brand text-white' : person.done ? 'bg-[#176b49] text-white' : 'bg-slate-100 text-slate-700'}`}>{person.done ? '✓' : index + 1}</span>
                <span className="min-w-0 flex-1 truncate text-sm font-semibold text-ink">{person.name}</span>
                <span className={`shrink-0 text-[11px] font-semibold ${person.active ? 'text-brand' : person.postponed ? 'text-amber-900' : person.done ? 'text-[#176b49]' : 'text-slate-600'}`}>{person.active ? 'En cours' : person.postponed ? 'En attente' : person.done ? 'Terminé' : 'À venir'}</span>
              </li>)}
            </ol>
          </section>
        </>}

        {!snapshot && <section className="grid min-h-64 content-center justify-items-center gap-2 rounded-lg border border-dashed border-slate-300 bg-white p-6 text-center">
          {invalid ? <LinkOffRounded className="text-red-700" size={36} /> : <SmartphoneRounded className="text-brand" size={36} />}
          <h2 className="text-lg font-bold text-ink">{invalid ? 'Association indisponible' : 'En attente de l’ordinateur'}</h2>
          <p className="max-w-sm text-sm leading-relaxed text-slate-700">{message || 'Ouvrez Participants, Humeurs ou Minuteur sur l’ordinateur. La télécommande suivra automatiquement la page active.'}</p>
        </section>}
      </div>

      <footer className="sticky bottom-0 z-20 -mx-3 mt-auto border-t border-blue-100 bg-[#f8fbff]/95 px-3 pt-3 pb-[max(12px,env(safe-area-inset-bottom))] shadow-[0_-8px_24px_rgba(32,95,157,0.06)] backdrop-blur-md sm:-mx-6 sm:px-6 [@media(max-height:450px)]:static">
        {snapshot?.page === 'participants' && <Button type="button" disabled={!usable || !snapshot.canContinue || pending} onClick={() => void command('participant-continue')} className="min-h-12 w-full rounded-xl bg-brand px-4 text-sm font-bold text-white focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-brand disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-700">Continuer vers les humeurs</Button>}
        {snapshot?.page === 'mood' && <Button type="button" disabled={!usable || !snapshot.canContinue || pending} onClick={() => void command('mood-continue')} className="min-h-12 w-full rounded-xl bg-brand px-4 text-sm font-bold text-white focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-brand disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-700">Continuer vers le minuteur</Button>}
        {snapshot?.page === 'timer' && <section className="flex flex-col gap-2" aria-label="Commandes à distance">
          {confirmNext && confirmNext === snapshot.version && usable && !snapshot.blackScreen ? <div className="rounded-lg border border-orange-300 bg-orange-50 p-3"><p className="text-sm font-bold text-ink">Terminer ce passage ?</p><p className="mt-1 text-xs leading-relaxed text-slate-700">{snapshot.nextSpeaker ? `${snapshot.nextSpeaker} prendra la parole immédiatement.` : 'Ce passage sera terminé sur l’ordinateur.'}</p><div className="mt-2 grid grid-cols-2 gap-2"><Button type="button" onClick={() => setConfirmNext(null)} className="min-h-11 rounded-lg border border-slate-500 bg-white text-sm font-semibold text-ink" variant="ghost">Annuler</Button><Button type="button" onClick={() => void command('next')} className="min-h-11 rounded-lg bg-brand text-sm font-bold text-white">Confirmer</Button></div></div> : <div className="grid grid-cols-[1fr_1fr_1.2fr] gap-2">
            <MotionButton whileTap={reducedMotion ? undefined : { scale: .96 }} type="button" disabled={!usable} aria-label={pending ? 'Transmission…' : snapshot.running ? 'Mettre en pause' : 'Démarrer / reprendre'} onClick={() => void command(snapshot.running ? 'pause' : 'start')} className="order-2 flex min-h-18 min-w-0 flex-col items-center justify-center gap-1 rounded-2xl border border-brand bg-brand px-2 text-xs font-bold text-white shadow-md shadow-blue-900/15 focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-brand disabled:cursor-not-allowed disabled:border-slate-300 disabled:bg-slate-100 disabled:text-slate-600 disabled:shadow-none">
              {snapshot.running ? <PauseRounded size={20} /> : <PlayArrowRounded size={20} />}{pending ? 'Envoi…' : snapshot.running ? 'Pause' : 'Reprendre'}
            </MotionButton>
            <Button type="button" aria-label="Passage précédent" title="Passage précédent" disabled={!usable || snapshot.blackScreen || !canPrevious} onClick={() => void command('previous')} className="order-1 flex min-h-18 min-w-0 flex-col items-center justify-center gap-1 rounded-2xl border border-control bg-white px-2 text-xs font-bold text-brand transition-colors hover:bg-blue-50 active:scale-[.98] motion-reduce:transition-none focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-brand disabled:cursor-not-allowed disabled:border-slate-300 disabled:bg-slate-100 disabled:text-slate-600" variant="ghost"><SkipPreviousRounded /><span>Précédent</span></Button>
            <Button type="button" aria-label="Passage suivant" disabled={!usable || snapshot.blackScreen} onClick={() => setConfirmNext(snapshot.version)} className="order-3 flex min-h-18 min-w-0 flex-col items-center justify-center gap-1 rounded-2xl border border-[#a84f0b] bg-[#fff3e3] px-2 text-xs font-bold text-[#8f4309] transition-colors hover:bg-orange-100 active:scale-[.98] motion-reduce:transition-none focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-brand disabled:cursor-not-allowed disabled:border-slate-300 disabled:bg-slate-100 disabled:text-slate-700" variant="ghost"><SkipNextRounded /><span>Suivant</span></Button>
          </div>}
          <div className="grid grid-cols-3 gap-2">
            <Button type="button" aria-label="Redémarrer" disabled={!usable || snapshot.blackScreen} onClick={() => setConfirmRestart(snapshot.version)} className="flex min-h-14 min-w-0 flex-col gap-0 rounded-xl border border-slate-400 bg-white px-1 text-xs font-semibold text-ink has-[>svg]:px-1 focus-visible:outline-3 focus-visible:outline-brand disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-600" variant="ghost"><RestartAltRounded size={20} />Redémarrer</Button>
            <Button type="button" aria-label="Pénalité de 50 points" disabled={!usable || snapshot.blackScreen || (snapshot.manualPenalty ?? 0) > 999_950} onClick={() => setConfirmPenalty(snapshot.version)} className="flex min-h-14 min-w-0 flex-col gap-0 rounded-xl border border-amber-700 bg-amber-50 px-1 text-xs font-semibold text-amber-950 has-[>svg]:px-1 focus-visible:outline-3 focus-visible:outline-brand disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-600" variant="ghost"><WarningAmberRounded size={20} />−50</Button>
            <Button type="button" aria-pressed={snapshot.blackScreen ?? false} aria-label={snapshot.blackScreen ? 'Quitter l’économiseur' : 'Économiseur d’écran'} disabled={!usable} onClick={() => void command('black-screen')} className="flex min-h-14 min-w-0 flex-col gap-0 rounded-xl border border-slate-400 bg-white px-1 text-xs font-semibold text-ink has-[>svg]:px-1 focus-visible:outline-3 focus-visible:outline-brand disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-600" variant="ghost"><DesktopWindowsRounded size={20} />{snapshot.blackScreen ? 'Revenir' : 'Économiseur'}</Button>
          </div>
          {(snapshot.manualPenalty ?? 0) > 0 && <p className="text-center text-xs font-semibold text-amber-950">Pénalités manuelles : −{snapshot.manualPenalty} points</p>}
        </section>}
      </footer>

      <div className="flex flex-col gap-2 py-3">
        <p role="status" aria-live="polite" className="px-2 text-center text-xs leading-relaxed text-slate-700">{invalid && <LinkOffRounded className="mr-1" size={16} />}{message || (snapshot?.blocked ? 'Fermez la fenêtre sur l’ordinateur pour reprendre le contrôle.' : fresh ? 'Synchronisé avec l’ordinateur.' : 'Connexion en attente.')}</p>
        {connection && connection.roundTripMs > 1000 && <p role="note" className="rounded-lg bg-amber-50 p-2 text-center text-xs leading-relaxed text-amber-950">Réseau lent · aller-retour {Math.round(connection.roundTripMs)} ms. Les commandes attendent la confirmation de l’ordinateur.</p>}
        {storageNotice && <p role="note" className="rounded-lg bg-amber-50 p-2 text-xs leading-relaxed text-amber-950">{storageNotice}</p>}
        <CompanionInstall />
        {connection && <Button type="button" onClick={() => {
          try { localStorage.removeItem(COMPANION_PAIRING_KEY); } catch { /* Clear the current page even when storage is blocked. */ }
          location.replace('/remote');
        }} className="min-h-11 rounded-lg text-xs font-semibold text-slate-700 underline decoration-slate-400 underline-offset-4 focus-visible:outline-2 focus-visible:outline-brand" variant="ghost">Oublier cette équipe sur ce téléphone</Button>}
        <p className="flex items-center justify-center gap-1.5 pb-1 text-[10px] text-slate-600"><ShieldOutlined size={16} />Lien privé · aucun téléchargement{connection?.transport === 'instance' ? ' · serveur unique' : ''}</p>
      </div>

      <Dialog open={Boolean(confirmRestart && confirmRestart === snapshot?.version && usable && !snapshot?.blackScreen)} onOpenChange={next => { if (!next) (() => setConfirmRestart(null))?.(); }}><DialogContent showCloseButton={false} className="min-h-0 rounded-[12px] border-[1px_solid_#dce3e1] max-w-[400px]" aria-labelledby="remote-restart-title" aria-describedby="remote-restart-description">
        <DialogTitle id="remote-restart-title" className="shrink-0 px-5 pt-5 pb-2">Redémarrer ce passage ?</DialogTitle>
        <div className="min-h-0 overflow-y-auto px-5 py-3"><p id="remote-restart-description" className="text-sm leading-relaxed text-slate-700">Le décompte de {snapshot?.speaker} reviendra à sa durée initiale, en pause. Le temps déjà parlé et les pénalités sont conservés. La prochaine reprise comptera comme une nouvelle tentative.</p></div>
        <DialogFooter><Button autoFocus onClick={() => setConfirmRestart(null)} variant="ghost" className="min-h-[44px]">Non</Button><Button onClick={() => void command('restart')} variant="ghost" className="min-h-[44px]">Oui, redémarrer</Button></DialogFooter>
      </DialogContent></Dialog>
      <Dialog open={Boolean(confirmPenalty && confirmPenalty === snapshot?.version && usable && !snapshot?.blackScreen)} onOpenChange={next => { if (!next) (() => setConfirmPenalty(null))?.(); }}><DialogContent showCloseButton={false} className="min-h-0 border-[1px_solid_#dce3e1] rounded-[12px] max-w-[400px]" aria-labelledby="remote-penalty-title" aria-describedby="remote-penalty-description">
        <DialogTitle id="remote-penalty-title" className="shrink-0 px-5 pt-5 pb-2">Ajouter une pénalité ?</DialogTitle>
        <div className="min-h-0 overflow-y-auto px-5 py-3"><p id="remote-penalty-description" className="text-sm leading-relaxed text-slate-700">Ajouter 50 points de pénalité à <strong>{snapshot?.speaker}</strong> pour ce passage ? Cette action ne peut pas être annulée depuis le téléphone.</p></div>
        <DialogFooter><Button autoFocus onClick={() => setConfirmPenalty(null)} variant="ghost" className="min-h-[44px]">Annuler</Button><Button onClick={() => void command('penalty')} variant="default" className="min-h-[44px]">Ajouter −50 points</Button></DialogFooter>
      </DialogContent></Dialog>
    </div>
  </div>;
}