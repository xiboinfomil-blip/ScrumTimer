import assert from 'node:assert/strict';
import test from 'node:test';
import { chooseLocalMeter, describeLocalAnswer, drawActivity, localDay, localMeters, normalizeLocalMeters } from '../src/lib/mood/local-meters.ts';
import { canStartSession, hasValidSession, normalizeTeam } from '../src/lib/team/team-storage.ts';
import { validateTeamInput } from '../src/lib/team/team-validation.ts';
import { activityContext, checkpointContext, checkpointDay, parseCheckpoint, type TimerCheckpoint } from '../src/lib/timer/timer-checkpoint.ts';
import { completedRound } from '../src/lib/history/history.ts';

test('daily selection is stable for a team and fixed choices remain fixed', () => {
  const first = chooseLocalMeter('random', 'team-a', '2026-12-03');
  assert.ok(localMeters.some(meter => meter.id === first));
  assert.equal(first, chooseLocalMeter('random', 'team-a', '2026-12-03'));
  assert.equal(chooseLocalMeter('traffic', 'team-a', '2026-12-03'), 'traffic');
  assert.equal(chooseLocalMeter('none', 'team-a', '2026-12-03'), null);
  assert.equal(chooseLocalMeter('original', 'team-a', '2026-12-03'), null);
  assert.equal(normalizeLocalMeters({ preference: 'original' }, 'team-a', '2026-12-03').preference, 'original');
  assert.equal(localDay(new Date('2026-12-03T20:01:00Z')), '2026-12-04');
});

test('every activity choice has a short explanation in the same order', () => {
  for (const meter of localMeters) {
    assert.equal(meter.choiceDescriptions.length, meter.choices.length, meter.id);
    for (const description of meter.choiceDescriptions) assert.ok(description.trim() && description.length <= 60, meter.id);
  }
});

test('rose responses preserve several contributions for one person', () => {
  const saved = { preference: 'rose', day: '2026-12-03', meter: 'rose', answers: {
    a: { choice: 1, text: 'Obstacle', notes: ['Victoire', 'Obstacle', ''] },
  } };
  const data = normalizeLocalMeters(saved, 'team-a', '2026-12-03');
  const meter = localMeters.find(item => item.id === data.meter)!;
  assert.equal(describeLocalAnswer(meter, data.answers.a), '🌹 Réussite — Victoire · 🌵 Difficulté — Obstacle');
  assert.deepEqual(data.answers.a.notes, ['Victoire', 'Obstacle', '']);
});

test('responses are retained only for the current meter and day and invalid entries are discarded', () => {
  const saved = { preference: 'traffic', day: '2026-12-03', meter: 'traffic', answers: {
    a: { choice: 2, text: '' }, bad: { choice: 3, text: '' }, malformed: { choice: 0, text: 'x'.repeat(161) },
  } };
  const current = normalizeLocalMeters(saved, 'team-a', '2026-12-03');
  assert.deepEqual({ ...current.answers }, { a: { choice: 2, text: '' } });
  assert.deepEqual({ ...normalizeLocalMeters(saved, 'team-a', '2026-12-04').answers }, {});
  assert.deepEqual({ ...normalizeLocalMeters({ ...saved, preference: 'battery' }, 'team-a', '2026-12-03').answers }, {});
  assert.equal(normalizeLocalMeters({ preference: 'unknown' }, 'team-a', '2026-12-03').meter, null);
});

test('a drawn activity and its answers survive reload but not the next day', () => {
  const saved = { preference: 'random', day: '2026-12-03', meter: 'traffic', answers: {
    a: { choice: 2, text: '' },
  } };
  const sameDay = normalizeLocalMeters(saved, 'team-a', '2026-12-03');
  assert.equal(sameDay.meter, 'traffic');
  assert.deepEqual({ ...sameDay.answers }, saved.answers);
  const nextDay = normalizeLocalMeters(saved, 'team-a', '2026-12-04');
  assert.equal(nextDay.meter, chooseLocalMeter('random', 'team-a', '2026-12-04'));
  assert.deepEqual({ ...nextDay.answers }, {});
  assert.equal(normalizeLocalMeters({ ...saved, meter: 'unknown' }, 'team-a', '2026-12-03').meter, chooseLocalMeter('random', 'team-a', '2026-12-03'));
});

test('automatic draws include the original meter, persist for the day, and preserve existing work', () => {
  const day = '2026-12-03';
  const empty = normalizeLocalMeters(null, 'team', day);
  const local = drawActivity(empty, false, () => 0);
  assert.equal(local.meter, localMeters[0].id);
  assert.equal(local.automatic, true);
  assert.equal(JSON.stringify(normalizeLocalMeters(local, 'team', day)), JSON.stringify(local));
  const original = drawActivity(empty, false, () => 0.999);
  assert.equal(original.preference, 'original');
  assert.equal(original.meter, null);
  assert.equal(normalizeLocalMeters(original, 'team', day).automatic, true);
  assert.equal(normalizeLocalMeters(original, 'team', '2026-12-04').automatic, undefined);
  assert.equal(drawActivity(original, false, () => 0), original);
  assert.equal(drawActivity(empty, true, () => 0), empty);
  const answered = normalizeLocalMeters({ preference: 'traffic', day, meter: 'traffic', answers: { a: { choice: 1, text: '' } } }, 'team', day);
  assert.equal(drawActivity(answered, false, () => 0), answered);
});

test('activity answers gate the complete present lineup without changing stored moods', () => {
  const team = normalizeTeam({ roster: [
    { id: 'a', name: 'Alice', mood: 3 },
    { id: 'b', name: 'Bob', mood: null },
    { id: 'c', name: 'Charlie', present: false, mood: null },
  ], session: ['a', 'b', 'c'] });
  const saved = { preference: 'traffic', day: '2026-12-03', meter: 'traffic', answers: {
    a: { choice: 2, text: '' },
  } };
  const incomplete = normalizeLocalMeters(saved, 'team', saved.day);
  assert.equal(canStartSession(team, incomplete), false);
  assert.equal(canStartSession({ ...team, postponed: ['b'] }, incomplete), true);
  assert.equal(canStartSession({ ...team, postponed: ['a'] }, incomplete), false);
  const activity = normalizeLocalMeters({ ...saved, answers: { ...saved.answers, b: { choice: 0, text: '' } } }, 'team', saved.day);
  assert.equal(canStartSession(team, activity), true);
  assert.equal(canStartSession({ ...team, postponed: ['a', 'b'] }, activity), false);
  assert.equal(hasValidSession(team, activity), true);
  assert.deepEqual(team.session, ['a', 'b']);
  assert.equal(validateTeamInput(team).roster[0].mood, 3);
  assert.equal(canStartSession({ ...team, roster: [] }, activity), false);

  const now = new Date('2026-12-03T08:00:00Z');
  const people = team.roster.slice(0, 2).map(person => ({ ...person, mood: null, moodSlide: null, done: false, started: false, speakingSeconds: 0, budgetSeconds: 0, timeUp: false, attempts: 0, postponed: false }));
  const checkpoint: TimerCheckpoint = { version: 1, day: checkpointDay(now), context: checkpointContext(team), activity: activityContext(activity), session: team.session, postponed: [], roundId: null,
    timer: { people, activeId: 'a', previousId: null, remaining: 120, turnTotal: 120, running: false, turnStarted: false, focusMode: false, managing: false, ended: false, warned: false, deadline: 0 } };
  assert.ok(parseCheckpoint(JSON.stringify(checkpoint), team, now, activity));
  assert.equal(parseCheckpoint(JSON.stringify(checkpoint), team, now, incomplete), null);
  assert.equal(parseCheckpoint(JSON.stringify(checkpoint), team, now, { ...activity, meter: 'weather' }), null);
  const round = completedRound('round', people);
  assert.deepEqual(round.people.map(person => person.mood), [null, null]);
  assert.deepEqual(round.people.map(person => person.meterTitle), [null, null]);
});

test('a new original-meter session lets postponed people answer later', () => {
  const activity = normalizeLocalMeters({ preference: 'original' }, 'team', '2026-12-03');
  const team = normalizeTeam({ roster: [{ id: 'a', name: 'Alice', mood: 2 }, { id: 'b', name: 'Bob' }], postponed: ['b'] });
  assert.equal(canStartSession(team, activity), true);
  assert.equal(canStartSession({ ...team, postponed: [] }, activity), false);
  assert.equal(canStartSession(team, null), true);
  const answered = { ...team, roster: team.roster.map(person => person.id === 'b' ? { ...person, mood: 3 as const } : person) };
  assert.equal(canStartSession(answered, activity), true);
  assert.equal(canStartSession({ ...answered, postponed: ['a', 'b'] }, activity), false);
  assert.equal(canStartSession({ ...team, roster: team.roster.map(person => person.id === 'b' ? { ...person, present: false } : person) }, activity), true);
});
