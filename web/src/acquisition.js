import './styles.css';
import { distanceMeters, summarizeTrace } from './geo.js';

const $ = (selector) => document.querySelector(selector);
const API_BASE_KEY = 'fika-api-base-url';
const MAP_STYLE = import.meta.env.VITE_MAP_STYLE_URL || 'https://tiles.openfreemap.org/styles/liberty';
const MAP_ATTRIBUTION = import.meta.env.VITE_MAP_ATTRIBUTION || 'OpenFreeMap © OpenMapTiles Data from OpenStreetMap';
const apiBase = () => (localStorage.getItem(API_BASE_KEY) || window.location.origin).replace(/\/$/, '');
const status = $('#status');
let map;
let points = [];
let pointMarkers = [];
let gpsWatchId = null;
let gpsSamples = [];
let lastDraftId = null;

function showStatus(message = '', kind = '') { status.textContent = message; status.className = `status ${kind}`; }
function renderPoints() {
  $('#coordinate-count').textContent = `${points.length} point${points.length === 1 ? '' : 's'}`;
  $('#coordinates').textContent = points.length ? points.map(([longitude, latitude]) => `[${longitude.toFixed(6)}, ${latitude.toFixed(6)}]`).join(' ') : 'Click the map';
  pointMarkers.forEach((marker) => marker.remove());
  pointMarkers = points.map((point, index) => new maplibregl.Marker({ color: index === 0 ? '#d46b3c' : '#183f3a' }).setLngLat(point).setPopup(new maplibregl.Popup().setText(`Capture ${index + 1}`)).addTo(map));
  const geometry = { type: 'Feature', geometry: { type: 'LineString', coordinates: points }, properties: {} };
  const apply = () => { if (map.getLayer('capture-line')) map.removeLayer('capture-line'); if (map.getSource('capture-line')) map.removeSource('capture-line'); if (points.length > 1) { map.addSource('capture-line', { type: 'geojson', data: geometry }); map.addLayer({ id: 'capture-line', type: 'line', source: 'capture-line', paint: { 'line-color': '#d46b3c', 'line-width': 4 } }); } };
  if (map.isStyleLoaded()) apply(); else map.once('load', apply);
}
function recordGpsPosition(position) { const point = [position.coords.longitude, position.coords.latitude]; const sample = { longitude: point[0], latitude: point[1], accuracy_m: position.coords.accuracy, captured_at: new Date(position.timestamp).toISOString() }; const last = gpsSamples[gpsSamples.length - 1]; if (last && distanceMeters(last.longitude, last.latitude, point[0], point[1]) < 5 && Date.parse(sample.captured_at) - Date.parse(last.captured_at) < 5000) return; gpsSamples.push(sample); if ($('#entity-type').value === 'stop') points = [point]; else if (!last || distanceMeters(last.longitude, last.latitude, point[0], point[1]) >= 5) points.push(point); renderPoints(); const summary = summarizeTrace(gpsSamples); $('#gps-status').textContent = `GPS recording: ${summary.sample_count} samples, ${summary.distance_m} m over ${summary.duration_seconds} s; latest accuracy ${Math.round(position.coords.accuracy)} m.`; }
function stopGps() { if (gpsWatchId !== null) navigator.geolocation.clearWatch(gpsWatchId); gpsWatchId = null; $('#start-gps').disabled = false; $('#stop-gps').disabled = true; }
function startGps() { if (!navigator.geolocation) return showStatus('GPS is not supported by this browser. Use map capture instead.', 'error'); if (gpsWatchId !== null) return; $('#start-gps').disabled = true; $('#stop-gps').disabled = false; $('#gps-status').textContent = 'Requesting GPS permission...'; gpsWatchId = navigator.geolocation.watchPosition(recordGpsPosition, (error) => { stopGps(); $('#gps-status').textContent = `GPS unavailable: ${error.message} Map capture remains available.`; showStatus('GPS could not be recorded. You can continue with map capture.', 'error'); }, { enableHighAccuracy: true, maximumAge: 5000, timeout: 15000 }); }
function parsePayload(value, label) { try { const parsed = JSON.parse(value || '{}'); if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object') throw new Error(); return parsed; } catch { throw new Error(`${label} must be a JSON object.`); } }
function escapeHtml(value) { return String(value).replace(/[&<>'"]/g, (character) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[character])); }
function buildPayload() {
  const type = $('#entity-type').value;
  if (type === 'stop') { if (points.length !== 1) throw new Error('A stop candidate needs exactly one map point.'); if (!$('#stop-name').value.trim()) throw new Error('Enter a stop name.'); return { name: $('#stop-name').value.trim(), stop_type: $('#stop-type').value.trim() || 'informal', longitude: points[0][0], latitude: points[0][1] }; }
  if (type === 'route') { if (points.length < 2) throw new Error('A route candidate needs at least two map points.'); return { ...parsePayload($('#route-payload').value, 'Route payload'), path: points }; }
  return parsePayload($('#transfer-payload').value, 'Transfer payload');
}
function updateFields() { const type = $('#entity-type').value; $('#stop-fields').hidden = type !== 'stop'; $('#route-fields').hidden = type !== 'route'; $('#transfer-fields').hidden = type !== 'transfer'; points = []; gpsSamples = []; renderPoints(); }
function focusSubmission(submission) { const payload = submission.payload || {}; const first = payload.path?.[0] || (Number.isFinite(payload.longitude) && Number.isFinite(payload.latitude) ? [payload.longitude, payload.latitude] : null); if (first) map.flyTo({ center: first, zoom: 14 }); }
function renderReviewQueue(submissions) { const list = $('#review-list'); if (!submissions.length) { list.innerHTML = '<p class="empty-review">No pending submissions.</p>'; return; } list.innerHTML = submissions.map((submission) => `<article class="review-card" data-submission-id="${submission.id}"><div class="review-card-head"><strong>#${submission.id} ${escapeHtml(submission.entity_type)}</strong><span>${escapeHtml(submission.status)}</span></div><p>Source: ${escapeHtml(submission.source_type)}${submission.source_reference ? ` - ${escapeHtml(submission.source_reference)}` : ''}</p><p>GPS accuracy: ${submission.payload?.gps_accuracy_m == null ? 'not recorded' : `${Math.round(submission.payload.gps_accuracy_m)} m`}</p><textarea class="review-payload" rows="5">${escapeHtml(JSON.stringify(submission.payload, null, 2))}</textarea><div class="review-actions"><button type="button" data-correction="${submission.id}" class="quiet-button">Save correction</button><button type="button" data-review="${submission.id}" data-decision="verified" class="quiet-button">Verify</button><button type="button" data-review="${submission.id}" data-decision="rejected" class="quiet-button">Reject</button><button type="button" data-publish="${submission.id}" class="primary-button">Publish</button></div></article>`).join(''); list.querySelectorAll('.review-card').forEach((card) => { const submission = submissions.find((item) => item.id === Number(card.dataset.submissionId)); card.addEventListener('click', () => focusSubmission(submission)); }); list.querySelectorAll('[data-review]').forEach((button) => button.addEventListener('click', async (event) => { event.stopPropagation(); await reviewSubmission(Number(button.dataset.review), button.dataset.decision); })); list.querySelectorAll('[data-correction]').forEach((button) => button.addEventListener('click', async (event) => { event.stopPropagation(); const card = button.closest('.review-card'); try { const payload = JSON.parse(card.querySelector('.review-payload').value); await acquisitionRequest(`/api/v1/acquisition/submissions/${button.dataset.correction}`, 'PATCH', { payload, notes: 'Reviewer correction.' }); await loadReviewQueue(); } catch (error) { showStatus(error.message, 'error'); } })); list.querySelectorAll('[data-publish]').forEach((button) => button.addEventListener('click', async (event) => { event.stopPropagation(); try { await acquisitionRequest(`/api/v1/acquisition/submissions/${button.dataset.publish}/publish`, 'POST'); await loadReviewQueue(); } catch (error) { showStatus(error.message, 'error'); } })); }
async function acquisitionRequest(path, method = 'GET', body) { const base = $('#api-base').value.trim().replace(/\/$/, ''); const response = await fetch(`${base}${path}`, { method, headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), Authorization: `Bearer ${$('#token').value.trim()}` }, ...(body ? { body: JSON.stringify(body) } : {}) }); const result = await response.json(); if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'The reviewer request failed.'); return result; }
async function reviewSubmission(id, decision) { try { await acquisitionRequest(`/api/v1/acquisition/submissions/${id}/review`, 'POST', { decision, notes: `Reviewer decision: ${decision}.` }); await loadReviewQueue(); } catch (error) { showStatus(error.message, 'error'); } }
async function loadReviewQueue() { try { const submissions = await acquisitionRequest('/api/v1/acquisition/submissions?status=pending'); renderReviewQueue(submissions); showStatus(`${submissions.length} pending submission${submissions.length === 1 ? '' : 's'} loaded.`, 'success'); } catch (error) { showStatus(error.message, 'error'); } }

$('#api-base').value = apiBase();
map = new maplibregl.Map({ container: 'collector-map', style: MAP_STYLE, center: [36.8219, -3.3869], zoom: 13 });
map.addControl(new maplibregl.NavigationControl(), 'top-right');
map.addControl(new maplibregl.AttributionControl({ customAttribution: MAP_ATTRIBUTION, compact: true }));
map.on('error', (event) => { const detail = event?.error?.message ? ` ${event.error.message}` : ''; showStatus(`Basemap tiles could not be loaded.${detail} Check the configured map provider.`, 'error'); });
map.on('click', (event) => { points.push([event.lngLat.lng, event.lngLat.lat]); renderPoints(); });
$('#entity-type').addEventListener('change', updateFields);
$('#start-gps').addEventListener('click', startGps);
$('#stop-gps').addEventListener('click', stopGps);
$('#clear-points').addEventListener('click', () => { points = []; gpsSamples = []; renderPoints(); $('#gps-status').textContent = 'Map capture is active. GPS recording is optional.'; });
$('#load-submissions').addEventListener('click', loadReviewQueue);
async function createCandidate(statusValue) {
  try {
    const base = $('#api-base').value.trim().replace(/\/$/, '');
    const payload = buildPayload();
    const traceSummary = summarizeTrace(gpsSamples);
    const response = await fetch(`${base}/api/v1/acquisition/submissions`, { method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${$('#token').value.trim()}` }, body: JSON.stringify({ entity_type: $('#entity-type').value, status: statusValue, payload: { ...payload, gps_trace: gpsSamples, gps_summary: traceSummary, gps_accuracy_m: traceSummary.min_accuracy_m }, source_type: $('#source-type').value.trim(), source_reference: $('#source-reference').value.trim() || null, captured_at: gpsSamples[0]?.captured_at || null, notes: $('#notes').value.trim() || null }) });
    const body = await response.json();
    if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'The submission could not be created.');
    localStorage.setItem(API_BASE_KEY, base); stopGps(); lastDraftId = statusValue === 'draft' ? body.id : null; $('#submit-draft').hidden = !lastDraftId; showStatus(`Candidate ${body.id} saved as ${body.status}.`, 'success');
  } catch (error) { showStatus(error.message, 'error'); }
}
$('#acquisition-form').addEventListener('submit', (event) => { event.preventDefault(); createCandidate('pending'); });
$('#save-draft').addEventListener('click', () => createCandidate('draft'));
$('#submit-draft').addEventListener('click', async () => { if (!lastDraftId) return; try { const body = await acquisitionRequest(`/api/v1/acquisition/submissions/${lastDraftId}/submit`, 'POST'); lastDraftId = null; $('#submit-draft').hidden = true; showStatus(`Candidate ${body.id} submitted as ${body.status}.`, 'success'); } catch (error) { showStatus(error.message, 'error'); } });
