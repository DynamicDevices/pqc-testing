// SPDX-License-Identifier: MIT. Assisted-by: Briar. Synthetic UI; never opens USB.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {ClientConsole, encodeSetup} from '../site/cheerlightsq-setup.js';

class Element {
  constructor(tag = '') { this.tag = tag; this.children = []; this.dataset = {}; this.listeners = {}; this.textContent = ''; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  addEventListener(name, callback) { this.listeners[name] = callback; }
  setAttribute(name, value) { this[name] = value; }
  before(element) { this.previous = element; }
}
const source = fs.readFileSync(new URL('../site/flasher.js', import.meta.url), 'utf8')
  .replace("import {program, inspectionLinks} from './installer.js';", '')
  .replace("import {ClientConsole, encodeSetup} from './cheerlightsq-setup.js';", '')
  .replace('import.meta.url', "'https://example.invalid/flasher.js'");
async function fixture(program, requestPort = () => Promise.resolve({}), clientPage = false, chip = 'esp32', hasSerialState = true) {
  const ids = ['firmware-refresh', 'firmware-state', 'firmware-matrix', 'firmware-log', 'serial-start', 'serial-stop', 'serial-state'];
  if (clientPage) ids.push('wifi-setup', 'wifi-fields', 'wifi-ssid', 'wifi-password', 'wifi-state');
  const elements = Object.fromEntries(ids.map(id => [id, new Element()]));
  elements['serial-state'].id = 'serial-state';
  if (!hasSerialState) delete elements['serial-state'];
  const targets = ['esp32-baseline', 'esp32-mldsa44'].map(id => ({id, label: id, channel: 'esp32', chip}));
  if (clientPage) {
    elements['firmware-matrix'].dataset.channel = 'cheerlightsq';
    elements['wifi-fields'].disabled = true;
    targets.push({id: 'esp32-cheerlightsq', label: 'client', channel: 'cheerlightsq', profile: 'cheerlightsq', chip});
  }
  const requests = [], timers = new Map();
  const context = vm.createContext({document: {
    getElementById: id => elements[id], createElement: tag => new Element(tag),
    querySelectorAll: () => elements['firmware-matrix'].children.flatMap(row => row.children.filter(e => e.tag === 'button'))
  }, window: {isSecureContext: true}, navigator: {serial: {requestPort}}, URL, AbortSignal,
  inspectionLinks: () => [], program, ClientConsole, encodeSetup, TextEncoder, TextDecoder,
  setTimeout: fn => { const id = {}; timers.set(id, fn); return id; },
  clearTimeout: id => timers.delete(id),
  fetch: async url => { requests.push(String(url)); return {ok: true, json: async () => ({schema: 1, repository: 'DynamicDevices/pqc-testing',
    targets, builds: targets.map(t => ({...t, available: true, source_head: 'a'.repeat(40), run_id: 7}))})}; }});
  // Await initial asynchronous refresh without a timer or external I/O.
  await vm.runInContext(source.replace(/refresh\(\);\s*$/, 'refresh();'), context);
  return {elements, rows: elements['firmware-matrix'].children, requests, timers};
}

test('CheerLightsQ UI sends setup only after readiness over USB and clears fields without network/log disclosure', async () => {
  let deliver, wireBuffer;
  let markRead;
  const firstRead = new Promise(resolve => { markRead = resolve; });
  const writes = [], calls = [];
  const reader = {read: () => new Promise(resolve => { deliver = resolve; markRead(); }),
    cancel: async () => deliver({done: true}), releaseLock: () => calls.push('release-reader')};
  const port = {open: async options => { assert.equal(options.baudRate, 115200); calls.push('open'); },
    readable: {getReader: () => reader}, writable: {getWriter: () => ({
      write: async bytes => { wireBuffer = bytes; writes.push(new Uint8Array(bytes)); },
      releaseLock: () => calls.push('release-writer')})}, close: async () => calls.push('close')};
  const f = await fixture(async () => { throw Error('No programming expected'); }, async () => port, true);
  assert.equal(f.rows.length, 1);
  assert.equal(f.rows[0].children[0].textContent, 'client');
  const fields = f.elements['wifi-fields'];
  assert.equal(fields.disabled, true);
  const consoleSession = f.elements['serial-start'].listeners.click();
  await Promise.race([firstRead, consoleSession.then(() => { throw Error(f.elements['firmware-log'].textContent); })]);
  assert.equal(fields.disabled, true);
  assert.match(f.elements['serial-state'].textContent, /Waiting for CQ_SETUP_READY/);
  assert.equal(f.timers.size, 1);
  async function feed(text) {
    const nextRead = new Promise(resolve => { markRead = resolve; });
    deliver({value: new TextEncoder().encode(text), done: false});
    await nextRead;
  }
  await feed('CQ_SETUP_READY protocol=1 persistence=ram baud=115200\n');
  assert.equal(fields.disabled, false);
  assert.equal(f.timers.size, 0);
  assert.match(f.elements['serial-state'].textContent, /firmware is running/);
  f.elements['wifi-ssid'].value = 'synthetic-network';
  f.elements['wifi-password'].value = 'synthetic-password';
  const requestCount = f.requests.length;
  await f.elements['wifi-setup'].listeners.submit({preventDefault() {}});
  assert.match(f.elements['serial-state'].textContent, /Wi-Fi setup sent/);
  assert.equal(writes.length, 1);
  const packet = JSON.parse(new TextDecoder().decode(writes[0]));
  assert.equal(packet.cmd, 'configure');
  assert.equal(packet.ssid, 'synthetic-network');
  assert.equal(packet.password, 'synthetic-password');
  assert.ok(Number.isInteger(packet.unix_time));
  assert.ok(wireBuffer.every(byte => byte === 0));
  assert.equal(f.elements['wifi-ssid'].value, '');
  assert.equal(f.elements['wifi-password'].value, '');
  assert.equal(fields.disabled, true);
  await feed('synthetic-password\nCOLOUR received=blue topic=cheerlights\n');
  assert.doesNotMatch(f.elements['firmware-log'].textContent, /synthetic-(network|password)/);
  assert.match(f.elements['firmware-log'].textContent, /COLOUR received=blue/);
  assert.equal(f.requests.length, requestCount);
  f.elements['serial-stop'].listeners.click();
  await consoleSession;
  assert.equal(fields.disabled, true);
  assert.equal(calls.at(-1), 'close');
});
const controls = row => ({button: row.children.at(-3), progress: row.children.at(-2), status: row.children.at(-1)});

test('S2 flash discards the ROM port and checks readiness on a freshly selected application port', async () => {
  let deliver, markRead, selections = 0, applicationOpens = 0, closes = 0;
  let nextRead = new Promise(resolve => { markRead = resolve; });
  const rom = {open: async () => { throw Error('Must not reopen ROM port'); }};
  const reader = {read: () => new Promise(resolve => { deliver = resolve; markRead(); }),
    cancel: async () => deliver({done: true}), releaseLock() {}};
  const application = {open: async () => { applicationOpens++; },
    readable: {getReader: () => reader}, close: async () => { closes++; }};
  const f = await fixture(async (_entry, services) => ({port: await services.port, source_head: 'a'.repeat(40)}),
    async () => ++selections === 1 ? rom : application, true, 'esp32s2');
  await controls(f.rows[0]).button.listeners.click();
  assert.match(f.elements['serial-start'].textContent, /Reconnect S2 application/);
  assert.match(f.elements['serial-state'].textContent, /boot not checked yet/);
  const session = f.elements['serial-start'].listeners.click();
  await nextRead;
  assert.equal(selections, 2);
  assert.equal(applicationOpens, 1);
  assert.equal(f.elements['wifi-fields'].disabled, true);
  assert.doesNotMatch(f.elements['serial-state'].textContent, /firmware is running/);
  [...f.timers.values()][0]();
  assert.match(f.elements['serial-state'].textContent, /Boot is not confirmed/);
  nextRead = new Promise(resolve => { markRead = resolve; });
  deliver({value: new TextEncoder().encode('CQ_SETUP_READY protocol=1 persistence=ram baud=115200\n'), done: false});
  await nextRead;
  assert.match(f.elements['serial-state'].textContent, /firmware is running/);
  assert.equal(f.elements['wifi-fields'].disabled, false);
  f.elements['serial-stop'].listeners.click();
  await session;
  assert.equal(closes, 1);
  assert.equal(f.timers.size, 0);
  assert.equal(f.elements['wifi-fields'].disabled, true);
  const reopened = f.elements['serial-start'].listeners.click();
  nextRead = new Promise(resolve => { markRead = resolve; });
  await nextRead;
  assert.equal(selections, 3);
  f.elements['serial-stop'].listeners.click();
  await reopened;
  assert.equal(closes, 2);
});

test('failed console open clears stale selection and allows choosing another port', async () => {
  let selections = 0;
  const f = await fixture(async (_entry, services) => ({port: await services.port, source_head: 'a'.repeat(40)}),
    async () => { selections++; return {open: async () => { throw Error('Device has been lost'); }}; }, true);
  await controls(f.rows[0]).button.listeners.click();
  await f.elements['serial-start'].listeners.click();
  assert.equal(selections, 1);
  assert.match(f.elements['serial-state'].textContent, /Console not connected/);
  assert.equal(f.elements['wifi-fields'].disabled, true);
  await f.elements['serial-start'].listeners.click();
  assert.equal(selections, 2);
  assert.equal(f.elements['serial-start'].disabled, false);
});

test('root programming page gets an accessible console status when absent from HTML', async () => {
  const f = await fixture(async () => {}, undefined, false, 'esp32', false);
  const status = f.elements['firmware-log'].previous;
  assert.equal(status.id, 'serial-state');
  assert.equal(status.role, 'status');
  assert.equal(status['aria-live'], 'polite');
  assert.match(status.textContent, /Console closed/);
});

test('connection failures show bootloader recovery rather than a stuck build check', async () => {
  let release;
  const pending = new Promise(resolve => { release = resolve; });
  const f = await fixture(async (_entry, services) => {
    await services.port;
    services.phase('checking-build');
    services.phase('checking-images');
    services.phase('connecting');
    await pending;
    throw Error("Failed to execute 'setSignals' on 'SerialPort': Failed to set control signals.");
  }, undefined, false, 'esp32s2');
  const selected = controls(f.rows[0]);
  const attempt = selected.button.listeners.click();
  await Promise.resolve(); await Promise.resolve();
  assert.match(selected.status.textContent, /Connecting to the board bootloader/);
  assert.match(selected.status.textContent, /BOOT \/ 0/);
  assert.doesNotMatch(selected.status.textContent, /Checking latest build/);
  release(); await attempt;
  assert.equal(selected.status.className, 'error');
  assert.match(selected.status.textContent, /No firmware has been written/);
  assert.match(selected.status.textContent, /RESET \/ RST/);
  assert.match(selected.status.textContent, /Espressif ESP32-S2, not the Zephyr/);
  assert.equal(selected.button.disabled, false);
});

test('metadata failures do not suggest bootloader recovery or claim a verified transfer', async () => {
  const f = await fixture(async (_entry, services) => {
    await services.port;
    services.phase('checking-build');
    throw Error('Latest firmware build is queued/pending; no older-build fallback');
  });
  const selected = controls(f.rows[0]);
  await selected.button.listeners.click();
  assert.match(selected.status.textContent, /queued\/pending/);
  assert.doesNotMatch(selected.status.textContent, /BOOT|transfer-verified|No firmware has been written/);
});

test('progress and verified completion stay beneath the clicked board button', async () => {
  let release;
  const finished = new Promise(resolve => { release = resolve; });
  const f = await fixture(async (_entry, services) => {
    await services.port;
    services.progress(50);
    await finished;
    return {port: {}, source_head: 'a'.repeat(40)};
  });
  const first = controls(f.rows[0]), second = controls(f.rows[1]);
  const matrixStatus = f.elements['firmware-state'].textContent;
  assert.equal(first.status.hidden, true);
  assert.equal(first.progress.hidden, true);
  const attempt = first.button.listeners.click();
  await Promise.resolve(); await Promise.resolve();
  assert.equal(first.progress.value, 50);
  assert.equal(first.progress.hidden, false);
  assert.match(first.status.textContent, /Programming: 50%/);
  assert.equal(first.button.disabled, true);
  assert.equal(second.status.hidden, true);
  release(); await attempt;
  assert.equal(first.progress.value, 100);
  assert.equal(first.status.className, 'pass');
  assert.match(first.status.textContent, /Programmed and transfer-verified/);
  assert.match(first.status.textContent, /Hardware test not yet confirmed/);
  assert.equal(first.status.role, 'status');
  assert.equal(first.status['aria-live'], 'polite');
  assert.equal(f.elements['firmware-state'].textContent, matrixStatus);
  assert.equal(first.button.disabled, false);
});

test('port cancellation and programming failures are visible in the selected card', async () => {
  for (const mode of ['cancel', 'sync-error', 'write-error']) {
    const requestPort = () => {
      if (mode === 'sync-error') throw Error('USB unavailable');
      return mode === 'cancel' ? Promise.reject(Error('No port selected')) : Promise.resolve({});
    };
    const f = await fixture(async (_entry, services) => {
      await services.port;
      services.progress(100);
      throw Error('Transfer verification failed');
    }, requestPort);
    const first = controls(f.rows[0]), selected = controls(f.rows[1]);
    await selected.button.listeners.click();
    assert.equal(selected.status.hidden, false);
    assert.equal(selected.status.className, 'error');
    assert.match(selected.status.textContent, /Programming not confirmed:/);
    assert.doesNotMatch(selected.status.textContent, /Programmed and transfer-verified/);
    assert.equal(selected.progress.hidden, true);
    assert.equal(selected.button.disabled, false);
    assert.equal(first.status.hidden, true);
  }
});
