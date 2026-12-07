import { localDay } from '../mood/local-meters.ts';
import type { TeamState } from '../../types/team.ts';

const prefix = 'standup.postponed.tab.v1:';
const memory = new Map<string, string | null>();
const unsaved = new Set<string>();
const attendance = (team: TeamState) => JSON.stringify(team.roster.map(person => [person.id, person.present]));

export function readPendingPostponements(teamId: string, team: TeamState) {
  let raw: string | null = null;
  let unavailable = unsaved.has(teamId);
  try {
    raw = unavailable ? memory.get(teamId) ?? null : window.sessionStorage.getItem(prefix + teamId);
    memory.set(teamId, raw);
  } catch {
    raw = memory.get(teamId) ?? null;
    unavailable = true;
  }
  if (!raw) return { postponed: [], unavailable };
  try {
    const saved: unknown = JSON.parse(raw);
    if (!saved || typeof saved !== 'object' || Array.isArray(saved)) throw new Error('Reports invalides');
    const data = saved as Record<string, unknown>;
    if (data.day !== localDay() || data.attendance !== attendance(team)) return { postponed: [], unavailable };
    const postponed = data.postponed;
    if (!Array.isArray(postponed) || postponed.length > 100
      || new Set(postponed).size !== postponed.length
      || !postponed.every((id): id is string => typeof id === 'string' && team.roster.some(person => person.id === id && person.present))) throw new Error('Reports invalides');
    return { postponed, unavailable };
  } catch {
    return { postponed: [], unavailable, invalid: true };
  }
}

export function writePendingPostponements(teamId: string, team: TeamState): boolean {
  const raw = team.postponed?.length ? JSON.stringify({ day: localDay(), attendance: attendance(team), postponed: team.postponed }) : null;
  if (raw === null && memory.has(teamId) && memory.get(teamId) === null && !unsaved.has(teamId)) return true;
  memory.set(teamId, raw);
  try {
    if (raw) window.sessionStorage.setItem(prefix + teamId, raw);
    else window.sessionStorage.removeItem(prefix + teamId);
    unsaved.delete(teamId);
    return true;
  } catch {
    unsaved.add(teamId);
    return false;
  }
}
