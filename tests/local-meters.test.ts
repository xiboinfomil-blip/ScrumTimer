import assert from 'node:assert/strict';
import test from 'node:test';
import { chooseLocalMeter, describeLocalAnswer, localDay, localMeters, normalizeLocalMeters } from '../src/lib/mood/local-meters.ts';

test('daily selection is stable for a team and fixed choices remain fixed', () => {
  const first = chooseLocalMeter('random', 'team-a', '2026-12-03');
  assert.ok(localMeters.some(meter => meter.id === first));
  assert.equal(first, chooseLocalMeter('random', 'team-a', '2026-12-03'));
  assert.equal(chooseLocalMeter('traffic', 'team-a', '2026-12-03'), 'traffic');
  assert.equal(chooseLocalMeter('none', 'team-a', '2026-12-03'), null);
  assert.equal(localDay(new Date('2026-12-03T20:01:00Z')), '2026-12-04');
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
