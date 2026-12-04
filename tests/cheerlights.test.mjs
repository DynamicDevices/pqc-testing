// SPDX-License-Identifier: MIT. Assisted-by: Briar. Synthetic sockets, no network.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {randomUUID} from 'node:crypto';

function fixture() {
  const ids = ['join','leave','send','connection','connection-state','colour-caption','colour','colour-preview','shared-colour'];
  const elements = Object.fromEntries(ids.map(id => [id, {value:'red',style:{},dataset:{},textContent:'',disabled:true,listeners:{},
    addEventListener(name, callback) { this.listeners[name] = callback; },
    replaceChildren(child) { this.textContent = child.textContent; }}]));
  let connection; const timers = new Map(); let timer = 0; const windowEvents = {};
  class Socket {
    static OPEN = 1;
    constructor(url, protocol) { assert.equal(url,'wss://mqtt.dynamicdevices.co.uk:8891/mqtt'); assert.equal(protocol,'mqtt'); this.readyState=1; this.protocol=protocol; this.sent=[]; connection=this; }
    send(data) { this.sent.push(data); }
    close() { this.readyState=3; }
  }
  const context = vm.createContext({document:{getElementById:id=>elements[id],createElement:()=>({})},
    window:{addEventListener(name,fn){windowEvents[name]=fn;}},TextEncoder,TextDecoder,Uint8Array,ArrayBuffer,WebSocket:Socket,
    crypto:{randomUUID},setTimeout:(fn,delay)=>{const id=++timer;timers.set(id,{fn:()=>{timers.delete(id);fn();},delay});return id;},clearTimeout:id=>timers.delete(id)});
  vm.runInContext(fs.readFileSync(new URL('../site/cheerlights/cheerlights.js',import.meta.url),'utf8'), context);
  const deliver = bytes => connection.onmessage({data:new Uint8Array(bytes).buffer});
  const connect = () => { elements.join.listeners.click(); connection.onopen(); deliver([0x20,2,0,0]); deliver([0x90,3,0,1,0]); };
  const publication = colour => { const body=[0,11,...new TextEncoder().encode('cheerlights'+colour)]; return [0x30,body.length,...body]; };
  return {elements,timers,windowEvents,connect,deliver,publication,get socket(){return connection;}};
}
test('public login joins exact shared topic and receives other people’s colours', () => {
  const f=fixture();f.connect();
  const login = new TextDecoder().decode(f.socket.sent[0]);
  assert.match(login,/pqc-demo/); assert.match(login,/public-pqc-demo/);
  assert.match(new TextDecoder().decode(f.socket.sent[1]),/cheerlights\x00$/);
  assert.equal(f.elements.send.disabled,false);
  f.deliver(f.publication('blue'));
  assert.equal(f.elements['colour-preview'].style.backgroundColor,'#0000ff');
  assert.match(f.elements.connection.textContent,/shared colour/);
  f.deliver(f.publication('pink'));
  assert.equal(f.elements['colour-preview'].textContent,'pink');
  assert.equal(f.socket.readyState,1);
});
test('send is non-retained and waits for shared channel echo', () => {
  const f=fixture();f.connect(); f.elements['shared-colour'].listeners.submit({preventDefault(){}});
  const sent=f.socket.sent.at(-1);assert.equal(sent[0],0x30);
  assert.equal(f.elements['colour-preview'].style.backgroundColor,undefined);
  assert.equal(f.elements.send.disabled,true);f.deliver(sent);
  assert.equal(f.elements.send.disabled,false);assert.equal(f.elements['colour-preview'].textContent,'red');
});
test('untrusted colours cannot inject HTML or set arbitrary CSS', () => {
  const f=fixture();f.connect();for(const payload of ['<img src=x onerror=alert(1)>','__proto__','RED']) f.deliver(f.publication(payload));
  assert.equal(f.elements['colour-preview'].style.backgroundColor,undefined);
  f.deliver(f.publication('green'));assert.equal(f.elements['colour-preview'].textContent,'green');
});
test('fragmented incoming packets reassemble and oversized messages disconnect', () => {
  const f=fixture();f.connect();const message=f.publication('cyan');f.deliver(message.slice(0,5));f.deliver(message.slice(5));
  assert.equal(f.elements['colour-preview'].textContent,'cyan');f.deliver([0x30,0x81,0x04]);
  assert.equal(f.socket.readyState,3);assert.equal(f.elements.join.disabled,false);assert.equal(f.timers.size,0);
});
test('failed login and network failure remain failures, with no older endpoint fallback', () => {
  const f=fixture();f.elements.join.listeners.click();f.socket.onopen();f.deliver([0x20,2,0,5]);
  assert.equal(f.socket.readyState,3);assert.equal(f.elements.send.disabled,true);assert.equal(f.elements.connection.className,'error');
  f.elements.join.listeners.click();f.socket.onerror();assert.equal(f.socket.readyState,3);
  assert.doesNotMatch(fs.readFileSync(new URL('../site/cheerlights/cheerlights.js',import.meta.url),'utf8'),/:8892|localStorage|sessionStorage|innerHTML/);
});
test('keepalive needs a reply, visits expire, and leave cleans timers', () => {
  const f=fixture();f.connect();let ping=[...f.timers.values()].find(x=>x.delay===15000);ping.fn();
  assert.equal(f.socket.sent.at(-1)[0],0xc0);f.deliver([0xd0,0]);
  const end=[...f.timers.values()].find(x=>x.delay===300000);end.fn();
  assert.equal(f.socket.readyState,3);assert.equal(f.timers.size,0);
  const g=fixture();g.connect();g.elements.leave.listeners.click();assert.equal(g.socket.readyState,3);assert.equal(g.timers.size,0);
});
test('independent tabs use distinct CONNECT client IDs and both receive broadcasts', () => {
  const a=fixture(), b=fixture();a.connect();b.connect();
  const clientId=f=>{
    const bytes=f.socket.sent[0]; let at=1;while(bytes[at++]&128){} at+=10;
    const length=(bytes[at]<<8)|bytes[at+1];return new TextDecoder().decode(bytes.slice(at+2,at+2+length));
  };
  assert.match(clientId(a),/^dd-colour-[0-9a-f-]{36}$/);assert.notEqual(clientId(a),clientId(b));
  for(const f of [a,b]) { f.deliver(f.publication('red'));assert.equal(f.elements['connection-state'].textContent,'Connected');assert.equal(f.elements['colour-preview'].dataset.live,'true'); }
});
test('all disconnection paths clear the connected badge and mark the colour as stale', () => {
  const actions=[f=>f.elements.leave.listeners.click(),f=>f.socket.onclose(),f=>f.socket.onerror(),
    f=>f.windowEvents.offline(),f=>f.windowEvents.pagehide(),
    f=>[...f.timers.values()].find(x=>x.delay===300000).fn(),
    f=>{[...f.timers.values()].find(x=>x.delay===15000).fn();[...f.timers.values()].find(x=>x.delay===15000).fn();}];
  for(const action of actions) {
    const f=fixture();f.connect();f.deliver(f.publication('blue'));action(f);
    assert.equal(f.elements['connection-state'].textContent,'Disconnected');
    assert.equal(f.elements['connection-state'].className,'disconnected');
    assert.equal(f.elements['colour-preview'].dataset.live,'false');assert.match(f.elements['colour-caption'].textContent,/Not live/);
    assert.equal(f.elements.send.disabled,true);assert.equal(f.elements.join.disabled,false);assert.equal(f.timers.size,0);
    f.elements.join.listeners.click();assert.equal(f.elements['connection-state'].textContent,'Connecting');
    assert.equal(f.elements['colour-preview'].dataset.live,'false');
  }
});
