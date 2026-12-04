// SPDX-License-Identifier: MIT. Assisted-by: Briar. Synthetic inputs only.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {ClientConsole, encodeSetup} from '../site/cheerlightsq-setup.js';

test('setup is one bounded JSON line for the exact RAM-only device protocol', () => {
  const raw = encodeSetup('fixture-network', 'fixture-password', 1796425200);
  const text = new TextDecoder().decode(raw);
  assert.equal(text.split('\n').length, 2);
  assert.deepEqual(JSON.parse(text), {cmd: 'configure', ssid: 'fixture-network',
    password: 'fixture-password', unix_time: 1796425200});
  assert.ok(raw.length <= 512);
});

test('UTF-8 byte lengths, embedded NUL, device clock and UART capacity are bounded', () => {
  for (const [ssid, password, time] of [
    ['', 'fixture-password', 1796425200], ['é'.repeat(17), 'fixture-password', 1796425200],
    ['fixture-network', 'short', 1796425200], ['fixture-network', 'é'.repeat(32), 1796425200],
    ['fixture\0network', 'fixture-password', 1796425200], ['fixture', 'password\0', 1796425200],
    ['fixture', 'fixture-password', 0], ['fixture', 'fixture-password', 4102444800],
    ['fixture', 'fixture-password', 1796425200.5], ['\u0001'.repeat(32), '\u0001'.repeat(63), 1796425200],
  ]) assert.throws(() => encodeSetup(ssid, password, time));
});

test('console recognises fragmented setup, validated TLS and bounded colour statuses', () => {
  const output = new ClientConsole();
  assert.equal(output.ready, false);
  assert.deepEqual(output.push('CQ_SETUP_READY protocol=1 pers'), []);
  assert.equal(output.push('istence=ram baud=115200\r\n').length, 1);
  assert.equal(output.ready, true);
  assert.deepEqual(output.push('CQ_CONFIG_ACCEPTED persistence=ram\n'), ['CQ_CONFIG_ACCEPTED persistence=ram']);
  assert.equal(output.ready, false);
  assert.equal(output.push('CQ_TLS_VERIFIED version=TLS1.3 required_group=X25519MLKEM768 required_auth=MLDSA65\n').length, 1);
  assert.deepEqual(output.push('COLOUR received=blue topic=cheerlights\n'), ['COLOUR received=blue topic=cheerlights']);
});

test('unexpected echo, malformed statuses and overflow never enter the rendered console', () => {
  const output = new ClientConsole();
  for (const text of ['{"password":"synthetic secret"}\n', 'synthetic secret\n',
    'COLOUR received=invalid topic=cheerlights\n', 'CQ_SETUP_READY protocol=2 persistence=ram baud=115200\n',
    'x'.repeat(400) + '\n']) assert.deepEqual(output.push(text), []);
  output.hide('fixture-network', 'CQ_WIFI_CONNECTED');
  assert.deepEqual(output.push('CQ_WIFI_CON'), []);
  assert.deepEqual(output.push('NECTED\n'), []); // Even a password resembling a status is suppressed.
  assert.deepEqual(output.push('CQ_WIFI_UNAVAILABLE\n'), ['CQ_WIFI_UNAVAILABLE']);
});

test('existing friendly page owns the client flasher, channel filter, USB setup and console', () => {
  const html = readFileSync(new URL('../site/cheerlights/index.html', import.meta.url), 'utf8');
  assert.match(html, /type="module" src="\.\.\/flasher\.js"/);
  assert.match(html, /id="firmware-matrix" data-channel="cheerlightsq"/);
  assert.match(html, /id="wifi-fields" disabled/);
  assert.match(html, /id="wifi-password" type="password"/);
  assert.match(html, /id="firmware-log"/);
  assert.match(html, /Come and share a colour/);
  const source = readFileSync(new URL('../site/cheerlightsq-setup.js', import.meta.url), 'utf8');
  assert.doesNotMatch(source, /\b(fetch|localStorage|sessionStorage|sendBeacon)\s*[.(]/);
});
