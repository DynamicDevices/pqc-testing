/* SPDX-License-Identifier: MIT. Assisted-by: Briar. Deliberately public lab login. */
'use strict';
(() => {
  const topic = 'cheerlights';
  const colours = {red:'#ff0000',green:'#008000',blue:'#0000ff',cyan:'#00ffff',white:'#ffffff',oldlace:'#fdf5e6',magenta:'#ff00ff',yellow:'#ffff00',orange:'#ffa500',pink:'#ffc0cb',purple:'#800080'};
  const encoder = new TextEncoder(), decoder = new TextDecoder('utf-8', {fatal:true});
  const el = id => document.getElementById(id);
  let socket, stage = 0, buffer, deadline, pingTimer, lifetime, waitingForPong, pending;
  const join = (...arrays) => {
    const bytes = new Uint8Array(arrays.reduce((sum, a) => sum + a.length, 0));
    let at = 0; for (const array of arrays) { bytes.set(array, at); at += array.length; } return bytes;
  };
  const string = value => { const bytes = encoder.encode(value); return join([bytes.length >> 8, bytes.length & 255], bytes); };
  const packet = (tag, body) => {
    let n = body.length; const size = [];
    do { let byte = n % 128; n = Math.floor(n / 128); size.push(byte | (n ? 128 : 0)); } while (n);
    return join([tag], size, body);
  };
  const status = (message, error = false) => { el('connection').textContent = message; el('connection').className = error ? 'error' : ''; };
  const connectionState = value => {
    el('connection-state').textContent = value;
    el('connection-state').className = value.toLowerCase();
  };
  function leave(message, error = false) {
    clearTimeout(deadline); clearTimeout(pingTimer); clearTimeout(lifetime);
    const previous = socket; socket = null; stage = 0; pending = null;
    if (previous) { previous.onclose = previous.onerror = previous.onmessage = previous.onopen = null; try { if (previous.readyState === WebSocket.OPEN) previous.send(packet(0xe0, [])); } catch { /* Already lost; still close and clear the controls. */ } previous.close(); }
    connectionState('Disconnected'); el('colour-preview').dataset.live = 'false';
    el('colour-caption').textContent = 'Not live — join to receive colour changes. Any colour shown is the last received colour.';
    el('join').disabled = false; el('leave').disabled = true; el('send').disabled = true; status(message, error);
  }
  function ping() {
    if (!socket || stage !== 2) return;
    if (waitingForPong) { leave('The connection stopped responding. Please join again.', true); return; }
    try { socket.send(packet(0xc0, [])); waitingForPong = true; pingTimer = setTimeout(ping, 15000); }
    catch { leave('The connection was lost. Please join again.', true); }
  }
  function receive(event) {
    try {
      if (!(event.data instanceof ArrayBuffer)) throw Error('Binary messages required');
      buffer = join(buffer, new Uint8Array(event.data)); if (buffer.length > 8192) throw Error('Buffer limit');
      for (let count = 0; buffer.length; count++) {
        if (count >= 32) throw Error('Packet limit');
        let size = 0, multiple = 1, at = 1, byte;
        do { if (at >= buffer.length) return; if (at > 4) throw Error('Length'); byte = buffer[at++]; size += (byte & 127) * multiple; multiple *= 128; } while (byte & 128);
        if (size > 512) throw Error('Packet too large'); if (buffer.length < at + size) return;
        const tag = buffer[0], body = buffer.slice(at, at + size); buffer = buffer.slice(at + size);
        if (stage === 0) {
          if (tag !== 0x20 || body.length !== 2 || body[0] !== 0 || body[1] !== 0) throw Error('Login refused');
          stage = 1; socket.send(packet(0x82, join([0, 1], string(topic), [0])));
        } else if (stage === 1) {
          if (tag !== 0x90 || body.length !== 3 || body[0] !== 0 || body[1] !== 1 || body[2] !== 0) throw Error('Subscription refused');
          stage = 2; clearTimeout(deadline); el('send').disabled = false;
          connectionState('Connected');
          status('You’re connected! Pick a colour, or wait for someone else to send one.');
          lifetime = setTimeout(() => leave('Your five-minute visit has ended. Join again whenever you like.'), 300000);
          pingTimer = setTimeout(ping, 15000);
        } else if (tag === 0xd0 && body.length === 0) { waitingForPong = false; }
        else {
          if (tag !== 0x30 || body.length < 2) throw Error('Unexpected message');
          const n = (body[0] << 8) | body[1];
          if (n + 2 > body.length || decoder.decode(body.slice(2, 2 + n)) !== topic) throw Error('Wrong topic');
          const colour = decoder.decode(body.slice(2 + n));
          if (!Object.hasOwn(colours, colour)) { status('Someone sent an unrecognised colour. Waiting for the next one.'); continue; }
          const preview = el('colour-preview'); preview.style.backgroundColor = colours[colour];
          preview.dataset.live = 'true'; el('colour-caption').textContent = 'Live colour — received from the shared channel.';
          const label = document.createElement('span'); label.textContent = colour === 'oldlace' ? 'Old lace' : colour; preview.replaceChildren(label);
          if (pending === colour) { clearTimeout(deadline); pending = null; el('send').disabled = false; status('The colour came back from the shared channel. Everyone subscribed can receive it.'); }
          else status('A shared colour just arrived!');
        }
      }
    } catch { leave('We couldn’t safely read the channel’s messages. Please join again.', true); }
  }
  el('join').addEventListener('click', () => {
    if (socket) return;
    el('join').disabled = true; el('leave').disabled = false;
    buffer = new Uint8Array(); stage = 0; waitingForPong = false; pending = null;
    connectionState('Connecting'); el('colour-preview').dataset.live = 'false';
    el('colour-caption').textContent = 'Waiting for a new colour from this visit. Any colour shown is from an earlier visit.';
    status('Joining the PQC colour channel…');
    deadline = setTimeout(() => leave('We couldn’t connect in time. See “Can’t connect yet?” below.', true), 10000);
    try {
      socket = new WebSocket('wss://mqtt.dynamicdevices.co.uk:8891/mqtt', 'mqtt'); socket.binaryType = 'arraybuffer';
      socket.onopen = () => {
        try {
          if (socket.protocol !== 'mqtt') throw Error('Wrong protocol');
          socket.send(packet(0x10, join(string('MQTT'), [4, 0xc2, 0, 45], string('dd-colour-' + crypto.randomUUID()), string('pqc-demo'), string('public-pqc-demo'))));
        } catch { leave('We couldn’t join the channel. Please try again.', true); }
      };
      socket.onmessage = receive;
      socket.onerror = () => leave('We couldn’t make the secure connection. Open the “secure lab connection check” link below to see the browser’s error; then follow the connection help.', true);
      socket.onclose = () => leave('The connection closed. Please join again.', true);
    } catch { leave('This browser couldn’t start the connection. See the help below.', true); }
  });
  el('leave').addEventListener('click', () => leave('You’ve left the colour channel. Come back any time.'));
  el('shared-colour').addEventListener('submit', event => {
    event.preventDefault(); const colour = el('colour').value;
    if (stage !== 2 || !socket || pending || !Object.hasOwn(colours, colour)) return;
    try {
      pending = colour; el('send').disabled = true; socket.send(packet(0x30, join(string(topic), encoder.encode(colour))));
      status('Sending your colour…'); deadline = setTimeout(() => leave('Your colour didn’t come back in time. Please join again.', true), 10000);
    } catch { leave('We couldn’t send that colour. Please join again.', true); }
  });
  window.addEventListener('pagehide', () => leave('You’ve left the colour channel.'));
  window.addEventListener('offline', () => { if (socket) leave('Your browser is offline. Please join again when you’re back online.', true); });
})();
