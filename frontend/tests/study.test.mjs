import test from 'node:test';
import assert from 'node:assert/strict';
import { coverageLabel, rangeLabel, sourcePoint } from '../src/study/evidence.js';

const document = { id: 'synthetic', version: 1, kind: 'txt' };
const text = 'A😀B\n\nSecond source.';
const units = [
  { ordinal: 1, startCp: 0, endCp: 3, readable: true },
  { ordinal: 2, startCp: 5, endCp: 19, readable: true },
];
const point = { documentId: 'synthetic', version: 1, range: { ordinal: 1, startCp: 1, endCp: 2 }, excerpt: '😀' };

test('exact Unicode citation opens the correct unit', () => {
  assert.equal(sourcePoint(point, document, units, text)?.unit.ordinal, 1);
  assert.equal(sourcePoint({ ...point, excerpt: 'A' }, document, units, text), null);
  assert.equal(sourcePoint({ ...point, documentId: 'other' }, document, units, text), null);
  assert.equal(sourcePoint({ ...point, range: { ordinal: 1, startCp: 2, endCp: 6 } }, document, units, text), null);
});

test('coverage never claims completeness from a partial span', () => {
  const full = { partial: false, reviewed: units.map(({ ordinal, startCp, endCp }) => ({ ordinal, startCp, endCp })), omitted: [], unreadable: [] };
  assert.equal(coverageLabel(full, units), 'All readable text reviewed');
  assert.equal(coverageLabel({ ...full, reviewed: [full.reviewed[0]] }, units), 'Partial coverage');
  assert.equal(coverageLabel({ ...full, unreadable: [3] }, units), 'Partial coverage');
  assert.equal(rangeLabel(point.range, units, 'txt'), 'Paragraph 1, characters 2–2');
});
