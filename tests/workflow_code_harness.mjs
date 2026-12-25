import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'iss-now-position-monitor.json'), 'utf8')
);
const computeNode = workflow.nodes.find((item) => item.name === 'Compute ISS proximity');
assert.ok(computeNode, 'workflow must contain the Compute ISS proximity Code node');
const computeCode = computeNode.parameters.jsCode;
const sampleRows = JSON.parse(
  fs.readFileSync(path.join(root, 'examples', 'real-run.json'), 'utf8')
);
const sampleRow = sampleRows[0];

const defaultSettings = {
  observerLatitude: 51.5074,
  observerLongitude: -0.1278,
  overheadRadiusKm: 1000,
  alertCooldownMinutes: 30,
  maxSnapshotAgeSeconds: 900,
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};

function runCompute(input, staticData, settings = defaultSettings) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    assert.equal(name, 'Set monitor settings');
    return { first: () => ({ json: settings }) };
  };
  const fn = new Function('$input', '$getWorkflowStaticData', '$', computeCode);
  return fn($input, $getWorkflowStaticData, $).map((item) => item.json);
}

const nowSec = Math.floor(Date.now() / 1000);

// Settings validation rejects missing or out-of-range coordinates and limits.
const emptyState = {};
assert.throws(() => runCompute([], {}, { ...defaultSettings, observerLatitude: 91 }), /observerLatitude must be a number between -90 and 90/);
assert.throws(() => runCompute([], {}, { ...defaultSettings, observerLongitude: -181 }), /observerLongitude must be a number between -180 and 180/);
assert.throws(() => runCompute([], {}, { ...defaultSettings, observerLatitude: 'north' }), /observerLatitude must be a number/);
assert.throws(() => runCompute([], {}, { ...defaultSettings, observerLatitude: undefined }), /observerLatitude is required/);
assert.throws(() => runCompute([], {}, { ...defaultSettings, overheadRadiusKm: 0 }), /overheadRadiusKm must be a number between 1 and 20000/);
assert.throws(() => runCompute([], {}, { ...defaultSettings, alertCooldownMinutes: 0 }), /alertCooldownMinutes must be a number between 1 and 1440/);
assert.throws(() => runCompute([], {}, { ...defaultSettings, maxSnapshotAgeSeconds: 10 }), /maxSnapshotAgeSeconds must be a number between 30 and 86400/);

// A fresh snapshot near the observer produces distance, bearing, overhead and an alert.
const near = { ...sampleRow, timestamp: nowSec - 5, latitude: '51.6', longitude: '-0.1' };
const state = {};
let out = runCompute([near], state);
assert.equal(out.length, 1);
const first = out[0];
assert.equal(first.timestamp, nowSec - 5);
assert.ok(first.observed_at.endsWith('Z'));
assert.equal(first.latitude, 51.6);
assert.equal(first.longitude, -0.1);
assert.equal(first.message, 'success');
assert.equal(first.source, 'Open Notify ISS');
assert.equal(first.observer_latitude, 51.5074);
assert.equal(first.observer_longitude, -0.1278);
assert.ok(first.distance_km < 12, String(first.distance_km));
assert.ok(first.bearing_deg >= 340 || first.bearing_deg <= 20, String(first.bearing_deg));
assert.equal(first.overhead, true);
assert.equal(first.overhead_transition, 'entered');
assert.equal(first.alert_due, true);
assert.equal(first.speed_kmh, null);
assert.equal(first.heading_deg, null);
assert.equal(first.tracked_positions, 1);
assert.ok(first.alert_message.startsWith('ISS overhead alert: '));
assert.ok(first.alert_message.includes('Open Notify ISS'));
assert.ok(first.alert_message.includes('Position 51.6, -0.1'));
assert.ok(first.position_age_seconds >= 4 && first.position_age_seconds <= 30, String(first.position_age_seconds));
assert.equal(state.issPositionsSeen.last_timestamp, nowSec - 5);
assert.equal(state.issPositionsSeen.last_position.overhead, true);
assert.equal(state.issPositionsSeen.tracked_positions, 1);
assert.ok(state.issPositionsSeen.last_alert_at > 0);

// Same timestamp again is skipped and does not change state.
const before = JSON.stringify(state);
assert.deepEqual(runCompute([near], state), []);
assert.equal(JSON.stringify(state), before);

// A position 1.5 degrees east after 10 minutes yields speed and heading; inside radius after prior alert stays inside but cooldown blocks the alert.
const later = { ...sampleRow, timestamp: nowSec - 5 + 600, latitude: '51.6', longitude: '1.4' };
out = runCompute([later], state);
assert.equal(out.length, 1);
const second = out[0];
assert.equal(second.overhead_transition, 'inside');
assert.equal(second.overhead, true);
assert.equal(second.alert_due, false);
assert.equal(second.alert_message, '');
assert.ok(second.speed_kmh > 500 && second.speed_kmh < 1500, String(second.speed_kmh));
assert.ok(second.heading_deg >= 85 && second.heading_deg <= 95, String(second.heading_deg));
assert.equal(second.tracked_positions, 2);
assert.equal(state.issPositionsSeen.tracked_positions, 2);

// Moving far outside the radius marks the transition as left and does not alert.
const far = { ...sampleRow, timestamp: nowSec - 5 + 1200, latitude: '-33.9', longitude: '151.2' };
out = runCompute([far], state);
assert.equal(out.length, 1);
assert.equal(out[0].overhead, false);
assert.equal(out[0].overhead_transition, 'left');
assert.equal(out[0].alert_due, false);
assert.ok(out[0].distance_km > 15000, String(out[0].distance_km));
assert.ok(out[0].alert_message === '');

// Entering the radius again after the cooldown passes raises a new alert.
state.issPositionsSeen.last_alert_at = Date.now() - 31 * 60 * 1000;
const reentered = { ...sampleRow, timestamp: nowSec - 5 + 1800, latitude: '51.6', longitude: '-0.1' };
out = runCompute([reentered], state);
assert.equal(out.length, 1);
assert.equal(out[0].overhead_transition, 'entered');
assert.equal(out[0].alert_due, true);
assert.ok(out[0].alert_message.includes('ISS overhead alert'));

// A stale snapshot older than maxSnapshotAgeSeconds is skipped and leaves state untouched.
const staleState = {};
const stale = { ...sampleRow, timestamp: nowSec - 3600, latitude: '51.6', longitude: '-0.1' };
assert.deepEqual(runCompute([stale], staleState), []);
assert.equal(JSON.stringify(staleState), '{}');

// Invalid coordinates and missing timestamps are ignored.
const badRows = [
  { ...sampleRow, timestamp: nowSec - 5, latitude: 'not-a-number' },
  { ...sampleRow, timestamp: nowSec - 5, latitude: '95', longitude: '0' },
  { ...sampleRow, timestamp: nowSec - 5, latitude: '0', longitude: '200' },
  { ...sampleRow, timestamp: '', latitude: '0', longitude: '0' },
];
assert.deepEqual(runCompute(badRows, {}), []);

// Empty arrays, no_results markers, HTTP errors and error payloads produce no items.
assert.deepEqual(runCompute([[]], {}), []);
assert.deepEqual(runCompute([{ status: 'no_results' }], {}), []);
assert.deepEqual(runCompute([{ statusCode: 500, headers: {}, body: { error: { message: 'boom' } } }], {}), []);
assert.deepEqual(runCompute([{ statusCode: 400, headers: {}, body: 'bad request' }], {}), []);
assert.deepEqual(runCompute([{ error: { type: 'run-failed', message: 'Actor failed' } }], {}), []);
assert.deepEqual(runCompute([{ description: 'missing coordinates' }], {}), []);

// FullResponse wrappers, string bodies, items/data wrappers and single objects are accepted.
const wrappedState = {};
out = runCompute([{ statusCode: 201, headers: {}, body: [near] }], wrappedState);
assert.equal(out.length, 1);
out = runCompute([{ statusCode: 201, headers: {}, body: JSON.stringify([later]) }], wrappedState);
assert.equal(out.length, 1);
assert.equal(out[0].overhead_transition, 'inside');

const itemsState = {};
out = runCompute([{ items: [near] }], itemsState);
assert.equal(out.length, 1);
const singleState = {};
out = runCompute([near], singleState);
assert.equal(out.length, 1);

// Multiple rows in one response pick the newest valid timestamp.
const multiState = {};
const older = { ...sampleRow, timestamp: nowSec - 30, latitude: '10', longitude: '10' };
const newer = { ...sampleRow, timestamp: nowSec - 5, latitude: '20', longitude: '20' };
out = runCompute([[older, newer]], multiState);
assert.equal(out.length, 1);
assert.equal(out[0].timestamp, nowSec - 5);
assert.equal(out[0].latitude, 20);

// Geodesic sanity check at the equator: 1 degree of longitude is about 111.2 km due east.
const equatorSettings = { ...defaultSettings, observerLatitude: 0, observerLongitude: 0, overheadRadiusKm: 200 };
const equatorState = {};
out = runCompute([{ ...sampleRow, timestamp: nowSec - 5, latitude: '0', longitude: '1' }], equatorState, equatorSettings);
assert.equal(out.length, 1);
assert.ok(Math.abs(out[0].distance_km - 111.2) < 0.1, String(out[0].distance_km));
assert.ok(Math.abs(out[0].bearing_deg - 90) < 0.1, String(out[0].bearing_deg));
assert.equal(out[0].bearing_compass, 'E');
assert.equal(out[0].overhead, true);

console.log('workflow code harness: all checks passed');
