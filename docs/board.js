// Talks to the board straight from the browser, over Bluetooth or USB (Web Serial).
// It answers the same requests as app/live_view.py, which replaces this file by app/server.js
// when the page runs on a computer. A change to one usually needs the same change in the other.
'use strict';
(() => {
const ANDROID = /Android/.test(navigator.userAgent);
const SETTINGS_FILE = 'recommended_settings.json', FIRMWARE = 'firmware_nano.hex';
const HELLO = '\nstream on\nshow\n';
const ALIVE = 30;       // seconds: the board switches its Bluetooth pin off after 2 minutes without a command
const SETTLE = 2;       // seconds: an HC-06 hides from phones, until switched off, if the link is closed at once
const REST = 5;         // seconds: an HC-06 often refuses a new connection just after the last one
const READING = /^X: (-?\d+) Y: (-?\d+) Z: (-?\d+)(?: A: (-?\d+))?$/;
const OLD = 'This board has an older program: press “Update the board” first';
const DETECT = {north_width: [10, 80], north_height: [5, 80], south_width: [10, 80], south_height: [5, 80],
  speed: [1, 25], smoothing: [1, 10], away: [0, 90], pause: [0, 10000], tilt: [0, 60], early: [0, 20]};
const PATTERN = {ms: [50, 3000], strength: [0, 100], count: [1, 5]};
const FORMAT = 'human-compass-settings';
const ROLL = 12, TURN = 20;   // seconds of rolling (after 1 s held still), and for a full turn

const wait = ms => new Promise(r => setTimeout(r, ms));
const now = () => performance.now() / 1000;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const rows = [];              // [n, seconds, x, y, z, event]
const state = {n: 0, status: 'disconnected', rec: null, recStart: 0, note: '', reply: [0, ''], want: false,
  front: null, side: null, patterns: null, curves: null, detect: null, arrow: null, shown: 0,
  calibrating: -100, update: false, progress: ''};
let link = null, port = null, session = 0, closed = -REST;

function add(x, y, z, event = '') {
  const row = [++state.n, Math.round(now() * 1000) / 1000, x, y, z, event];
  rows.push(row);
  if (rows.length > 3000) rows.shift();
  if (state.rec) state.rec.push(row);
}

// ---------------------------------------------------------------- the connection

class Link {
  constructor(port) {
    this.port = port;
    this.bytes = [];
    this.lost = false;
    this.opened = now();
    this.writing = Promise.resolve();
    this.pumping = this.pump();
  }

  async pump() {
    while (this.port.readable && !this.lost) {
      const reader = this.reader = this.port.readable.getReader();
      try {
        for (;;) {
          const {value, done} = await reader.read();
          if (done) { this.lost = true; break; }
          for (const b of value) this.bytes.push(b);
          if (this.wake) this.wake();
        }
      } catch (e) {
        // A framing error leaves a new stream to read from; a lost device does not
        if (!this.port.readable || e.name === 'NetworkError') this.lost = true;
      } finally {
        reader.releaseLock();
      }
    }
    this.lost = true;
    if (this.wake) this.wake();
  }

  // Waits for something to arrive, at most ms
  async arrival(ms) {
    if (this.lost) throw new Error('The link was lost');
    let timer;
    await new Promise(r => { this.wake = r; timer = setTimeout(r, ms); });
    clearTimeout(timer);
    this.wake = null;
  }

  // At least 1 byte and at most n, or nothing after a short silence
  async read(n) {
    if (!this.bytes.length) await this.arrival(50);
    return this.bytes.splice(0, n);
  }

  // A line of text, or null if none was completed within a second
  async line() {
    const end = now() + 1;
    for (;;) {
      const i = this.bytes.indexOf(10);
      if (i >= 0) return String.fromCharCode(...this.bytes.splice(0, i + 1)).trim();
      if (this.bytes.length > 500) this.bytes.length = 0;
      if (now() >= end) return null;
      await this.arrival((end - now()) * 1000);
    }
  }

  write(data) {
    const bytes = typeof data === 'string' ? new TextEncoder().encode(data) : Uint8Array.from(data);
    const job = this.writing.then(async () => {
      if (this.lost || !this.port.writable) throw new Error('Not connected');
      const w = this.port.writable.getWriter();
      try { await w.write(bytes); } finally { w.releaseLock(); }
    });
    this.writing = job.catch(() => {});
    return job;
  }

  async close() {
    if (!this.lost) await wait(Math.max(0, SETTLE - (now() - this.opened)) * 1000);
    this.lost = true;
    if (this.reader) await this.reader.cancel().catch(() => {});
    await this.pumping;
    await this.writing;
    await this.port.close().catch(() => {});
  }
}

// Asks the user for a device. Must be called straight from a click.
async function choose() {
  // On Android, Chrome only asks for its Bluetooth permission if the page wants nothing but
  // Bluetooth, and says so in both lists; otherwise the choice can be empty without a word.
  const spp = 0x1101;
  return navigator.serial.requestPort(ANDROID
    ? {allowedBluetoothServiceClassIds: [spp], filters: [{bluetoothServiceClassId: spp}]} : {});
}

async function connect(other) {
  if (!('serial' in navigator)) {
    return {error: isSecureContext ? 'This browser cannot connect to the compass. Use an up-to-date Chrome on Android, or Chrome or Edge on a computer.'
      : 'This page must be opened through https'};
  }
  if (other || !port) {
    try {
      port = await choose();
    } catch (e) {
      return {error: e.name === 'NotFoundError' ? 'No device was chosen. If the list was empty, see the help below.' : e.message};
    }
  }
  Object.assign(state, {note: '', front: null, side: null, patterns: null, curves: null, detect: null, arrow: null,
    want: true, status: 'connecting'});
  run(++session);
  return {ok: true};
}

let running = Promise.resolve();
function run(mine) {
  running = running.then(() => keepConnected(mine)).catch(e => { state.status = 'stopped: ' + e.message; state.want = false; });
}

async function keepConnected(mine) {
  let failures = 0;
  const current = () => state.want && session === mine;
  while (current()) {
    if (now() - closed < REST) { await wait(100); continue; }
    try {
      await port.open({baudRate: 9600});
    } catch (e) {
      failures++;
      if (current()) {
        state.status = failures < 3 ? 'no answer yet, trying again'
          : 'no answer. Switch the compass off for 5 seconds, then on, and keep it close. Still trying';
      }
      await wait(1500);
      continue;
    }
    failures = 0;
    const mineLink = link = new Link(port);
    let heard = now();
    if (current()) state.status = 'waiting for data';
    keepAwake();
    try {
      await mineLink.write(HELLO);
      while (current()) {
        if (state.update) { await update(mineLink); heard = now(); }
        if (now() - heard > ALIVE) { await mineLink.write('\n'); heard = now(); }
        await handle(mineLink);
      }
      await mineLink.write('\nstream off\n');
      add(null, null, null, 'disconnected');
    } catch (e) {
      add(null, null, null, 'link lost');
      state.update = false;
      if (current()) state.status = 'the link was lost, trying again';
    }
    link = null;
    await mineLink.close();
    closed = now();
  }
  if (!state.want) { state.status = 'disconnected'; keepAwake(); }
}

// The screen stays on while connected: Android stops the page when it goes off
let lamp = null;
async function keepAwake() {
  try {
    if (state.want && document.visibilityState === 'visible') lamp = await navigator.wakeLock.request('screen');
    else if (!state.want && lamp) { await lamp.release(); lamp = null; }
  } catch (e) { /* not supported, or the battery is low */ }
}

// ---------------------------------------------------------------- what the board says

async function handle(from) {
  const text = await from.line();
  if (text === null) {
    if (session && state.want) state.status = 'no data from the board';
    return from.write(HELLO);   // lost if the board was still starting
  }
  const m = READING.exec(text);
  if (m) {
    state.status = 'ok';
    add(+m[1], +m[2], +m[3]);
    state.arrow = m[4] === undefined ? null : +m[4];
  } else if (text === '# ok' || text === '# finish calibrating first') {
    state.reply = [state.reply[0] + 1, text.slice(2)];
  } else if (text.startsWith('# detect ') && text.split(/\s+/).length === 12) {
    const v = text.split(/\s+/).slice(2).map(Number);
    state.detect = Object.fromEntries(Object.keys(DETECT).map((k, i) => [k, v[i]]));
  } else if (text.startsWith('# curves ')) {
    const found = Object.fromEntries([...text.matchAll(/(north|south) (off|[0-9A-F]{32})(?= |$)/g)]
      .map(([, n, c]) => [n, c === 'off' ? null : c.match(/../g).map(h => parseInt(h, 16))]));
    if (Object.keys(found).length === 2) state.curves = found;
  } else if (text.startsWith('# ')) {
    if (text.startsWith('# commands')) state.reply = [state.reply[0] + 1, text.slice(2)];   // unknown command
    state.note = text.slice(2);
    const axes = /front (\S+) (\S+) (\S+), side (\S+) (\S+) (\S+)/.exec(text);
    const pulses = [...text.matchAll(/(north|south) (\d+) ms (\d+)% x(\d+)/g)];
    if (axes && pulses.length === 2) {
      const v = axes.slice(1).map(Number);
      state.front = v.slice(0, 3);
      state.side = v.slice(3);
      state.patterns = Object.fromEntries(pulses.map(([, n, ms, s, c]) => [n, {ms: +ms, strength: +s, count: +c}]));
      state.shown++;
    }
    if (text.startsWith('# calibrating')) state.calibrating = now();
    if (text.startsWith('# sensor ')) add(null, null, null, 'restarted');
  } else if (text.startsWith('BUZZ') || text === 'REINIT' || text === 'sensor error') {
    if (!text.startsWith('BUZZ')) state.status = 'sensor not answering';
    add(null, null, null, text);
  }
}

// Sends a command. False if there is no board.
async function tell(text) {
  try {
    if (!link) return false;
    await link.write(text + '\n');
    return true;
  } catch (e) {
    return false;
  }
}

async function until(check, seconds) {
  const end = now() + seconds;
  while (!check() && now() < end) await wait(20);
  return check();
}

// ---------------------------------------------------------------- direction of the box

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = a => a.map(x => x / Math.sqrt(dot(a, a)));
const mean = v => v.reduce((a, b) => a + b, 0) / v.length;
const spread = v => { const m = mean(v); return Math.sqrt(mean(v.map(x => (x - m) ** 2))); };
const columns = p => [0, 1, 2].map(i => p.map(r => r[i]));
const median = v => { const s = [...v].sort((a, b) => a - b), h = s.length >> 1; return s.length % 2 ? s[h] : (s[h - 1] + s[h]) / 2; };
const name = (i, v) => (v > 0 ? '+' : '-') + 'xyz'[i];
const vector = n => [...'xyz'].map(c => n[1].toLowerCase() === c ? (n[0] === '+' ? 1 : -1) : 0);
const thousandths = v => v.map(x => Math.round(1000 * x)).join(' ');

// Forward and up sensor axes. start: reading in the worn position, facing north.
// roll: readings while the box rolls around its forward axis, which keeps pointing north.
// The field along that axis stays constant and positive.
function axesFromRoll(start, roll) {
  const size = Math.sqrt(dot(start, start)), s = columns(roll).map(spread);
  const [front, second] = [0, 1, 2].sort((a, b) => s[a] - s[b]);
  if (s[second] < 0.2 * size) return {error: 'The box was not rolled far enough. Try a full turn.'};
  if (s[front] > 0.5 * s[second]) return {error: 'No axis stayed steady. Keep the same side pointing north while you roll the box.'};
  const along = mean(roll.map(r => r[front]));
  if (Math.abs(along) > 0.7 * size) return {error: 'The box seems to have turned flat, like a compass. Roll it sideways instead, still pointing north.'};
  if (Math.abs(along) < 0.22 * size) return {error: 'The box seems to have rolled around an east-west line. Point it north and try again.'};
  const [a, b] = [0, 1, 2].filter(i => i !== front), up = Math.abs(start[b]) > Math.abs(start[a]) ? b : a;
  return {front: name(front, along), up: name(up, -start[up])};
}

// Direction in which the points vary least (unit vector), their mean, and the spread
// along the directions of least and middle spread. Jacobi eigenvalue method.
function flattest(points) {
  const c = columns(points).map(mean), id = [0, 1, 2];
  const m = id.map(i => id.map(j => mean(points.map(p => (p[i] - c[i]) * (p[j] - c[j])))));
  const v = id.map(i => id.map(j => +(i === j)));
  for (let n = 0; n < 12; n++) {
    for (const [i, j] of [[0, 1], [0, 2], [1, 2]]) {
      if (Math.abs(m[i][j]) < 1e-9) continue;
      const a = Math.atan2(2 * m[i][j], m[j][j] - m[i][i]) / 2, co = Math.cos(a), si = Math.sin(a);
      for (const k of id) [m[k][i], m[k][j]] = [co * m[k][i] - si * m[k][j], si * m[k][i] + co * m[k][j]];
      for (const k of id) [m[i][k], m[j][k]] = [co * m[i][k] - si * m[j][k], si * m[i][k] + co * m[j][k]];
      for (const k of id) [v[k][i], v[k][j]] = [co * v[k][i] - si * v[k][j], si * v[k][i] + co * v[k][j]];
    }
  }
  const [low, middle] = [0, 1, 2].sort((a, b) => m[a][a] - m[b][b]);
  return [id.map(k => v[k][low]), c, Math.sqrt(Math.max(0, m[low][low])), Math.sqrt(Math.max(0, m[middle][middle]))];
}

// Exact forward and up directions, from readings during a full turn on the spot. Only the
// horizontal part of the field changes, so the steady direction is vertical; the field
// points down here (Europe), which tells up from down. front: roughly known forward direction.
function axesFromTurn(points, front) {
  const partial = {error: 'That was not a full turn. Turn all the way round, back to where you started.'};
  let [up, centre, wobble, swing] = flattest(points);
  const size = mean(points.map(p => Math.sqrt(dot(p, p))));
  if (swing < 0.15 * size) return partial;
  if (wobble > 0.45 * swing || Math.abs(dot(centre, up)) < 0.6 * size) {
    return {error: 'The box moved too much. Keep it still on your body while you turn on the spot.'};
  }
  if (dot(centre, up) > 0) up = up.map(x => -x);
  // every direction must have been faced: look for a gap seen from the middle of the circle
  const low = [0, 1, 2].reduce((a, b) => Math.abs(up[b]) < Math.abs(up[a]) ? b : a);
  const a = unit(cross(up, [0, 1, 2].map(i => +(i === low)))), b = cross(up, a);
  const u = points.map(p => dot(p, a)), w = points.map(p => dot(p, b));
  const middle = v => (Math.max(...v) + Math.min(...v)) / 2, cu = middle(u), cw = middle(w);
  const seen = u.map((x, i) => Math.atan2(w[i] - cw, x - cu)).sort((p, q) => p - q);
  const gaps = seen.map((p, i) => i ? p - seen[i - 1] : p + 2 * Math.PI - seen[seen.length - 1]);
  if (Math.max(...gaps) > Math.PI / 3) return partial;
  const lean = dot(front, up);
  if (Math.abs(lean) > 0.7) return {error: 'The forward axis turns out to be vertical. Do step 1 again.'};
  return {front: unit(front.map((f, i) => f - lean * up[i])), up};
}

// Works out the direction and sends it.
// north: call after 1 s held still facing north, then ROLL s of rolling the box.
// turn: call after TURN s of turning on the spot, wearing the box.
async function learn(step) {
  if (!link) return {error: 'Not connected'};
  if (now() - state.calibrating < 5) return {error: 'Finish the calibration first'};
  if (!state.front) return {error: 'The board has not sent its settings yet. Try again.'};
  const since = now() - (step === 'north' ? ROLL + 1 : TURN), points = [];
  let quiet = 0;
  for (const [, t, x, y, z, event] of rows) {
    if (t <= since - 4) continue;
    if (event.startsWith('BUZZ ') && state.patterns && step === 'turn') {
      const p = state.patterns[event.slice(5)];   // the motor disturbs the sensor
      quiet = t + p.count * (p.ms + 150) / 1000 + 0.2;
    }
    if (x !== null && t > Math.max(since, quiet)) points.push([t, x, y, z]);
  }
  const few = {error: 'Too few readings arrived. Check the connection and try again.'};
  if (points.length < 80) return few;
  const all = points.map(p => p.slice(1));
  if (step === 'north') {
    const still = columns(points.filter(p => p[0] < since + 1).map(p => p.slice(1)));
    if (still[0].length < 8) return few;
    if (Math.max(...still.map(spread)) > 200) return {error: 'The box was moving when it should be still. Try again.'};
    const r = axesFromRoll(still.map(median), all);
    return r.error ? r : sendAxes(`orient ${r.front} ${r.up}`, vector(r.front));
  }
  const r = axesFromTurn(all, state.front);
  return r.error ? r : sendAxes('axes ' + thousandths([...r.front, ...r.up]), r.front);
}

async function sendAxes(command, front) {
  const before = state.shown;
  state.note = '';
  if (!await tell(command)) return {error: 'Not connected'};
  await until(() => state.shown !== before || state.note.includes('commands'), 3);
  if (state.note.includes('commands')) return {error: OLD};
  if (state.shown === before || Math.max(...front.map((x, i) => Math.abs(x - state.front[i]))) > 0.02) {
    return {error: 'The board did not confirm. Try again.'};
  }
  return {ok: true};
}

// Direction typed by hand: the axes of the box nearest to forward and up, and how far the
// top of the box leans forward and to the right, in degrees.
async function setAxes(want) {
  const lean = [want.forward, want.right].map(v => v === '' ? NaN : +v);
  if (!lean.every(a => Math.abs(a) <= 45)) return {error: 'Leans must be between -45 and 45 degrees'};
  let front = vector(want.front), up = vector(want.up);
  if (dot(front, up)) return {error: 'Forward and up must be different axes'};
  const right = cross(front, up), [a, b] = lean.map(x => Math.tan(x * Math.PI / 180));
  up = unit(up.map((u, i) => u - a * front[i] - b * right[i]));
  const k = dot(front, up);
  front = unit(front.map((f, i) => f - k * up[i]));
  return sendAxes('axes ' + thousandths([...front, ...up]), front);
}

// ---------------------------------------------------------------- settings

const inside = (v, [low, high]) => Number.isInteger(v) && v >= low && v <= high;

async function setDetect(want) {
  const v = Object.fromEntries(Object.keys(DETECT).map(k => [k, want[k]]));
  if (!Object.keys(DETECT).every(k => inside(v[k], DETECT[k]))) return {error: 'One of the values is out of range'};
  if (!link) return {error: 'Not connected'};
  if (!state.detect) return {error: OLD};
  for (const k of ['north', 'south']) {   // the board does the same
    v[k + '_height'] = Math.max(v[k + '_height'], Math.ceil(v[k + '_width'] * 0.4 - 1e-6));
  }
  state.detect = {};
  if (!await tell('detect ' + Object.values(v).join(' '))) return {error: 'Not connected'};
  return await until(() => same(state.detect, v), 3) ? {ok: true} : {error: 'The board did not confirm. Try again.'};
}

const goodCurve = c => c === null || (Array.isArray(c) && c.length === 16 && c.every(v => inside(v, [0, 100])));

// Saves how one direction buzzes, and checks that the board has it
async function setPattern({which, ms, strength, count, curve}) {
  const basic = {ms, strength, count};
  if (!Object.keys(PATTERN).every(k => inside(basic[k], PATTERN[k])) || !goodCurve(curve)) {
    return {error: 'Length must be 50 to 3000 ms, strength 0 to 100 %, repeats 1 to 5'};
  }
  if (!link) return {error: 'Not connected'};
  if (curve && !state.curves) return {error: OLD};
  const commands = [`${which} ${ms} ${strength} ${count}`];
  if (curve) commands.push(`curve ${which} ` + curve.map(v => v.toString(16).padStart(2, '0')).join(''));
  for (const c of commands) {
    const before = state.shown;
    if (!await tell(c)) return {error: 'Not connected'};
    await until(() => state.shown !== before, 3);
  }
  // the curves come on the next line
  const saved = () => state.patterns && same(state.patterns[which], basic) && (!state.curves || same(state.curves[which], curve));
  return await until(saved, 1) ? {ok: true} : {error: 'The board did not confirm. Try again.'};
}

const stamp = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 19).replace('T', ' '); };

// What the board has now, in the format of recommended_settings.json
function exportSettings() {
  if (!link || !state.patterns || !state.front || !state.side) return {error: 'Not connected, or the board has not sent its settings yet'};
  if (!state.curves || !state.detect || !state.detect.speed) return {error: OLD};
  const vibration = {};
  for (const n of ['north', 'south']) vibration[n] = {...state.patterns[n], curve: state.curves[n]};
  return {format: FORMAT, version: 1, exported: stamp(), vibration, detection: state.detect,
    direction: {front: state.front, up: unit(cross(state.side, state.front)).map(v => Math.round(v * 1000) / 1000 + 0)}};
}

// Returns the settings found in a file, all checked. Throws the reason if one is wrong.
function checkSettings(want) {
  const group = (v, label) => {
    if (!v || typeof v !== 'object' || Array.isArray(v)) throw new Error(`“${label}” is missing or is not a group of values`);
    return v;
  };
  const whole = (g, limits, label) => Object.fromEntries(Object.entries(limits).map(([k, l]) => {
    if (!inside(g[k], l)) throw new Error(`${label}: “${k}” must be a whole number from ${l[0]} to ${l[1]}`);
    return [k, g[k]];
  }));
  if (!want || want.format !== FORMAT) throw new Error('This is not a compass settings file');
  if (want.version !== 1) throw new Error('This file was made by a newer version of this page');
  const found = {};
  if ('vibration' in want) {
    found.vibration = {};
    for (const n of ['north', 'south']) {
      const g = group(group(want.vibration, 'vibration')[n], n + ' vibration'), curve = g.curve ?? null;
      if (!goodCurve(curve)) throw new Error(`${n} vibration: “curve” must be null or 16 whole numbers from 0 to 100`);
      found.vibration[n] = {...whole(g, PATTERN, n + ' vibration'), curve};
    }
  }
  if ('detection' in want) found.detection = whole(group(want.detection, 'detection'), DETECT, 'detection');
  if ('direction' in want) {
    const g = group(want.direction, 'direction'), v = [g.front, g.up];
    if (!v.every(a => Array.isArray(a) && a.length === 3 && a.every(x => typeof x === 'number' && Math.abs(x) <= 2) && dot(a, a) > 0.25)) {
      throw new Error('direction: “front” and “up” must each be 3 numbers, about 1 long');
    }
    const [front, up] = v.map(unit);
    if (Math.abs(dot(front, up)) > 0.1) throw new Error('direction: “front” and “up” must be at a right angle');
    found.direction = {front, up};
  }
  if (!Object.keys(found).length) throw new Error('There are no settings in this file');
  return found;
}

async function recommended() {
  try {
    const r = await fetch(SETTINGS_FILE, {cache: 'no-store'});
    if (!r.ok) throw new Error('cannot be read');
    const want = await r.json();
    checkSettings(want);
    return want;
  } catch (e) {
    return {error: `${SETTINGS_FILE}: ${e.message}`};
  }
}

// Sends the settings of a file to the board. Nothing is sent if any of them is wrong.
async function loadSettings(want) {
  let found;
  try { found = checkSettings(want); } catch (e) { return {error: `${e.message}. Nothing was changed.`}; }
  if (!link) return {error: 'Not connected'};
  if (!state.curves || !state.detect) return {error: OLD};
  const steps = Object.entries(found.vibration || {}).map(([n, p]) => [n + ' vibration', () => setPattern({which: n, ...p})]);
  if (found.detection) steps.push(['when to buzz', () => setDetect(found.detection)]);
  if (found.direction) {
    const {front, up} = found.direction;
    steps.push(['direction', () => sendAxes('axes ' + thousandths([...front, ...up]), front)]);
  }
  const saved = [];
  for (const [label, action] of steps) {
    const a = await action();
    if (a.error) return {error: `Stopped at ${label}: ${a.error} Already saved: ${saved.join(', ') || 'nothing'}.`};
    saved.push(label);
  }
  return {ok: true, saved};
}

// ---------------------------------------------------------------- recording

function summarise(rec) {
  const p = rec.filter(r => r[2] !== null), events = rec.filter(r => r[5]).map(r => r[5].split(' ')[0]);
  const buzz = events.filter(e => e === 'BUZZ').length;
  const out = {samples: p.length, buzz, problems: events.length - buzz};
  if (!p.length) return out;
  out.seconds = Math.round((rec[rec.length - 1][1] - rec[0][1]) * 10) / 10;
  const lim = [2, 3, 4].map(i => p.reduce(([a, b], r) => [Math.min(a, r[i]), Math.max(b, r[i])], [Infinity, -Infinity]));
  out.range = {X: lim[0], Y: lim[1], Z: lim[2]};
  out.turns = 0;
  // turning is only meaningful if the circle is much larger than the noise
  if (Math.min(lim[0][1] - lim[0][0], lim[1][1] - lim[1][0]) > 100) {
    const a = p.map(r => Math.atan2(r[3] - (lim[1][0] + lim[1][1]) / 2, r[2] - (lim[0][0] + lim[0][1]) / 2)), full = 2 * Math.PI;
    let turn = 0;
    for (let i = 1; i < a.length; i++) turn += ((a[i] - a[i - 1] + Math.PI) % full + full) % full - Math.PI;
    out.turns = Math.round(Math.abs(turn) / full * 10) / 10;
  }
  return out;
}

function stopRecording() {
  const rec = state.rec;
  state.rec = null;
  if (!rec || !rec.length) return {error: 'Nothing was recorded'};
  const d = stamp().replace(/[^0-9]/g, ''), file = `rec_${d.slice(0, 8)}_${d.slice(8)}.csv`;
  const lines = rec.map(r => [(r[1] - rec[0][1]).toFixed(3), ...r.slice(2).map(v => v ?? '')].join(','));
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['seconds,x,y,z,event\n' + lines.join('\n') + '\n'], {type: 'text/csv'}));
  a.download = file;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  return {file, ...summarise(rec)};
}

// ---------------------------------------------------------------- new program (see bootloader/)

const PAGE = 128, LIMIT = 0x7800;   // the bootloader starts at LIMIT
class Garbled extends Error {}

function readHex(text) {
  const image = [];
  for (const line of text.split(/\r?\n/)) {
    if (!line.trim()) continue;
    const r = (line.trim().slice(1).match(/../g) || []).map(h => parseInt(h, 16));
    if (line[0] !== ':' || r.length !== r[0] + 5 || r.reduce((a, b) => a + b, 0) & 255 || r[3] > 1) throw new Error('This program file is damaged');
    if (r[3] === 1) break;
    const start = r[1] << 8 | r[2];
    if (start + r[0] > LIMIT) throw new Error('This program is too large');
    while (image.length < start + r[0]) image.push(255);
    for (let i = 0; i < r[0]; i++) image[start + i] = r[4 + i];
  }
  if (!image.length) throw new Error('This program file is empty');
  while (image.length % PAGE) image.push(255);
  return image;
}

function crc32(bytes) {
  let c = ~0;
  for (const b of bytes) {
    c ^= b;
    for (let k = 0; k < 8; k++) c = c >>> 1 ^ (c & 1 ? 0xEDB88320 : 0);
  }
  return ~c >>> 0;
}

class Updater {
  constructor(link, progress) { this.link = link; this.progress = progress; }

  async read(n, patience = 2) {
    const data = [];
    let last = now();
    while (data.length < n) {
      const got = await this.link.read(n - data.length);
      if (got.length) { data.push(...got); last = now(); } else if (now() - last > patience) throw new Garbled();
    }
    return data;
  }

  async drain(quiet) {
    let last = now();
    while (now() - last < quiet) if ((await this.link.read(200)).length) last = now();
  }

  // The bootloader measures the speed on "0": send it alone, then wait
  async sync(patience) {
    const end = now() + patience;
    while (now() < end) {
      await this.link.write('0 ');
      try {
        if (same(await this.read(2, 0.4), [0x14, 0x10])) return;
      } catch (e) {
        if (e instanceof Garbled) continue;
        throw e;
      }
      await this.drain(0.3);
    }
    throw new Error('The bootloader does not answer');
  }

  async ask(command, n = 0) {
    await this.link.write([...command, 0x20]);
    const reply = await this.read(n + 2);
    if (reply[0] !== 0x14 || reply[n + 1] !== 0x10) throw new Garbled();
    return reply.slice(1, -1);
  }

  async differing(pages) {
    await this.ask([0x55, 0, 0]);
    const sums = await this.ask([0x43, pages.length], 4 * pages.length);
    return pages.map((p, i) => i).filter(i => {
      const c = crc32(pages[i]);
      return [0, 8, 16, 24].some((s, k) => sums[4 * i + k] !== (c >>> s & 255));
    });
  }

  // Returns the number of pages that were sent
  async run(image, patience = 12) {
    const pages = [];
    for (let i = 0; i < image.length; i += PAGE) pages.push(image.slice(i, i + PAGE));
    let sent = 0, failures = 0;
    await this.sync(patience);
    for (;;) {
      try {
        if (!same(await this.ask([0x75], 3), [0x1E, 0x95, 0x0F])) throw new Garbled();
        const todo = await this.differing(pages);
        if (!todo.length) break;
        for (const [k, i] of todo.entries()) {
          this.progress(k, todo.length);
          const word = i * PAGE / 2;
          await this.ask([0x55, word & 255, word >> 8]);
          await this.ask([0x64, 0, 0x80, 0x46, ...pages[i]]);
          sent++;
        }
        this.progress(todo.length, todo.length);
      } catch (e) {
        if (!(e instanceof Garbled)) throw e;
        if (++failures > 20) throw new Error('Too many transmission errors');
        await this.drain(0.5);
        await this.sync(patience);
      }
    }
    // everything is verified: the bootloader restores page 0 and starts the program
    try {
      await this.ask([0x51]);
    } catch (e) {
      if (!(e instanceof Garbled)) throw e;   // the reply may be lost; the page sees whether the program answers
    }
    return sent;
  }
}

// The board may be running, or waiting after an interrupted update
async function update(to) {
  state.status = 'updating the board';
  state.progress = 'Asking the board to get ready…';
  try {
    const file = await fetch(FIRMWARE, {cache: 'no-store'}).catch(() => null);
    if (!file || !file.ok) throw new Error('The new program could not be downloaded');
    const image = readHex(await file.text());
    await to.write('\nupdate\n');
    let heard = '';
    const end = now() + 3;
    while (!heard.includes('ready for update') && now() < end) {
      heard += String.fromCharCode(...await to.read(200));
      if (heard.includes('only be updated over USB') || heard.includes('# commands')) {
        throw new Error('The board does not have the new bootloader or program yet');
      }
    }
    const sent = await new Updater(to, (done, total) => {
      state.progress = `Updating, do not switch off and stay close: ${Math.floor(100 * done / total)}%`;
    }).run(image);
    state.progress = sent ? `✓ Updated: ${sent} of ${image.length / PAGE} blocks had to be sent` : '✓ Already up to date';
    await wait(1500);   // the program starts
    await to.write(HELLO);
  } catch (e) {
    if (to.lost) {
      state.progress = '⚠ The link was lost. Once reconnected, press the button again.';
      throw e;
    }
    state.progress = `⚠ Update failed: ${e.message}. Press the button to try again.`;
  } finally {
    state.update = false;
  }
}

// ---------------------------------------------------------------- requests of the page

const reads = {
  '/data': query => ({rows: rows.filter(r => r[0] > +query.get('since')), status: state.status, recording: !!state.rec,
    elapsed: state.rec ? now() - state.recStart : 0, note: state.note, reply: state.reply, port: '', want: state.want,
    front: state.front, side: state.side, calibrating: now() - state.calibrating < 5, detect: state.detect,
    arrow: state.arrow, patterns: state.patterns, curves: state.curves, updating: state.update, progress: state.progress}),
  '/settings': exportSettings,
  '/recommended': recommended,
};
const actions = {
  '/connect': body => connect(body === 'other'),
  '/disconnect': () => { state.want = false; session++; state.status = 'disconnecting'; return {ok: true}; },
  '/command': async body => await tell(body.slice(0, 62).replace(/[^ -~]/g, ' ')) ? {ok: true} : {error: 'Not connected'},
  '/pattern': body => setPattern(JSON.parse(body)),
  '/detect': body => setDetect(JSON.parse(body)),
  '/axes': body => setAxes(JSON.parse(body)),
  '/settings': body => loadSettings(JSON.parse(body)),
  '/learn': learn,
  '/start': () => { if (!state.rec) { state.rec = []; state.recStart = now(); } return {ok: true}; },
  '/stop': stopRecording,
  '/update': () => {
    if (!link) return {error: 'Not connected'};
    state.update = true;
    state.progress = 'Asking the board to get ready…';
    return {ok: true};
  },
};

// Without a body: a question. With one: something to do.
window.api = async (path, body) => {
  if (body === undefined) {
    const u = new URL(path, 'http://page');
    return reads[u.pathname](u.searchParams);
  }
  return state.update ? {error: 'The board is being updated'} : actions[path](body);
};
window.DIRECT = true;           // no program on the computer: the browser has its own list of devices
window.STOPPED = 'Something went wrong. Reload the page';

document.addEventListener('visibilitychange', keepAwake);
// After a reload, the device allowed earlier is used again
if ('serial' in navigator) navigator.serial.getPorts().then(p => { if (!port && p.length === 1) port = p[0]; }).catch(() => {});
window.boardParts = {axesFromRoll, axesFromTurn, checkSettings, readHex, crc32, Updater, summarise};   // for tests
})();
