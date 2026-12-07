import test from 'node:test';
import assert from 'node:assert/strict';
import { addLateArrival, finishWaitingRound, roundSpeakers, rejoinCheckpoint } from '../src/lib/timer/timer-completion.ts';
import { activityContext, checkpointContext, checkpointDay, parseCheckpoint, type TimerState } from '../src/lib/timer/timer-checkpoint.ts';
import { completedRound } from '../src/lib/history/history.ts';
import type { TeamState } from '../src/types/team.ts';

const team: TeamState = { roster: [
  { id: 'alice', name: 'Alice', present: true, mood: 2, moodUpdatedAt: null },
  { id: 'bob', name: 'Bob', present: true, mood: null, moodUpdatedAt: null },
], session: ['alice', 'bob'], postponed: ['bob'], duration: 120, warning: 0, sound: false };
const waiting = (): TimerState => ({ people: team.roster.map(person => ({ ...person, done: person.id === 'alice', postponed: person.id === 'bob', started: person.id === 'alice', speakingSeconds: person.id === 'alice' ? 8 : 4, budgetSeconds: 120, attempts: 1, timeUp: false })), activeId: null, previousId: 'alice', remaining: 120, turnTotal: 120, running: false, turnStarted: false, focusMode: false, managing: false, ended: false, warned: false, deadline: 0 });

test('explicit finish excludes postponed people, including partial attempts, without mutating attendance', () => {
  const original = waiting();
  const finished = finishWaitingRound(original)!;
  assert.ok(finished.people.every(person => person.done));
  assert.equal(original.people[1].done, false);
  assert.equal(finished.people[1].present, true);
  assert.equal(finished.people[1].speakingSeconds, 4);
  const archived = completedRound('round-skipped', roundSpeakers(finished.people));
  assert.deepEqual(archived.people.map(person => person.id), ['alice']);
  assert.equal(archived.people[0].speakingSeconds, 8);
  assert.equal(finishWaitingRound(finished), null, 'repeated finish cannot archive twice');
});

test('finish is blocked during a turn, with available speakers, or without a completed passage', () => {
  assert.equal(finishWaitingRound({ ...waiting(), activeId: 'alice' }), null);
  assert.equal(finishWaitingRound({ ...waiting(), running: true }), null);
  const unfinished = waiting();
  unfinished.people[0].done = false;
  assert.equal(finishWaitingRound(unfinished), null);
  unfinished.people[0].postponed = true;
  assert.equal(finishWaitingRound(unfinished), null);
});

test('waiting choice and explicit exclusions survive refresh with stable archive identity', () => {
  const now = new Date();
  const checkpoint = { version: 1, day: checkpointDay(now), context: checkpointContext(team), session: team.session, postponed: team.postponed, timer: waiting(), roundId: null as string | null };
  assert.equal(parseCheckpoint(JSON.stringify(checkpoint), team, now)?.timer.people[1].done, false);
  checkpoint.timer = finishWaitingRound(checkpoint.timer)!;
  checkpoint.roundId = 'round-skipped';
  const restored = parseCheckpoint(JSON.stringify(checkpoint), team, now)!;
  assert.equal(restored.roundId, 'round-skipped');
  assert.ok(restored.timer.people.every(person => person.done));
  assert.deepEqual(roundSpeakers(restored.timer.people).map(person => person.id), ['alice']);
});

test('late mood rebases checkpoint context without losing finished turns or postponed partial time', () => {
  const now = new Date();
  const saved = { version: 1 as const, day: checkpointDay(now), context: checkpointContext(team), session: team.session, postponed: team.postponed!, timer: waiting(), roundId: 'same-round' };
  const slide = { meterId: 'same-meter', title: 'Same meter', image: 'mood-meters/slides/test/page.svg', slideNumber: 2 };
  const resumed = rejoinCheckpoint(saved, { ...team, currentMoodSlide: slide }, 'bob', 4)!;
  assert.equal(resumed.timer.activeId, 'bob');
  assert.equal(resumed.timer.running, false);
  assert.deepEqual(resumed.timer.people[0], saved.timer.people[0]);
  assert.equal(resumed.timer.people[1].speakingSeconds, 4);
  assert.deepEqual(resumed.team.session, team.session);
  assert.deepEqual(resumed.team.postponed, []);
  assert.deepEqual(resumed.team.roster[1].moodSlide, slide);
  const rewritten = { ...saved, timer: resumed.timer, postponed: resumed.team.postponed, context: checkpointContext(resumed.team) };
  assert.equal(parseCheckpoint(JSON.stringify(rewritten), resumed.team, now)?.roundId, 'same-round');
  assert.equal(rejoinCheckpoint(saved, team, 'alice', 2), null);
});

test('absent arrivals join at the end with their activity answer and a recoverable checkpoint', () => {
  const now = new Date();
  const originalTeam = { ...team, roster: [team.roster[0], { ...team.roster[1], present: false }], session: ['alice'], postponed: [] };
  const timer = { ...waiting(), people: [waiting().people[0]], activeId: 'alice', previousId: null, remaining: 77, running: false };
  const activity = { preference: 'random' as const, day: checkpointDay(now), meter: 'traffic' as const, answers: { alice: { choice: 0, text: '' } }, automatic: true as const };
  const checkpoint = { version: 1 as const, day: checkpointDay(now), context: checkpointContext(originalTeam), activity: activityContext(activity), session: ['alice'], postponed: [], timer, roundId: null };
  const joined = addLateArrival(checkpoint, originalTeam, activity, 'bob', { choice: 2 })!;
  assert.deepEqual(joined.timer.people[0], timer.people[0]);
  assert.equal(joined.timer.remaining, 77);
  assert.equal(joined.timer.activeId, 'alice');
  assert.deepEqual(joined.team.session, ['alice', 'bob']);
  assert.equal(joined.team.roster[1].present, true);
  assert.equal(joined.team.roster[1].mood, null);
  assert.equal(joined.activity.answers.bob.choice, 2);
  const rewritten = { ...checkpoint, context: checkpointContext(joined.team), activity: activityContext(joined.activity), session: joined.team.session, timer: joined.timer };
  assert.ok(parseCheckpoint(JSON.stringify(rewritten), joined.team, now, joined.activity));
  assert.equal(addLateArrival(checkpoint, originalTeam, activity, 'bob', { choice: 3 }), null);
  assert.equal(addLateArrival(checkpoint, originalTeam, activity, 'alice', { choice: 0 }), null);
  assert.equal(addLateArrival({ ...checkpoint, timer: { ...timer, running: true } }, originalTeam, activity, 'bob', { choice: 0 }), null);
  assert.equal(addLateArrival({ ...checkpoint, roundId: 'archived' }, originalTeam, activity, 'bob', { choice: 0 }), null);
  const original = { preference: 'original' as const, day: activity.day, meter: null, answers: {}, automatic: true as const };
  const originalCheckpoint = { ...checkpoint, activity: activityContext(original) };
  const mood = addLateArrival(originalCheckpoint, originalTeam, original, 'bob', { mood: 4 })!;
  assert.equal(mood.team.roster[1].mood, 4);
  assert.equal(mood.timer.people[1].mood, 4);
  assert.equal(addLateArrival(originalCheckpoint, originalTeam, original, 'bob', { choice: 0 }), null);
  const legacy = { ...originalCheckpoint, activity: undefined };
  assert.equal(addLateArrival(legacy, originalTeam, activity, 'bob', { mood: 2 })!.timer.people[1].mood, 2);
  const noActive = { ...checkpoint, timer: { ...timer, activeId: null, people: timer.people.map(person => ({ ...person, postponed: true })) } };
  const activated = addLateArrival(noActive, originalTeam, activity, 'bob', { choice: 0 })!;
  assert.equal(activated.timer.activeId, 'bob');
  assert.equal(activated.timer.running, false);
});