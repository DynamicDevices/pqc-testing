// SPDX-License-Identifier: MIT. Assisted-by: Briar. Synthetic DOM, no network.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

class Element {
  constructor() { this.children = []; this.textContent = ''; this.listeners = {}; }
  append(...items) { this.children.push(...items); }
  prepend(...items) { this.children.unshift(...items); }
  replaceChildren(...items) { this.children = items; }
  addEventListener(name, callback) { this.listeners[name] = callback; }
}
function fixture(fetch) {
  const elements = Object.fromEntries(['run-suite', 'suite-state', 'suite-results'].map(k => [k, new Element()]));
  const context = vm.createContext({document: {
    getElementById: id => elements[id], createElement: () => new Element(),
    createDocumentFragment: () => new Element()
  }, fetch, TextEncoder, AbortSignal});
  vm.runInContext(fs.readFileSync(new URL('../site/suite.js', import.meta.url), 'utf8'), context);
  return {elements, context};
}
function result() {
  return {schema: 2, target: 'mqtt.dynamicdevices.co.uk', source: 'synthetic only',
    profiles: [25].map(n => ({name: '<script>not HTML</script>', authentication: 'fixture', endpoints: {},
      tests: Array.from({length: n}, () => ({status: 'PASS', test: '<img src=x>',
        meaning: 'fixture', observed: 'fixture', milliseconds: 1}))}))};
}
test('no startup request; only explicit click, fixed target and empty body', async () => {
  let calls = 0;
  const {elements} = fixture(async (url, options) => {
    calls++;
    assert.equal(url, 'https://mqtt.dynamicdevices.co.uk:8090/api/tests');
    assert.equal(options.body, '{}');
    assert.equal(options.credentials, 'omit');
    return {ok: true, text: async () => JSON.stringify(result())};
  });
  assert.equal(calls, 0);
  await elements['run-suite'].listeners.click();
  assert.equal(calls, 1);
  assert.equal(elements['suite-state'].textContent, '25/25 PASS · 0 FAIL · 0 ERROR');
  assert.equal(elements['run-suite'].disabled, false);
});
test('incomplete or skipped results are unavailable, never partial passes', async () => {
  for (const change of ['missing', 'skip', 'target']) {
    const data = result();
    if (change === 'missing') data.profiles[0].tests.pop();
    if (change === 'skip') data.profiles[0].tests[0].status = 'SKIP';
    if (change === 'target') data.target = 'arbitrary.invalid';
    const {elements} = fixture(async () => ({ok: true, text: async () => JSON.stringify(data)}));
    await elements['run-suite'].listeners.click();
    assert.match(elements['suite-state'].textContent, /^UNAVAILABLE/);
    assert.equal(elements['suite-results'].children.length, 0);
  }
});
test('busy, errors and network/CORS failures are not successful rejection controls', async () => {
  for (const fetch of [
    async () => ({ok: false, text: async () => JSON.stringify({error: 'Global test cooldown'})}),
    async () => { throw Error('Failed to fetch'); }
  ]) {
    const {elements} = fixture(fetch);
    await elements['run-suite'].listeners.click();
    assert.match(elements['suite-state'].textContent, /^UNAVAILABLE/);
    assert.match(elements['suite-state'].textContent, /No result is a pass/);
    assert.equal(elements['run-suite'].disabled, false);
  }
});
test('dynamic data uses textContent, never HTML interpretation', () => {
  const source = fs.readFileSync(new URL('../site/suite.js', import.meta.url), 'utf8');
  assert.doesNotMatch(source, /innerHTML|outerHTML|insertAdjacentHTML|eval\(/);
});
