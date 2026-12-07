import assert from 'node:assert/strict';
import test from 'node:test';
import { normalizeTeam } from '../src/lib/team/team-storage.ts';
import { readPendingPostponements, writePendingPostponements } from '../src/lib/team/pending-postponements.ts';

test('pending reports restore only for the same day and attendance', () => {
  const values = new Map<string, string>();
  const sessionStorage = {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => values.set(key, value),
    removeItem: (key: string) => values.delete(key),
  };
  Object.defineProperty(globalThis, 'window', { configurable: true, value: { sessionStorage } });
  try {
    const team = normalizeTeam({ roster: [{ id: 'alice', name: 'Alice' }, { id: 'bob', name: 'Bob' }], postponed: ['bob'] });
    assert.equal(writePendingPostponements('same', team), true);
    assert.deepEqual(readPendingPostponements('same', team).postponed, ['bob']);
    const changed = { ...team, roster: team.roster.map(person => person.id === 'bob' ? { ...person, present: false } : person) };
    assert.deepEqual(readPendingPostponements('same', changed).postponed, []);
    const key = 'standup.postponed.tab.v1:same';
    const saved = JSON.parse(values.get(key)!);
    values.set(key, JSON.stringify({ ...saved, day: '2000-01-01' }));
    assert.deepEqual(readPendingPostponements('same', team).postponed, []);
    values.set(key, JSON.stringify({ ...saved, postponed: ['unknown'] }));
    assert.equal(readPendingPostponements('same', team).invalid, true);
  } finally {
    Reflect.deleteProperty(globalThis, 'window');
  }
});

test('unavailable storage keeps changes in memory and reports the failure', () => {
  Object.defineProperty(globalThis, 'window', { configurable: true, value: {
    get sessionStorage() { throw new Error('blocked'); },
  } });
  try {
    const team = normalizeTeam({ roster: [{ id: 'bob', name: 'Bob' }], postponed: ['bob'] });
    assert.equal(writePendingPostponements('blocked', team), false);
    assert.deepEqual(readPendingPostponements('blocked', team), { postponed: ['bob'], unavailable: true });
    assert.equal(writePendingPostponements('blocked', { ...team, postponed: [] }), false);
    assert.deepEqual(readPendingPostponements('blocked', team), { postponed: [], unavailable: true });
  } finally {
    Reflect.deleteProperty(globalThis, 'window');
  }
});
