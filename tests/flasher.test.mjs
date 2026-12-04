// SPDX-License-Identifier: MIT. Assisted-by: Briar. Synthetic UI; never opens USB.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

class Element {
  constructor(tag = '') { this.tag = tag; this.children = []; this.dataset = {}; this.listeners = {}; this.textContent = ''; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  addEventListener(name, callback) { this.listeners[name] = callback; }
  setAttribute(name, value) { this[name] = value; }
}
const source = fs.readFileSync(new URL('../site/flasher.js', import.meta.url), 'utf8')
  .replace("import {program, inspectionLinks} from './installer.js';", '')
  .replace("import {ClientConsole, encodeSetup} from './cheerlightsq-setup.js';", '')
  .replace('import.meta.url', "'https://example.invalid/flasher.js'");
async function fixture(program, requestPort = () => Promise.resolve({})) {
  const ids = ['firmware-refresh', 'firmware-state', 'firmware-matrix', 'firmware-log', 'serial-start', 'serial-stop'];
  const elements = Object.fromEntries(ids.map(id => [id, new Element()]));
  const targets = ['esp32-baseline', 'esp32-mldsa44'].map(id => ({id, label: id}));
  const context = vm.createContext({document: {
    getElementById: id => elements[id], createElement: tag => new Element(tag),
    querySelectorAll: () => elements['firmware-matrix'].children.flatMap(row => row.children.filter(e => e.tag === 'button'))
  }, window: {isSecureContext: true}, navigator: {serial: {requestPort}}, URL, AbortSignal,
  inspectionLinks: () => [], program,
  fetch: async url => ({ok: true, json: async () => ({schema: 1, repository: 'DynamicDevices/pqc-testing',
    targets, builds: targets.map(t => ({...t, available: true, source_head: 'a'.repeat(40), run_id: 7}))})})});
  // Await initial asynchronous refresh without a timer or external I/O.
  await vm.runInContext(source.replace(/refresh\(\);\s*$/, 'refresh();'), context);
  return {elements, rows: elements['firmware-matrix'].children};
}
const controls = row => ({button: row.children.at(-3), progress: row.children.at(-2), status: row.children.at(-1)});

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
