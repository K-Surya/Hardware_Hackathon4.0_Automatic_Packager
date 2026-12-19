const $ = (id) => document.getElementById(id);
const activity = $('activity-list');
let imageUrl = null;

function addActivity(message, type = 'ok') {
  const empty = activity.querySelector('.empty-activity');
  if (empty) empty.remove();
  const row = document.createElement('div'); row.className = 'activity-item';
  const marker = document.createElement('span'); marker.className = `activity-marker ${type === 'error' ? 'error' : type === 'warn' ? 'warn' : ''}`;
  const copy = document.createElement('span'); copy.className = 'activity-copy'; copy.textContent = message;
  const time = document.createElement('span'); time.className = 'activity-time'; time.textContent = new Date().toLocaleTimeString();
  row.append(marker, copy, time); activity.prepend(row);
  while (activity.children.length > 12) activity.lastElementChild.remove();
}

function showImage(blob) {
  if (imageUrl) URL.revokeObjectURL(imageUrl);
  imageUrl = URL.createObjectURL(blob); $('preview-image').src = imageUrl; $('preview').classList.add('has-image');
  $('capture-time').textContent = new Date().toLocaleTimeString(); $('camera-status').textContent = 'Frame captured';
}

async function request(path, options = {}) {
  const response = await fetch(path, options);
  const contentType = response.headers.get('content-type') || '';
  const payload = contentType.includes('application/json') ? await response.json() : await response.text();
  if (!response.ok) throw new Error(typeof payload === 'object' ? (payload.detail || payload.reason || payload.error || JSON.stringify(payload)) : payload);
  return payload;
}

async function refresh() {
  try {
    const [system, packing] = await Promise.all([request('/api/status'), request('/api/packing')]);
    const controller = system.controller;
    $('connection-label').textContent = system.controller_reachable ? 'Controller connected' : 'Controller offline';
    $('live-label').textContent = system.controller_reachable ? 'SYSTEM ONLINE' : 'BACKEND ONLINE';
    $('controller-state').textContent = controller?.state || 'OFFLINE';
    $('stby-state').textContent = controller ? (controller.stby ? 'Motor driver armed' : 'Motor driver disarmed') : 'Controller unavailable';
    $('stby-dot').classList.toggle('off', !controller?.stby);
    $('accept-count').textContent = system.accept_count ?? '—'; $('reject-count').textContent = system.reject_count ?? '—';
    $('buffer-count').textContent = packing.buffered_results; $('buffer-capacity').textContent = ` / ${packing.buffer_capacity}`;
    $('buffer-fill').style.width = `${Math.min(100, packing.buffered_results / packing.buffer_capacity * 100)}%`;
    const pill = $('packing-pill'); pill.classList.toggle('running', packing.active); pill.innerHTML = `<span class="tiny-dot"></span> ${packing.active ? 'RUNNING' : 'STOPPED'}`;
    $('packing-start').disabled = packing.active; $('packing-stop').disabled = !packing.active;
    $('packing-message').textContent = packing.last_error || (packing.active ? 'Preparing next item' : 'Ready when you are');
    $('camera-status').textContent = packing.last_image_at ? 'Latest frame processed' : 'Camera standing by';
  } catch (error) {
    $('connection-label').textContent = 'Backend unavailable'; $('live-label').textContent = 'CONNECTION ERROR';
  }
}

async function command(direction) {
  const duration = Number($('duration').value);
  if (!Number.isInteger(duration) || duration < 1 || duration > 15000) { $('command-result').textContent = 'Enter a whole number from 1 to 15,000 ms.'; return; }
  const button = direction === 'forward' ? $('forward-button') : $('reverse-button'); button.disabled = true;
  const cmd = direction === 'forward' ? 'CON_FOR' : 'CON_REV'; $('command-result').textContent = `Sending ${cmd}…`;
  try {
    const result = await request(`/api/conveyor/${direction}`, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({duration_ms:duration})});
    $('command-result').textContent = `${result.action} accepted · ${result.duration_ms} ms`;
    addActivity(`${result.action} accepted for ${result.duration_ms} ms`); refresh();
  } catch (error) { $('command-result').textContent = `${cmd} failed: ${error.message}`; addActivity(`${cmd} failed: ${error.message}`, 'error'); }
  finally { button.disabled = false; }
}

$('packing-start').addEventListener('click', async () => {
  $('packing-start').disabled = true;
  try { await request('/api/packing/start', {method:'POST'}); addActivity('Packing loop started'); $('packing-message').textContent = 'Preparing first camera frame'; }
  catch (error) { addActivity(`Could not start packing: ${error.message}`, 'error'); }
  refresh();
});
$('packing-stop').addEventListener('click', async () => {
  try { await request('/api/packing/stop', {method:'POST'}); addActivity('Packing loop stopped', 'warn'); }
  catch (error) { addActivity(`Could not stop packing: ${error.message}`, 'error'); }
  refresh();
});
$('forward-button').addEventListener('click', () => command('forward'));
$('reverse-button').addEventListener('click', () => command('reverse'));
$('capture-button').addEventListener('click', async () => {
  $('capture-button').disabled = true; $('camera-status').textContent = 'Capturing…';
  try {
    const response = await fetch('/api/camera/capture', {method:'POST'});
    if (!response.ok) { const body = await response.json(); throw new Error(body.detail || 'capture_failed'); }
    const blob = await response.blob(); showImage(blob);
    addActivity('Camera frame captured');
  } catch (error) { $('camera-status').textContent = `Capture failed: ${error.message}`; addActivity(`Camera capture failed: ${error.message}`, 'error'); }
  finally { $('capture-button').disabled = false; }
});
$('refresh-button').addEventListener('click', refresh);
$('clear-activity').addEventListener('click', () => { activity.innerHTML = '<div class="empty-activity">Waiting for system activity…</div>'; });
function tick() { $('clock').textContent = new Date().toLocaleTimeString(); }
tick(); refresh(); setInterval(tick, 1000); setInterval(refresh, 2500);

try {
  const stream = new EventSource('/api/events/stream');
  for (const eventName of ['classification_buffered','classification_served','classification','camera_capture','command','packing_error','packing_empty_frame','bin_full']) {
    stream.addEventListener(eventName, event => {
      let data = {}; try { data = JSON.parse(event.data); } catch {}
      const messages = {
        classification_buffered: `Decision buffered: ${data.decision || 'ready'}`,
        classification_served: `IR request served from buffer: ${data.decision || 'decision'}`,
        classification: data.error ? `Classification failed: ${data.error}` : `Classified ${data.sku || data.category || 'item'} · ${data.decision}`,
        camera_capture: 'Camera frame captured for packing loop',
        command: `${data.action || 'Controller command'} sent${data.http_status ? ` · HTTP ${data.http_status}` : ''}`,
        packing_error: `Packing loop: ${data.error || 'error'}`,
        packing_empty_frame: 'No component in frame · skipped',
        bin_full: 'Bin full warning from controller'
      };
      addActivity(messages[eventName], eventName.includes('error') || (eventName === 'classification' && data.error) ? 'error' : eventName === 'bin_full' ? 'warn' : 'ok');
      if (eventName === 'camera_capture') fetch('/api/packing/preview').then(r => r.ok ? r.blob() : null).then(blob => { if (blob) showImage(blob); }).catch(() => {});
      if (eventName === 'classification_buffered' || eventName === 'classification_served') refresh();
    });
  }
} catch {}
