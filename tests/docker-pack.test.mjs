// SPDX-License-Identifier: MIT. Assisted-by: Briar. Syntax/contract, no browser.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const root=new URL('../examples/andysc/docker/www/',import.meta.url);
test('both Docker UI examples have valid scripts, with separate HTTP and MQTT roles',()=>{
  for(const name of ['cheerlights','direct']){
    const html=fs.readFileSync(new URL(name+'/index.html',root),'utf8');
    for(const script of html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/g))new vm.Script(script[1]);
    if(name==='cheerlights'){
      assert.match(html,/const webhookUrl = '\/api\/cheerlights';/);
      assert.doesNotMatch(html,/public-pqc-demo|colour-gateway|new WebSocket/);
    }else{
      assert.match(html,/new WebSocket/);assert.match(html,/crypto.randomUUID/);
      assert.match(html,/connection-state/);assert.match(html,/public-pqc-demo/);
    }
  }
});
