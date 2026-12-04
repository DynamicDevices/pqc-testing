/* SPDX-License-Identifier: MIT. Assisted-by: Briar. No automatic runs or polling. */
'use strict';
const suiteButton = document.getElementById('run-suite');
const suiteState = document.getElementById('suite-state');
const suiteResults = document.getElementById('suite-results');
function node(tag, value, className = '') {
  const result = document.createElement(tag);
  result.textContent = value;
  if (className) result.className = className;
  return result;
}
function renderSuite(data) {
  if (data.schema !== 2 || data.target !== 'mqtt.dynamicdevices.co.uk' ||
      !Array.isArray(data.profiles) || data.profiles.length !== 1) throw Error('Invalid result');
  const all = [];
  const fragment = document.createDocumentFragment();
  data.profiles.forEach((profile, index) => {
    if (!Array.isArray(profile.tests) || profile.tests.length !== [25][index]) throw Error('Incomplete suite');
    const section = node('section', '');
    section.append(node('h3', profile.name), node('p', profile.authentication));
    const wrap = node('div', '', 'table-scroll');
    const table = node('table', '');
    const head = node('tr', '');
    for (const label of ['Result', 'Test', 'What it means', 'Observed evidence', 'Time']) head.append(node('th', label));
    table.append(head);
    for (const row of profile.tests) {
      if (!['PASS', 'FAIL', 'ERROR'].includes(row.status) ||
          !['test', 'meaning', 'observed'].every(k => typeof row[k] === 'string') ||
          !Number.isFinite(row.milliseconds)) throw Error('Invalid row');
      const tr = node('tr', '');
      tr.append(node('td', row.status, row.status.toLowerCase()), node('td', row.test),
                node('td', row.meaning), node('td', row.observed), node('td', `${row.milliseconds} ms`));
      table.append(tr);
      all.push(row);
    }
    wrap.append(table);
    section.append(wrap);
    const evidence = node('details', '');
    evidence.append(node('summary', 'Protocols and verified public certificates'),
                    node('pre', JSON.stringify(profile.endpoints, null, 2)));
    section.append(evidence);
    fragment.append(section);
  });
  fragment.prepend(node('p', `Observed ${data.observed_at}. ${data.source}`),
                   node('p', `${data.python_tls}; ${data.openssl_cli}`));
  suiteResults.replaceChildren(fragment);
  const passed = all.filter(row => row.status === 'PASS').length;
  suiteState.textContent = `${passed}/${all.length} PASS · ${all.filter(r => r.status === 'FAIL').length} FAIL · ${all.filter(r => r.status === 'ERROR').length} ERROR`;
  suiteState.className = passed === all.length ? 'pass' : 'error';
}
suiteButton.addEventListener('click', async () => {
  suiteButton.disabled = true;
  suiteState.textContent = 'Running the complete fixed lab suites… (maximum 180 seconds)';
  suiteState.className = '';
  suiteResults.replaceChildren();
  try {
    const response = await fetch('https://mqtt.dynamicdevices.co.uk:8090/api/tests', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}',
      credentials: 'omit', cache: 'no-store', signal: AbortSignal.timeout(195000)
    });
    const raw = await response.text();
    if (new TextEncoder().encode(raw).length > 262144) throw Error('Oversized result');
    if (response.status === 429) throw Error('Lab busy or rate-limited; retry after 60 seconds');
    const data = JSON.parse(raw);
    if (!response.ok) throw Error(data.error || `HTTP ${response.status}`);
    renderSuite(data);
  } catch (error) {
    suiteState.textContent = `UNAVAILABLE · ${error.message}. No result is a pass. Browser TLS/CORS/network errors do not prove a successful negative test.`;
    suiteState.className = 'error';
  } finally {
    suiteButton.disabled = false;
  }
});
