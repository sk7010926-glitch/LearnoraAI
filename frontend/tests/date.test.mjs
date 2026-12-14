import test from 'node:test';
import assert from 'node:assert/strict';
import { formatUploadDate, isoUploadDate } from '../src/ui/date.js';

test('Unix seconds display as the upload year', () => {
  const value = formatUploadDate(1765670400);
  assert.match(value, /2025/);
  assert.doesNotMatch(value, /1970/);
  assert.equal(isoUploadDate(1765670400), '2025-12-14T00:00:00.000Z');
});

test('invalid timestamps have a safe fallback', () => {
  assert.equal(formatUploadDate(-1), 'Date unavailable');
  assert.equal(formatUploadDate('1765670400'), 'Date unavailable');
  assert.equal(isoUploadDate(Number.MAX_SAFE_INTEGER), undefined);
});
