// SPDX-License-Identifier: MIT. Assisted-by: Briar. Fake serial only.
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash, webcrypto} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {program, validateFresh, validateRun, verifiedParts, checkDevice, inspectionLinks} from '../site/installer.js';

const policy = JSON.parse(readFileSync(new URL('../site/firmware-targets.json', import.meta.url)));
const data = new Uint8Array([0xe9, 1, 2, 3]);
const digest = createHash('sha256').update(data).digest('hex');
test('S2 Mini profiles retain exact build/config links and ESP32-S2 layout', () => {
  const targets = policy.targets.filter(t => t.artifact_board === 'esp32s2mini' && t.channel === 'esp32');
  assert.equal(targets.length, 2);
  assert.ok(policy.channels.esp32.jobs.includes('images-esp32s2mini'));
  for (const target of targets) {
    assert.equal(target.family, 'ESP32-S2');
    assert.equal(target.offset, 0x1000);
    const entry = {...fixture().entry, ...target};
    const links = Object.fromEntries(inspectionLinks(entry));
    assert.equal(links['S2 Mini build configuration'], `https://github.com/${policy.repository}/blob/${entry.source_head}/ci/s2mini.conf`);
    assert.equal(links['S2 Mini USB overlay'], `https://github.com/${policy.repository}/blob/${entry.source_head}/ci/s2mini.overlay`);
    assert.match(links['S2 Mini flashing and USB serial guide'], /docs\/s2mini-pqc\.md$/);
  }
});

test('both S2 Mini profiles program only a matching non-provisioned ESP32-S2', async () => {
  for (const target of policy.targets.filter(t => t.artifact_board === 'esp32s2mini' && t.channel === 'esp32')) {
    const f = fixture();
    Object.assign(f.entry, target);
    f.entry.parts[0].path = `firmware/7/attempt-1/${target.id}/${'b'.repeat(64)}/firmware.bin`;
    f.loader.chip.CHIP_NAME = 'ESP32-S2';
    f.loader.getSecurityInfo = async () => ({parsedFlags: {SECURE_BOOT_EN: false, SECURE_DOWNLOAD_ENABLE: false}, flashCryptCnt: 0});
    await program(f.entry, f.services);
    assert.deepEqual(f.calls, ['open', 'write', 'reset', 'close']);
    f.calls.length = 0;
    f.loader.chip.CHIP_NAME = 'ESP32-S3';
    await assert.rejects(program(f.entry, f.services), /Wrong chip/);
    assert.ok(!f.calls.includes('write'));
  }
});
function fixture() {
  const entry = {...policy.targets[0], available: true, run_id: 7, run_attempt: 1, workflow_id: 8,
    source_head: 'a'.repeat(40), flash_bytes: 4194304, evidence_sha256: 'b'.repeat(64),
    parts: [{path: `firmware/7/attempt-1/esp32-baseline/${'b'.repeat(64)}/firmware.bin`, offset: 4096, size: 4, sha256: digest}]};
  const run = {id: 7, run_attempt: 1, workflow_id: 8, head_sha: entry.source_head, head_branch: 'main',
    head_repository: {full_name: policy.repository}, actor: {login: 'ajlennon'}, event: 'push', status: 'completed', conclusion: 'success'};
  const calls = [];
  const loader = {chip: {CHIP_NAME: 'ESP32', readEfuse: async () => 0}, IS_STUB: true,
    main: async () => calls.push('open'), detectFlashSize: async () => '4MB',
    writeFlash: async opts => { calls.push('write'); assert.equal(opts.eraseAll, false);
      assert.equal(opts.flashSize, 'keep'); assert.equal(opts.flashMode, 'keep'); assert.equal(opts.flashFreq, 'keep');
      assert.equal(typeof opts.calculateMD5Hash, 'function'); assert.deepEqual(opts.fileArray, [{data, address: 4096}]); },
    after: async () => calls.push('reset')};
  const services = {policy, port: Promise.resolve({}), catalogue: async () => entry,
    api: async path => path.includes('/runs?') ? {workflow_runs: [run]} : path.startsWith('compare/') ? {status: 'identical', files: []} : {id: 8},
    bytes: async () => data, subtle: webcrypto.subtle, log() {}, progress() {},
    runtime: async () => ({loader, md5() {}, transport: {disconnect: async () => calls.push('close')}})};
  return {entry, run, calls, loader, services};
}
test('one verified snapshot; no full erase; reset and release port', async () => {
  const f = fixture(); await program(f.entry, f.services);
  assert.deepEqual(f.calls, ['open', 'write', 'reset', 'close']);
});

test('installer reports actual validation, connection, writing and reset phases in order', async () => {
  const f = fixture();
  const phases = [];
  f.services.phase = phase => phases.push(phase);
  await program(f.entry, f.services);
  assert.deepEqual(phases, ['checking-build', 'checking-images', 'loading-usb',
    'connecting', 'checking-device', 'rechecking-build', 'writing', 'resetting']);
  assert.deepEqual(f.calls, ['open', 'write', 'reset', 'close']);
});

function idfFixture(targetId = 'esp32-cheerlightsq') {
  const f = fixture();
  const target = {...policy.targets.find(t => t.id === targetId)};
  Object.assign(f.entry, target);
  const prefix = `firmware/7/attempt-1/${target.id}/${'b'.repeat(64)}/`;
  f.entry.parts = [['bootloader.bin', 0x1000], ['partition-table.bin', 0x8000], ['firmware.bin', 0x10000]]
    .map(([name, offset]) => ({path: prefix + name, offset, size: data.length, sha256: digest}));
  f.services.policy = {...policy, targets: [target], channels: {...policy.channels,
    cheerlightsq: {...policy.channels.esp32, workflow: 'cheerlightsq-client.yml'}}};
  f.services.bytes = async path => { f.calls.push('download:' + path.slice(prefix.length)); return data; };
  f.loader.writeFlash = async opts => {
    f.calls.push('write');
    assert.equal(opts.eraseAll, false);
    assert.equal(opts.flashSize, 'keep');
    assert.equal(opts.flashMode, 'keep');
    assert.equal(opts.flashFreq, 'keep');
    assert.equal(typeof opts.calculateMD5Hash, 'function');
    assert.deepEqual(opts.fileArray, [0x1000, 0x8000, 0x10000].map(address => ({data, address})));
  };
  return f;
}

test('policy-selected ESP-IDF layout verifies all three parts before opening serial', async () => {
  const f = idfFixture();
  await program(f.entry, f.services);
  assert.deepEqual(f.calls, ['download:bootloader.bin', 'download:partition-table.bin',
    'download:firmware.bin', 'open', 'write', 'reset', 'close']);
  assert.equal(Object.fromEntries(inspectionLinks(f.entry))['Compiled configuration'],
    `firmware/7/attempt-1/esp32-cheerlightsq/${'b'.repeat(64)}/sdkconfig`);
});

test('S2 CheerLights verifies all three segments, native USB target and inspection links', async () => {
  const f = idfFixture('esp32s2mini-cheerlightsq');
  f.loader.chip.CHIP_NAME = 'ESP32-S2';
  f.loader.getSecurityInfo = async () => ({parsedFlags: {SECURE_BOOT_EN: false, SECURE_DOWNLOAD_ENABLE: false}, flashCryptCnt: 0});
  await program(f.entry, f.services);
  assert.deepEqual(f.calls, ['download:bootloader.bin', 'download:partition-table.bin',
    'download:firmware.bin', 'open', 'write', 'reset', 'close']);
  const links = Object.fromEntries(inspectionLinks(f.entry));
  assert.match(links['Compiled configuration'], /\/sdkconfig$/);
  assert.match(links['S2 Mini CheerLightsQ setup and shield guide'], /docs\/cheerlightsq-s2mini\.md$/);
  assert.match(links['S2 Mini build configuration'], /sdkconfig\.defaults\.esp32s2$/);
  assert.equal(links['S2 Mini USB overlay'], undefined);
});

test('S2 CheerLights refuses the S3, provisioned security and changed layout without writing', async () => {
  for (const kind of ['wrong-chip', 'security', 'layout']) {
    const f = idfFixture('esp32s2mini-cheerlightsq');
    f.loader.chip.CHIP_NAME = kind === 'wrong-chip' ? 'ESP32-S3' : 'ESP32-S2';
    f.loader.getSecurityInfo = async () => ({parsedFlags: {SECURE_BOOT_EN: kind === 'security', SECURE_DOWNLOAD_ENABLE: false}, flashCryptCnt: 0});
    if (kind === 'layout') f.entry.flash_layout = 'esp-idf-esp32-v1';
    await assert.rejects(program(f.entry, f.services));
    assert.equal(f.calls.includes('write'), false);
  }
});

for (const [name, change] of [
  ['missing segment', f => { f.entry.parts.pop(); }],
  ['reordered segments', f => { f.entry.parts.reverse(); }],
  ['wrong offset', f => { f.entry.parts[1].offset = 0x9000; }],
  ['bootloader spills into partition table', f => { f.entry.parts[0].size = 0x7001; }],
  ['partition table spills into NVS', f => { f.entry.parts[1].size = 0x1001; }],
  ['app exceeds factory partition', f => { f.entry.parts[2].size = 0x300001; }],
  ['wrong flash capacity', f => { f.entry.flash_bytes = 8388608; }],
  ['unknown layout', f => { f.entry.flash_layout = 'other'; }],
  ['catalogue alone selects layout', f => { delete f.services.policy.targets[0].flash_layout; }],
  ['cross-file path', f => { f.entry.parts[1].path = f.entry.parts[0].path; }],
  ['unverified partition bytes', f => { f.entry.parts[1].sha256 = '0'.repeat(64); }],
]) test(`ESP-IDF rejects ${name} without opening or writing`, async () => {
  const f = idfFixture(); change(f);
  await assert.rejects(program(f.entry, f.services));
  assert.equal(f.calls.includes('open'), false);
  assert.equal(f.calls.includes('write'), false);
});

test('ESP-IDF revalidates freshness after device detection', async () => {
  const f = idfFixture(); f.loader.main = async () => { f.run.id++; };
  await assert.rejects(program(f.entry, f.services), /newer build/);
  assert.equal(f.calls.includes('write'), false);
  assert.equal(f.calls.at(-1), 'close');
});

test('ESP-IDF progress covers the full layout rather than restarting for each part', async () => {
  const f = idfFixture(), progress = [];
  f.services.progress = value => progress.push(value);
  f.loader.writeFlash = async opts => {
    opts.reportProgress(0, 4, 4);
    opts.reportProgress(1, 4, 4);
    opts.reportProgress(2, 4, 4);
    opts.reportProgress(3, 4, 4); // Invalid events cannot report a bogus result.
    opts.reportProgress(0, 0, 0);
  };
  await program(f.entry, f.services);
  assert.deepEqual(progress, [33, 67, 100]);
});

test('explicit multi-part layout cannot be verified without target policy', async () => {
  const f = idfFixture();
  await assert.rejects(verifiedParts(f.entry, f.services.bytes), /trusted target policy/);
});

test('real CheerLightsQ policy selects only the client workflow and invalidates embedded trust changes', () => {
  const target = policy.targets.find(target => target.id === 'esp32-cheerlightsq');
  assert.equal(target.channel, 'cheerlightsq');
  assert.equal(target.flash_layout, 'esp-idf-esp32-v1');
  const channel = policy.channels[target.channel];
  assert.equal(channel.workflow, 'cheerlightsq-client.yml');
  assert.deepEqual(channel.jobs, ['cheerlightsq-esp32-feasibility', 'cheerlightsq-esp32s2-feasibility']);
  for (const filename of ['site/cheerlights/lab-ca.pem', 'firmware/cheerlightsq/esp32/main/client.c',
    'ci/esp-pqc-hybrid-state.patch', 'cheerlightsq_artifact.py'])
    assert.throws(() => validateFresh({status: 'ahead', files: [{filename}]}, channel.inputs));
});
test('inspection links bind source, actual config and run attempt to each offered image', () => {
  const f = fixture();
  const links = Object.fromEntries(inspectionLinks(f.entry));
  assert.equal(links['Source revision'], `https://github.com/${policy.repository}/tree/${f.entry.source_head}`);
  const prefix = `firmware/7/attempt-1/esp32-baseline/${'b'.repeat(64)}/`;
  assert.equal(links['Compiled configuration'], prefix + 'zephyr.config');
  assert.equal(links['Build manifest'], prefix + 'build-manifest.json');
  assert.equal(links['SPDX SBOM'], prefix + 'sbom.spdx.json');
  assert.equal(links['CycloneDX CBOM'], prefix + 'cbom.cdx.json');
  assert.equal(links['Download evidence bundle'], prefix + 'evidence.zip');
  assert.equal(links['Build run'], `https://github.com/${policy.repository}/actions/runs/7/attempts/1`);
  f.entry.source_head = 'main'; assert.throws(() => inspectionLinks(f.entry));
});
for (const [name, change] of [
  ['wrong chip', f => { f.loader.chip.CHIP_NAME = 'ESP32-S3'; }],
  ['encrypted classic board', f => { f.loader.chip.readEfuse = async () => 0xffffffff; }],
  ['insufficient flash', f => { f.loader.detectFlashSize = async () => '2MB'; }],
  ['missing stub', f => { f.loader.IS_STUB = false; }],
  ['secure download', f => { f.loader.secureDownloadMode = true; }],
  ['missing verification', f => { f.services.runtime = async () => ({loader: f.loader, transport: {disconnect: async () => f.calls.push('close')}}); }],
  ['digest mismatch', f => { f.entry.parts[0].sha256 = '0'.repeat(64); }],
  ['wrong target offset', f => { f.entry.parts[0].offset = 0; }],
  ['changed source', f => { f.services.api = async path => path.startsWith('compare/') ? {status: 'ahead', files: [{filename: 'src/main.c'}]} : path.includes('/runs?') ? {workflow_runs: [f.run]} : {id: 8}; }],
  ['latest failed', f => { f.run.conclusion = 'failure'; }],
  ['latest queued', f => { f.run.status = 'queued'; }],
  ['new attempt', f => { f.run.run_attempt++; }],
  ['different run', f => { f.run.id++; }],
]) test(`${name}: no write or reset`, async () => {
  const f = fixture(); change(f);
  await assert.rejects(program(f.entry, f.services));
  assert.ok(!f.calls.includes('write')); assert.ok(!f.calls.includes('reset'));
  if (name === 'digest mismatch') assert.ok(!f.calls.includes('open'));
});
test('new build during device detection stops before writing', async () => {
  const f = fixture(); f.loader.main = async () => { f.run.id++; };
  await assert.rejects(program(f.entry, f.services), /newer build/);
  assert.deepEqual(f.calls, ['close']);
});
test('unsafe file paths and overlapping segments refused', async () => {
  const f = fixture(); f.entry.parts[0].path = 'https://other.invalid/image';
  await assert.rejects(verifiedParts(f.entry, f.services.bytes), /path/);
  f.entry.parts[0].path = `firmware/7/attempt-1/esp32-baseline/${'b'.repeat(64)}/firmware.bin`; f.entry.parts.push({...f.entry.parts[0]});
  await assert.rejects(verifiedParts(f.entry, f.services.bytes), /Overlapping/);
});
test('freshness refuses incomplete diff, renamed inputs and divergent source', () => {
  for (const compare of [{status: 'diverged', files: []}, {status: 'ahead', files: Array(300).fill({})},
    {status: 'ahead', files: [{filename: 'new', previous_filename: 'src/main.c'}]}])
    assert.throws(() => validateFresh(compare, ['src/']));
  validateFresh({status: 'ahead', files: [{filename: 'README.md'}]}, ['src/']);
});
test('untrusted run identity refused', () => {
  const f = fixture(); f.run.head_repository.full_name = 'someone/fork';
  assert.throws(() => validateRun(f.run, 8));
});
test('modern chips fail closed on missing security flags', async () => {
  const f = fixture(); f.entry.family = f.loader.chip.CHIP_NAME = 'ESP32-C3';
  f.loader.getSecurityInfo = async () => ({parsedFlags: {}, flashCryptCnt: 0});
  await assert.rejects(checkDevice(f.loader, f.entry), /security settings/);
  f.loader.getSecurityInfo = async () => ({parsedFlags: {SECURE_BOOT_EN: false, SECURE_DOWNLOAD_ENABLE: false}, flashCryptCnt: 0});
  await checkDevice(f.loader, f.entry);
});
