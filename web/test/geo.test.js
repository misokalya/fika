import test from 'node:test';
import assert from 'node:assert/strict';
import { decodePolyline, distanceMeters, summarizeTrace } from '../src/geo.js';

test('distanceMeters is zero for the same coordinate and uses metres', () => {
  assert.equal(distanceMeters(36.82, -3.38, 36.82, -3.38), 0);
  assert.ok(distanceMeters(36.82, -3.38, 36.821, -3.38) > 100);
});

test('decodePolyline returns longitude/latitude pairs', () => {
  const points = decodePolyline('_ibE_seK_seK_seK');
  assert.deepEqual(points, [[0.2, 0.1], [0.4, 0.3]]);
});

test('decodePolyline supports empty geometry', () => {
  assert.deepEqual(decodePolyline(''), []);
});

test('summarizeTrace reports samples, duration, distance and accuracy', () => {
  const summary = summarizeTrace([
    { longitude: 36.82, latitude: -3.38, accuracy_m: 12, captured_at: '2026-12-08T10:00:00Z' },
    { longitude: 36.821, latitude: -3.38, accuracy_m: 8, captured_at: '2026-12-08T10:00:10Z' },
  ]);
  assert.equal(summary.sample_count, 2);
  assert.equal(summary.duration_seconds, 10);
  assert.ok(summary.distance_m > 100);
  assert.equal(summary.min_accuracy_m, 8);
});
