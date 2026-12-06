/* SPDX-License-Identifier: MIT. Assisted-by: Briar. */
import {program, inspectionLinks} from './installer.js';
import {ClientConsole, encodeSetup} from './cheerlightsq-setup.js';

const $ = id => document.getElementById(id);
const base = new URL('./', import.meta.url);
const repo = 'DynamicDevices/pqc-testing';
let policy, busy = false, rememberedPort, consoleReader;
let activeConsolePort, clientConsole, sendingSetup = false;
const setupForm = $('wifi-setup');
function updateSetup() {
  if (setupForm) $('wifi-fields').disabled = !activeConsolePort || !clientConsole?.ready || sendingSetup;
}
const supported = Boolean(window.isSecureContext && navigator.serial);
const log = message => { $('firmware-log').textContent = ($('firmware-log').textContent + message + '\n').slice(-16000); };

async function fetchChecked(url) {
  const response = await fetch(url, {cache: 'no-store', credentials: 'omit', redirect: 'error', signal: AbortSignal.timeout(30000)});
  if (!response.ok) throw Error(`Metadata/download unavailable (HTTP ${response.status}); no stale fallback`);
  return response;
}
function local(path) {
  const url = new URL(path, base);
  if (url.origin !== base.origin || !url.pathname.startsWith(base.pathname) || url.search || url.hash)
    throw Error('Invalid site artifact path');
  return url;
}
const json = async path => (await fetchChecked(local(path))).json();
const api = async path => (await fetchChecked(`https://api.github.com/repos/${repo}/${path}`)).json();
const catalogue = async id => (await json('firmware/catalog.json')).builds.find(b => b.id === id);
function setBusy(value) {
  busy = value;
  for (const button of document.querySelectorAll('[data-program]')) button.disabled = value || !supported || button.dataset.available !== 'true';
  $('firmware-refresh').disabled = value;
  $('serial-start').disabled = value || !supported;
}

async function runtime(port) {
  const [{ESPLoader, Transport}, {md5}, {bytesToHex}] = await Promise.all([
    import('./vendor/esptool-js/bundle.js'), import('./vendor/noble/legacy.js'), import('./vendor/noble/utils.js')]);
  const transport = new Transport(port);
  return {transport, md5: data => bytesToHex(md5(data)),
    loader: new ESPLoader({transport, baudrate: 115200, terminal: {clean() {}, write: log, writeLine: log}})};
}

async function install(entry, status, progress) {
  if (busy) return;
  setBusy(true);
  status.hidden = false;
  status.className = '';
  status.textContent = 'Select your USB port to start programming…';
  progress.hidden = true;
  progress.value = 0;
  let phase = 'select-port';
  const phaseMessage = {
    'checking-build': 'Checking the latest firmware build on GitHub…',
    'checking-images': 'Downloading firmware and verifying image checksums…',
    'loading-usb': 'Loading the USB programmer…',
    connecting: 'Connecting to the board bootloader… No firmware has been written yet. If it stays here, hold BOOT / 0, tap RESET / RST, then release BOOT. If USB reconnects, reload and select the Espressif programming port.',
    'checking-device': 'Connected. Checking board type, flash size and security settings…',
    'rechecking-build': 'Board checked. Rechecking the latest build before writing…',
    writing: 'Writing firmware… Keep the USB cable connected.',
    resetting: 'Transfer verified. Resetting the board…'
  };
  try {
    // Keep the chooser directly in the user gesture, before any network await.
    const port = navigator.serial.requestPort().then(selected => {
      status.textContent = 'Checking latest build and downloaded image…';
      return selected;
    });
    const result = await program(entry, {port, policy, api, catalogue, runtime, log,
      phase: value => { phase = value; status.textContent = phaseMessage[value]; },
      bytes: async path => new Uint8Array(await (await fetchChecked(local(path))).arrayBuffer()),
      progress: value => {
        progress.hidden = false;
        progress.value = value;
        status.textContent = `Programming: ${value}%. Waiting for transfer verification and reset…`;
      }});
    rememberedPort = result.port;
    progress.hidden = false;
    progress.value = 100;
    status.className = 'pass';
    status.textContent = `Programmed and transfer-verified: ${result.source_head.slice(0, 12)}. Hardware test not yet confirmed. Use Serial console below to inspect firmware results.`;
  } catch (error) {
    progress.hidden = true;
    status.className = 'error';
    const hint = phase === 'connecting'
      ? ' No firmware has been written. Hold BOOT / 0, tap RESET / RST, then release BOOT. Reload this page and try Program latest again.' +
        (entry.chip === 'esp32s2' ? ' Select Espressif ESP32-S2, not the Zephyr USB port.' : ' Select the board’s programming USB port.')
      : '';
    status.textContent = `Programming not confirmed: ${error.message}${hint}`;
    log(error.message);
  } finally { setBusy(false); }
}

async function refresh() {
  if (busy) return;
  setBusy(true);
  try {
    const [rules, catalog] = await Promise.all([json('firmware-targets.json'), json('firmware/catalog.json')]);
    if (rules.repository !== repo || catalog.repository !== repo || rules.schema !== 1 || catalog.schema !== 1)
      throw Error('Unsupported firmware catalogue');
    policy = rules;
    $('firmware-matrix').replaceChildren();
    const channel = $('firmware-matrix').dataset.channel;
    const targets = rules.targets.filter(target => !channel || target.channel === channel);
    for (const target of targets) {
      const entry = catalog.builds.find(b => b.id === target.id);
      const row = document.createElement('article');
      const title = document.createElement('h3'); title.textContent = target.label;
      const detail = document.createElement('p');
      detail.textContent = entry?.available ? `main ${entry.source_head.slice(0, 12)} · run ${entry.run_id} · build-bound inventories · not hardware tested · ${target.profile === 'cheerlightsq' ? 'experimental PQC TLS client; hardware connection not yet verified' : 'not PQC TLS'}` : (entry?.reason || 'No verified firmware package');
      const button = document.createElement('button'); button.type = 'button';
      button.textContent = 'Program latest'; button.dataset.program = target.id;
      button.dataset.available = String(Boolean(entry?.available && !target.blocked));
      const progress = document.createElement('progress');
      progress.className = 'firmware-progress'; progress.max = 100; progress.value = 0; progress.hidden = true;
      progress.setAttribute('aria-label', `${target.label} programming progress`);
      const status = document.createElement('output'); status.hidden = true;
      status.setAttribute('role', 'status'); status.setAttribute('aria-live', 'polite');
      button.addEventListener('click', () => install(entry, status, progress));
      row.append(title, detail);
      if (entry?.available) {
        const links = document.createElement('p');
        for (const [label, url] of inspectionLinks(entry)) {
          const link = document.createElement('a'); link.textContent = label;
          link.href = url.startsWith('https://github.com/') ? url : local(url);
          if (links.childNodes.length) links.append(' · ');
          links.append(link);
        }
        row.append(links);
      }
      row.append(button, progress, status); $('firmware-matrix').append(row);
    }
    if (!targets.length) $('firmware-matrix').textContent = 'The CheerLightsQ client image is not published yet. Boot/signature-only images are not substitutes.';
    $('firmware-state').textContent = supported ? 'Latest build is rechecked on GitHub immediately before writing. No older-build fallback.' : 'Web Serial unavailable. Open this HTTPS page in a supported desktop browser.';
  } catch (error) {
    $('firmware-matrix').replaceChildren();
    $('firmware-state').textContent = error.message;
  } finally { setBusy(false); }
}

$('firmware-refresh').addEventListener('click', refresh);
$('serial-stop').addEventListener('click', () => { if (!sendingSetup) consoleReader?.cancel(); });
$('serial-start').addEventListener('click', async () => {
  if (busy) return;
  const selected = rememberedPort ? Promise.resolve(rememberedPort) : navigator.serial.requestPort();
  setBusy(true);
  let port;
  try {
    port = await selected;
    await port.open({baudRate: 115200});
    rememberedPort = port;
    activeConsolePort = port;
    clientConsole = setupForm ? new ClientConsole() : undefined;
    updateSetup();
    if (setupForm) log('Waiting for CQ_SETUP_READY. If needed, press the board RESET button. Unrecognised serial lines are hidden to prevent accidental credential echo.');
    consoleReader = port.readable.getReader(); $('serial-stop').disabled = false;
    const decoder = new TextDecoder();
    while (true) {
      const {value, done} = await consoleReader.read();
      if (done) break;
      const text = decoder.decode(value, {stream: true});
      if (clientConsole) {
        for (const line of clientConsole.push(text)) log(line);
        updateSetup();
      } else log(text);
    }
  } catch (error) { log(error.message); }
  finally {
    consoleReader?.releaseLock(); consoleReader = undefined;
    activeConsolePort = undefined; clientConsole = undefined; updateSetup();
    if (port?.readable) await port.close().catch(error => log(error.message));
    $('serial-stop').disabled = true; setBusy(false);
  }
});
setupForm?.addEventListener('submit', async event => {
  event.preventDefault();
  if (!activeConsolePort?.writable || !clientConsole?.ready || sendingSetup) return;
  let payload, writer;
  try {
    payload = encodeSetup($('wifi-ssid').value, $('wifi-password').value, Math.floor(Date.now() / 1000));
    clientConsole.hide($('wifi-ssid').value, $('wifi-password').value);
    sendingSetup = true; updateSetup();
    writer = activeConsolePort.writable.getWriter();
    await writer.write(payload);
    clientConsole.ready = false;
    $('wifi-state').textContent = 'Setup sent locally over USB. Waiting for CQ_CONFIG_ACCEPTED, TLS and colour messages below.';
  } catch {
    $('wifi-state').textContent = 'Setup not confirmed. Check the SSID/password byte lengths, console connection and device setup status.';
  } finally {
    payload?.fill(0); writer?.releaseLock();
    $('wifi-ssid').value = ''; $('wifi-password').value = '';
    sendingSetup = false; updateSetup();
  }
});
refresh();
