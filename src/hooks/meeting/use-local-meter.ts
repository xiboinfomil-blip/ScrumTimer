'use client';

import { useCallback, useEffect, useState } from 'react';
import { localDay, normalizeLocalMeters, type LocalMeterData, type LocalMeterPreference } from '@/lib/mood/local-meters';

const prefix = 'standup.local-meter.v1.';
const memory = new Map<string, LocalMeterData>();
const unsaved = new Set<string>();
export const localMeterChanged = 'standup-local-meter-change';

export function readLocalMeter(teamId: string): { data: LocalMeterData; unavailable: boolean } {
  try {
    if (unsaved.has(teamId)) return { data: normalizeLocalMeters(memory.get(teamId), teamId), unavailable: true };
    const raw = window.localStorage.getItem(prefix + teamId);
    const data = normalizeLocalMeters(raw ? JSON.parse(raw) : memory.get(teamId), teamId);
    memory.set(teamId, data);
    return { data, unavailable: false };
  } catch {
    return { data: normalizeLocalMeters(memory.get(teamId), teamId), unavailable: true };
  }
}

function write(teamId: string, data: LocalMeterData): boolean {
  memory.set(teamId, data);
  let saved = true;
  try { window.localStorage.setItem(prefix + teamId, JSON.stringify(data)); unsaved.delete(teamId); }
  catch { saved = false; unsaved.add(teamId); }
  window.dispatchEvent(new Event(localMeterChanged));
  return saved;
}

export function setLocalMeterPreference(teamId: string, preference: LocalMeterPreference): boolean {
  const current = readLocalMeter(teamId).data;
  return write(teamId, normalizeLocalMeters({ ...current, preference }, teamId));
}

export function useLocalMeter(teamId: string | null) {
  const [snapshot, setSnapshot] = useState<{ teamId: string; data: LocalMeterData; unavailable: boolean } | null>(null);
  useEffect(() => {
    if (!teamId) return;
    const load = () => setSnapshot({ teamId, ...readLocalMeter(teamId) });
    load();
    window.addEventListener(localMeterChanged, load);
    window.addEventListener('storage', load);
    let timer: ReturnType<typeof setTimeout>;
    const schedule = () => {
      clearTimeout(timer);
      const midnight = Date.parse(`${localDay()}T00:00:00+04:00`) + 86_400_000;
      timer = setTimeout(() => { load(); schedule(); }, Math.max(1, midnight - Date.now()));
    };
    const onVisibility = () => { if (document.visibilityState === 'visible') { load(); schedule(); } };
    document.addEventListener('visibilitychange', onVisibility);
    schedule();
    return () => { window.removeEventListener(localMeterChanged, load); window.removeEventListener('storage', load); document.removeEventListener('visibilitychange', onVisibility); clearTimeout(timer); };
  }, [teamId]);
  const update = useCallback((change: (data: LocalMeterData) => LocalMeterData) => {
    if (!teamId) return;
    const next = normalizeLocalMeters(change(readLocalMeter(teamId).data), teamId);
    const saved = write(teamId, next);
    setSnapshot({ teamId, data: next, unavailable: !saved });
  }, [teamId]);
  return { data: snapshot?.teamId === teamId ? snapshot.data : null, unavailable: snapshot?.teamId === teamId && snapshot.unavailable, update };
}
