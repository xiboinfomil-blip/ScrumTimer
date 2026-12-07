import { switchTimerSpeaker, type TimerState, type TimerCheckpoint } from './timer-checkpoint.ts';
import type { TeamState, Mood } from '../../types/team.ts';
import { localMeters, type LocalMeterData } from '../mood/local-meters.ts';

export type LateAnswer = { mood: Mood } | { choice: number };

export function addLateArrival(checkpoint: TimerCheckpoint, team: TeamState, activity: LocalMeterData, id: string, answer: LateAnswer) {
  const target = team.roster.find(person => person.id === id && !person.present);
  if (!target || checkpoint.roundId || checkpoint.timer.running || checkpoint.session.includes(id)
    || checkpoint.timer.people.some(person => person.id === id)) return null;
  const meter = checkpoint.activity === undefined ? undefined : localMeters.find(item => item.id === activity.meter);
  if (meter ? !('choice' in answer) || !Number.isInteger(answer.choice) || answer.choice < 0 || answer.choice >= meter.choices.length
    : !('mood' in answer) || ![1, 2, 3, 4].includes(answer.mood)) return null;
  const person = { ...target, present: true, mood: 'mood' in answer ? answer.mood : null,
    moodUpdatedAt: 'mood' in answer ? new Date().toISOString() : null,
    moodSlide: 'mood' in answer ? team.currentMoodSlide ?? null : null };
  const nextActivity = meter && 'choice' in answer
    ? { ...activity, answers: { ...activity.answers, [id]: { choice: answer.choice, text: '' } } }
    : activity;
  const nextTeam = { ...team, roster: team.roster.map(candidate => candidate.id === id ? person : candidate), session: [...checkpoint.session, id] };
  const speaker = { ...person, postponed: false, done: false, started: false, speakingSeconds: 0, budgetSeconds: 0, timeUp: false, attempts: 0, manualPenalty: 0 };
  const next = { ...checkpoint.timer, people: [...checkpoint.timer.people, speaker] };
  const timer = next.activeId ? next : switchTimerSpeaker({ ...next, focusMode: false }, id, team.duration);
  return { team: nextTeam, timer, activity: nextActivity };
}

export function rejoinTimer(timer: TimerState, person: TimerState['people'][number], order: string[]): TimerState {
  const rank = order.indexOf(person.id);
  const passed = person.started || !timer.activeId || timer.people.some(candidate => order.indexOf(candidate.id) > rank
    && (candidate.id === timer.activeId || candidate.started || candidate.done));
  const people = passed ? [...timer.people.filter(candidate => candidate.id !== person.id), person]
    : timer.people.map(candidate => candidate.id === person.id ? person : candidate);
  const next = { ...timer, people, managing: false };
  return timer.activeId ? next : switchTimerSpeaker({ ...next, focusMode: false }, person.id);
}

export function rejoinCheckpoint(checkpoint: TimerCheckpoint, team: TeamState, id: string, mood: Mood) {
  const current = checkpoint.timer;
  const target = current.people.find(person => person.id === id && person.postponed && !person.done);
  if (!target || current.running || ![1, 2, 3, 4].includes(mood)) return null;
  const moodUpdatedAt = new Date().toISOString();
  const person = { ...target, postponed: false, mood, moodUpdatedAt, moodSlide: team.currentMoodSlide ?? null };
  const nextTeam = { ...team, postponed: team.postponed?.filter(candidate => candidate !== id), roster: team.roster.map(candidate => candidate.id === id ? { ...candidate, mood, moodUpdatedAt, moodSlide: person.moodSlide } : candidate) };
  const timer = rejoinTimer(current, person, checkpoint.session);
  return { team: nextTeam, timer };
}

// A postponed, terminal entry was explicitly excluded, not given a speaking turn.
export const roundSpeakers = (people: TimerState['people']) => people.filter(person => !person.postponed);

export function finishWaitingRound(timer: TimerState): TimerState | null {
  if (timer.activeId || timer.running || !timer.people.some(person => person.postponed && !person.done)
    || timer.people.some(person => !person.postponed && !person.done)
    || !roundSpeakers(timer.people).some(person => person.done)) return null;
  return { ...timer, people: timer.people.map(person => person.postponed ? { ...person, done: true } : person), managing: false, focusMode: false };
}