import assert from 'node:assert/strict';
import test from 'node:test';
import { queryCache } from '../src/domain/query-cache';

test('shares a pending read and preserves it while the cache is full', async () => {
  const read = queryCache<number>(1);
  let complete!: (result: number) => void;
  const pending = read('edition-a', () => new Promise(resolve => { complete = resolve; }));
  assert.equal(read('edition-a', async () => 99), pending);
  assert.equal(read('edition-b', async () => 42), undefined);

  complete(7);
  assert.equal(await pending, 7);
  assert.equal(await read('edition-b', async () => 42), 42);
  assert.equal(await read('edition-a', async () => 8), 8);
});

test('evicts the least recently used result and retries failed reads', async () => {
  const read = queryCache<string>(2);
  const first = read('first', async () => 'first');
  const second = read('second', async () => 'second');
  await Promise.all([first, second]);
  assert.equal(read('first', async () => 'recomputed'), first);
  await read('third', async () => 'third');
  assert.notEqual(read('second', async () => 'recomputed'), second);

  const failure = read('failed', async () => { throw Error('timeout'); });
  await assert.rejects(failure!, /timeout/);
  assert.equal(await read('failed', async () => 'recovered'), 'recovered');
});
