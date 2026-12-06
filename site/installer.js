/* SPDX-License-Identifier: MIT. Assisted-by: Briar. No stored credentials. */
const REPO = 'DynamicDevices/pqc-testing';
const hex = bytes => Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');

export function snapshotDirectory(entry) {
  if (!/^[a-f0-9]{40}$/.test(entry.source_head || '') || !Number.isSafeInteger(entry.run_id) || entry.run_id <= 0 ||
      !Number.isSafeInteger(entry.run_attempt) || entry.run_attempt <= 0 || !/^[a-z0-9-]+$/.test(entry.id || '') ||
      !/^[a-f0-9]{64}$/.test(entry.evidence_sha256 || ''))
    throw Error('Invalid source/build reference');
  return `firmware/${entry.run_id}/attempt-${entry.run_attempt}/${entry.id}/${entry.evidence_sha256}/`;
}

export function inspectionLinks(entry) {
  const directory = snapshotDirectory(entry);
  return [
    ['Source revision', `https://github.com/${REPO}/tree/${entry.source_head}`],
    ['Compiled configuration', directory + (['esp-idf-esp32-v1', 'esp-idf-esp32s2-v1'].includes(entry.flash_layout) ? 'sdkconfig' : 'zephyr.config')],
    ...(entry.artifact_board === 'esp32s2mini' && entry.profile === 'cheerlightsq' ? [
      ['S2 Mini CheerLightsQ setup and shield guide', `https://github.com/${REPO}/blob/${entry.source_head}/docs/cheerlightsq-s2mini.md`],
      ['S2 Mini build configuration', `https://github.com/${REPO}/blob/${entry.source_head}/firmware/cheerlightsq/esp32/sdkconfig.defaults.esp32s2`],
      ['RGB shield driver', `https://github.com/${REPO}/blob/${entry.source_head}/firmware/cheerlightsq/esp32/main/client.c`],
    ] : entry.artifact_board === 'esp32s2mini' ? [
      ['S2 Mini flashing and USB serial guide', `https://github.com/${REPO}/blob/${entry.source_head}/docs/s2mini-pqc.md`],
      ['S2 Mini build configuration', `https://github.com/${REPO}/blob/${entry.source_head}/ci/s2mini.conf`],
      ['S2 Mini USB overlay', `https://github.com/${REPO}/blob/${entry.source_head}/ci/s2mini.overlay`],
    ] : []),
    ['Build manifest', directory + 'build-manifest.json'],
    ['SPDX SBOM', directory + 'sbom.spdx.json'],
    ['CycloneDX CBOM', directory + 'cbom.cdx.json'],
    ['Crypto claims and expected tests', directory + 'claims.json'],
    ['Provenance', directory + 'provenance.json'],
    ['Download evidence bundle', directory + 'evidence.zip'],
    ['Build run', `https://github.com/${REPO}/actions/runs/${entry.run_id}/attempts/${entry.run_attempt}`],
    ['Licence', directory + 'LICENSE'], ['Third-party notices', directory + 'THIRD_PARTY.md'],
  ];
}

export function validateFresh(compare, inputs) {
  if (!['identical', 'ahead'].includes(compare.status) || !Array.isArray(compare.files) || compare.files.length >= 300)
    throw Error('Cannot establish complete current-main firmware freshness');
  if (compare.files.some(f => [f.filename || '', f.previous_filename || ''].some(name => inputs.some(p => name.startsWith(p)))))
    throw Error('Newer firmware source exists; wait for its successful main build');
}

export function validateRun(run, workflowId) {
  if (run.workflow_id !== workflowId || run.head_branch !== 'main' || run.head_repository?.full_name !== REPO ||
      run.actor?.login !== 'ajlennon' || !['push', 'workflow_dispatch'].includes(run.event) || !/^[a-f0-9]{40}$/.test(run.head_sha || ''))
    throw Error('Untrusted firmware workflow/source');
  if (run.status !== 'completed' || run.conclusion !== 'success')
    throw Error(`Latest firmware build is ${run.status}/${run.conclusion || 'pending'}; no older-build fallback`);
}

export async function freshBuild(entry, policy, api) {
  const channel = policy.channels[entry.channel];
  if (!channel || !entry.available || entry.blocked) throw Error(entry.reason || entry.blocked || 'Build unavailable');
  const workflow = await api(`actions/workflows/${channel.workflow}`);
  const runs = await api(`actions/workflows/${workflow.id}/runs?branch=main&per_page=1`);
  const run = runs.workflow_runs?.[0];
  if (!run) throw Error('No current-main firmware build');
  validateRun(run, workflow.id);
  if (run.id !== entry.run_id || run.run_attempt !== entry.run_attempt || run.head_sha !== entry.source_head || workflow.id !== entry.workflow_id)
    throw Error('A different/newer build exists; refresh the matrix before programming');
  validateFresh(await api(`compare/${run.head_sha}...main`), channel.inputs);
  return run;
}

function selectedLayout(entry, target) {
  if (target.flash_layout === undefined) {
    if (entry.flash_layout !== undefined || entry.parts?.length !== 1 || entry.parts[0].offset !== target.offset)
      throw Error('Selected board/profile changed; refresh the matrix');
    return [{name: 'firmware.bin', offset: target.offset, limit: entry.flash_bytes - target.offset}];
  }
  const families = {'esp-idf-esp32-v1': 'ESP32', 'esp-idf-esp32s2-v1': 'ESP32-S2'};
  if (!Object.hasOwn(families, target.flash_layout) || entry.flash_layout !== target.flash_layout ||
      target.family !== families[target.flash_layout] || target.offset !== 0x1000 || entry.flash_bytes !== 4194304)
    throw Error('Unsupported or changed flash layout');
  // This layout leaves NVS and PHY data untouched and uses the pinned factory
  // partition size. New layouts require their own explicit validation.
  const layout = [{name: 'bootloader.bin', offset: 0x1000, limit: 0x7000},
    {name: 'partition-table.bin', offset: 0x8000, limit: 0x1000},
    {name: 'firmware.bin', offset: 0x10000, limit: 0x300000}];
  if (entry.parts?.length !== layout.length || layout.some((part, i) =>
    entry.parts[i].offset !== part.offset || !Number.isSafeInteger(entry.parts[i].size) ||
    entry.parts[i].size <= 0 || entry.parts[i].size > part.limit))
    throw Error('Incomplete or invalid ESP-IDF flash layout');
  return layout;
}

export async function verifiedParts(entry, bytes, subtle = crypto.subtle, target) {
  if (!Array.isArray(entry.parts) || !entry.parts.length || !Number.isSafeInteger(entry.flash_bytes) || entry.flash_bytes <= 0)
    throw Error('Missing complete flash layout');
  const selected = [];
  const layout = target ? selectedLayout(entry, target) : null;
  if (!target && entry.flash_layout !== undefined) throw Error('Flash layout requires trusted target policy');
  for (const [index, part] of entry.parts.entries()) {
    const prefix = snapshotDirectory(entry);
    const name = layout ? layout[index].name : 'firmware.bin';
    if (typeof part.path !== 'string' || !part.path.startsWith(prefix) || part.path.slice(prefix.length) !== name ||
        !/^[a-f0-9]{64}$/.test(part.sha256 || '') || !Number.isSafeInteger(part.offset) || part.offset < 0 ||
        !Number.isSafeInteger(part.size) || part.size <= 0 || part.offset + part.size > entry.flash_bytes)
      throw Error('Invalid segment path, digest or flash bounds');
    const data = await bytes(part.path);
    if (data.length !== part.size || hex(new Uint8Array(await subtle.digest('SHA-256', data))) !== part.sha256)
      throw Error('Firmware download checksum/length mismatch; no write performed');
    selected.push({data, address: part.offset});
  }
  const sorted = [...selected].sort((a, b) => a.address - b.address);
  for (let i = 1; i < sorted.length; i++)
    if (sorted[i - 1].address + sorted[i - 1].data.length > sorted[i].address) throw Error('Overlapping flash segments');
  return selected;
}

export async function checkDevice(loader, entry) {
  const family = loader.chip?.CHIP_NAME;
  if (family !== entry.family) throw Error(`Wrong chip: selected ${entry.family}, detected ${family || 'unknown'}`);
  if (loader.secureDownloadMode || !loader.IS_STUB) throw Error('Verified stub unavailable or secure download mode; unsupported, no bypass');
  if (family === 'ESP32') {
    // Read-only checks matching Espressif esptool/targets/esp32.py:
    // BLK0 word6 ABS_DONE[0:1], word0 FLASH_CRYPT_CNT[26:20].
    if (typeof loader.chip.readEfuse !== 'function') throw Error('Cannot check ESP32 security state');
    const absDone = await loader.chip.readEfuse(loader, 6);
    const crypt = await loader.chip.readEfuse(loader, 0);
    if (![absDone, crypt].every(n => Number.isInteger(n) && n >= 0 && n <= 0xffffffff)) throw Error('Unknown ESP32 security state');
    if ((absDone & 0x30) || (crypt & 0x07f00000)) throw Error('Security-provisioned ESP32 refused; development images only');
  } else if (family !== 'ESP8266') {
    const security = await loader.getSecurityInfo();
    if (security.parsedFlags?.SECURE_BOOT_EN !== false || security.parsedFlags?.SECURE_DOWNLOAD_ENABLE !== false ||
        !Number.isInteger(security.flashCryptCnt) || security.flashCryptCnt !== 0)
      throw Error('Secure-boot/encryption state unsupported; no security settings changed');
  }
  const detected = await loader.detectFlashSize();
  const match = /^(\d+)(KB|MB)$/.exec(detected || '');
  const size = match ? Number(match[1]) * (match[2] === 'MB' ? 1048576 : 1024) : 0;
  if (size < entry.flash_bytes) throw Error('Unknown or insufficient physical flash for this board configuration');
}

export async function program(entry, services) {
  // Port selection does not open/reset it. Download/hash checks precede opening.
  const port = await services.port;
  services.phase?.('checking-build');
  const current = await services.catalogue(entry.id);
  const target = services.policy.targets.find(t => t.id === entry.id);
  if (!target || target.blocked || !current || ['id', 'board', 'family', 'profile', 'channel', 'offset'].some(k => current[k] !== target[k]))
    throw Error('Selected board/profile changed; refresh the matrix');
  selectedLayout(current, target);
  await freshBuild(current, services.policy, services.api);
  services.phase?.('checking-images');
  const files = await verifiedParts(current, services.bytes, services.subtle, target);
  const totalBytes = files.reduce((total, file) => total + file.data.length, 0);
  let transport;
  try {
    services.phase?.('loading-usb');
    const runtime = await services.runtime(port);
    transport = runtime.transport;
    if (typeof runtime.md5 !== 'function') throw Error('Readback verification unavailable');
    services.phase?.('connecting');
    await runtime.loader.main();
    services.phase?.('checking-device');
    await checkDevice(runtime.loader, current);
    // Revalidate after slow device detection, immediately before the first write.
    // Keep this immutable snapshot for all segments, even if a build changes.
    services.phase?.('rechecking-build');
    await freshBuild(current, services.policy, services.api);
    services.log(`Programming ${current.label}; main ${current.source_head}; run ${current.run_id}. No full-chip erase.`);
    services.phase?.('writing');
    await runtime.loader.writeFlash({fileArray: files, flashSize: 'keep', flashMode: 'keep', flashFreq: 'keep',
      eraseAll: false, compress: true, calculateMD5Hash: runtime.md5,
      reportProgress: (i, written, total) => {
        if (!Number.isInteger(i) || i < 0 || i >= files.length || !Number.isFinite(total) || total <= 0 ||
            !Number.isFinite(written) || written < 0 || written > total) return;
        const completed = files.slice(0, i).reduce((sum, file) => sum + file.data.length, 0);
        services.progress(Math.round(100 * (completed + files[i].data.length * written / total) / totalBytes));
      }});
    services.phase?.('resetting');
    await runtime.loader.after('hard_reset');
    services.log('Programming and transfer verification complete. This is not a PQC test pass. Use Serial console to inspect firmware results.');
    return {port, source_head: current.source_head};
  } finally {
    if (transport) await transport.disconnect().catch(() => services.log('Port close failed; unplug and reconnect before retrying.'));
  }
}
