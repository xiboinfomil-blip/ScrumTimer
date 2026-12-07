'use client';

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import type { RemoteAction, RemoteSnapshot } from '@/lib/remote/timer-remote';
import { useTimerRemote } from '@/hooks/remote/use-timer-remote';
import { RemotePairingDialog } from '@/components/remote/remote-pairing-dialog';
import { useTeam } from './team-provider';
import { usePathname } from 'next/navigation';

export type RemotePageSnapshot = Omit<RemoteSnapshot, 'version'>;
type RemotePageDispatch = (action: RemoteAction, targetIndex?: number, choiceIndex?: number, text?: string) => void;
interface RemotePageView { snapshot: RemotePageSnapshot; dispatch: RemotePageDispatch; participantIds?: string[] }
interface SynchronizedList { key: string; ids: string[]; page: number; pages: number; changePage: (page: number) => void }
interface RemoteHostContextValue {
  remote: ReturnType<typeof useTimerRemote>;
  openPairing: () => void;
  closePairing: () => void;
  scheduleClosePairing: () => void;
  pairingOpen: boolean;
  registerPage: (view: RemotePageView) => () => void;
  registerList: (list: SynchronizedList) => () => void;
}

const RemoteHostContext = createContext<RemoteHostContextValue | null>(null);
const idleSnapshot: RemotePageSnapshot = {
  page: 'idle', speaker: '', nextSpeaker: '', teamName: '', activeId: null,
  participants: [], participantPresent: false, participantMood: null, participantIndex: 0, participantCount: 0, canVote: false, canPostpone: false, canContinue: false,
  running: false, remaining: 0, deadline: 0, completed: 0, total: 0, blocked: true,
};

export function RemoteHostProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { activeTeamId, ready } = useTeam();
  const [view, setView] = useState<RemotePageView>({ snapshot: idleSnapshot, dispatch: () => {} });
  const viewRef = useRef(view);
  const generation = useRef(0);
  const [lists, setLists] = useState<SynchronizedList[]>([]);
  const [scroll, setScroll] = useState<{ page: RemoteSnapshot['page']; up: boolean; down: boolean } | null>(null);
  useEffect(() => {
    const page = view.snapshot.page;
    const element = page === 'timer' ? document.getElementById('main-content')
      : page === 'mood' ? document.getElementById('mood-page')
        : page === 'participants' ? document.getElementById('participants-page') : null;
    if (!element) { setScroll(null); return; }
    const update = () => {
      const overflow = getComputedStyle(element).overflowY;
      const max = element.scrollHeight - element.clientHeight;
      const next = (page !== 'timer' || element.querySelector('[data-page-scroll]')) && max > 1 && (overflow === 'auto' || overflow === 'scroll') && element.getClientRects().length
        ? { page, up: element.scrollTop > 1, down: element.scrollTop < max - 1 } : null;
      setScroll(current => current?.page === next?.page && current?.up === next?.up && current?.down === next?.down ? current : next);
    };
    const observer = new ResizeObserver(update);
    observer.observe(element);
    Array.from(element.children).forEach(child => observer.observe(child));
    element.addEventListener('scroll', update, { passive: true });
    update();
    return () => { observer.disconnect(); element.removeEventListener('scroll', update); };
  }, [view.snapshot.page]);
  const registerList = useCallback((list: SynchronizedList) => {
    setLists(current => [...current.filter(candidate => candidate.key !== list.key), list]);
    return () => setLists(current => current.filter(candidate => candidate !== list));
  }, []);
  const [pairingOpen, setPairingOpen] = useState(false);
  const [pairingAnchor, setPairingAnchor] = useState<HTMLElement | null>(null);
  const closeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const workflow = pathname === '/participants' || pathname === '/mood' || pathname === '/timer';
  const teamId = ready && workflow ? activeTeamId : null;
  const publish = useCallback((next: RemotePageView, token: number) => {
    if (token !== generation.current) return;
    viewRef.current = next;
    setView(next);
  }, []);
  const registerPage = useCallback((next: RemotePageView) => {
    const token = ++generation.current;
    publish(next, token);
    return () => {
      if (token !== generation.current) return;
      const idle = { snapshot: idleSnapshot, dispatch: () => {} };
      viewRef.current = idle;
      setView(idle);
    };
  }, [publish]);
  const sharedLists = lists.filter(list => list.ids.every(id => view.participantIds?.includes(id))).sort((first, second) => first.key.localeCompare(second.key));
  const dispatch = useCallback((action: RemoteAction, targetIndex?: number, choiceIndex?: number, text?: string) => {
    if (action === 'scroll-up' || action === 'scroll-down') {
      const page = viewRef.current.snapshot.page;
      const element = page === 'timer' ? document.querySelector<HTMLElement>('#main-content:has([data-page-scroll])')
        : page === 'mood' ? document.getElementById('mood-page')
          : page === 'participants' ? document.getElementById('participants-page') : null;
      element?.scrollBy({ top: (action === 'scroll-down' ? 1 : -1) * Math.max(120, element.clientHeight * .7), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
      setScroll(current => current ? { ...current } : current);
    } else if (action === 'list-previous' || action === 'list-next') {
      const list = sharedLists[targetIndex ?? -1];
      if (list) list.changePage(list.page + (action === 'list-next' ? 1 : -1));
      else viewRef.current.dispatch(action, targetIndex, choiceIndex, text);
    } else viewRef.current.dispatch(action, targetIndex, choiceIndex, text);
  }, [sharedLists]);
  const remote = useTimerRemote(teamId, { ...view.snapshot, ...(scroll?.page === view.snapshot.page ? { scroll: { up: scroll.up, down: scroll.down } } : {}), lists: sharedLists.length ? sharedLists.map(list => ({ key: list.key, indices: list.ids.map(id => view.participantIds!.indexOf(id)), page: list.page, pages: list.pages })) : view.snapshot.lists ?? [], blocked: view.snapshot.blocked || pairingOpen }, { dispatch });
  useEffect(() => { if (remote.phoneConnected) setPairingOpen(false); }, [remote.phoneConnected]);
  const openPairing = useCallback(() => {
    if (closeTimer.current) clearTimeout(closeTimer.current);
    setPairingAnchor(document.getElementById('remote-pairing-button'));
    setPairingOpen(true);
  }, []);
  const closePairing = useCallback(() => {
    if (closeTimer.current) clearTimeout(closeTimer.current);
    setPairingOpen(false);
  }, []);
  const scheduleClosePairing = useCallback(() => {
    if (closeTimer.current) clearTimeout(closeTimer.current);
    closeTimer.current = setTimeout(() => setPairingOpen(false), 220);
  }, []);
  useEffect(() => {
    closePairing();
    return () => { if (closeTimer.current) clearTimeout(closeTimer.current); };
  }, [pathname, activeTeamId, closePairing]);
  return <RemoteHostContext.Provider value={{ remote, openPairing, closePairing, scheduleClosePairing, pairingOpen, registerPage, registerList }}>
    {children}
    <RemotePairingDialog open={pairingOpen} anchorEl={pairingAnchor} onClose={closePairing} onEnter={openPairing} onLeave={scheduleClosePairing} remote={remote} />
  </RemoteHostContext.Provider>;
}

export function useRemotePage(snapshot: RemotePageSnapshot, dispatch: RemotePageDispatch, participantIds?: string[]) {
  const context = useContext(RemoteHostContext);
  if (!context) throw new Error('RemoteHostProvider is missing.');
  const { registerPage } = context;
  const dispatchRef = useRef(dispatch);
  const snapshotRef = useRef(snapshot);
  const participantIdsRef = useRef(participantIds);
  const signature = JSON.stringify([snapshot, participantIds]);
  useEffect(() => { dispatchRef.current = dispatch; }, [dispatch]);
  useEffect(() => { snapshotRef.current = snapshot; }, [snapshot]);
  useEffect(() => { participantIdsRef.current = participantIds; }, [participantIds]);
  useEffect(() => registerPage({ snapshot: snapshotRef.current, participantIds: participantIdsRef.current, dispatch: (action, targetIndex, choiceIndex, text) => dispatchRef.current(action, targetIndex, choiceIndex, text) }), [registerPage, signature]);
}

export function useSynchronizedList(list: SynchronizedList) {
  const registerList = useContext(RemoteHostContext)?.registerList;
  const signature = JSON.stringify([list.key, list.ids, list.page, list.pages]);
  const latest = useRef(list);
  useEffect(() => { latest.current = list; }, [list]);
  useEffect(() => {
    if (list.key && registerList) return registerList(latest.current);
  }, [registerList, signature, list.key]);
}

export function useRemoteHost() {
  const context = useContext(RemoteHostContext);
  if (!context) throw new Error('RemoteHostProvider is missing.');
  return context;
}
