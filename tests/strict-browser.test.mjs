// SPDX-License-Identifier: MIT. Assisted-by: Briar. Synthetic transport only.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

for (const username of ['fixture-user', 'pqc-demo']) test(`Core round trip for ${username} uses its allowed topic, strict WSS and exact delivery`, () => {
  const ids = ['https','https-result','mqtt','mqtt-result','username','password','colour','colour-preview'];
  const elements = Object.fromEntries(ids.map(id => [id, {value:'',textContent:'',style:{},listeners:{},
    addEventListener(name, callback) { this.listeners[name]=callback; },
    querySelector() { return this.button ??= {}; }}]));
  elements.username.value=username;elements.password.value='synthetic-only-password';elements.colour.value='red';
  let connection;
  class Socket {
    static OPEN=1;
    constructor(url, protocol) { assert.equal(url,'wss://mqtt.dynamicdevices.co.uk:8891/mqtt'); assert.equal(protocol,'mqtt'); this.readyState=1;this.protocol=protocol;this.sent=[];connection=this; }
    send(data) { this.sent.push(data); }
    close() { this.readyState=3; }
  }
  const context=vm.createContext({document:{getElementById:id=>elements[id]??null},
    TextEncoder,TextDecoder,Uint8Array,ArrayBuffer,WebSocket:Socket,
    crypto:{randomUUID:()=> 'synthetic-id'},setTimeout:()=>1,clearTimeout:()=>{}});
  vm.runInContext(fs.readFileSync(new URL('../site/tests.js',import.meta.url),'utf8'),context);
  elements.mqtt.listeners.submit.call(elements.mqtt,{preventDefault(){}});
  assert.equal(elements.password.value,'');
  assert.equal(elements['colour-preview'].style.backgroundColor,undefined);
  connection.onopen();
  const deliver=bytes=>connection.onmessage({data:new Uint8Array(bytes).buffer});
  deliver([0x20,2,0,0]);deliver([0x90,3,0,1,0]);
  const publication=connection.sent.at(-1);
  assert.equal(publication[0],0x30); // QoS0, no RETAIN.
  const topic = username === 'pqc-demo' ? 'lab/browser/pqc-demo/synthetic-id' : 'lab/pqc-browser/synthetic-id';
  assert.ok(new TextDecoder().decode(publication).includes(topic));
  assert.equal(elements['colour-preview'].style.backgroundColor,undefined);
  deliver(publication);
  assert.equal(elements['colour-preview'].style.backgroundColor,'#ff0000');
  assert.match(elements['mqtt-result'].textContent,/^PASS/);
  assert.doesNotMatch(elements['mqtt-result'].textContent,/synthetic-only-password/);
  assert.equal(connection.readyState,3);
});
