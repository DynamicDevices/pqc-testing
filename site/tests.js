/* SPDX-License-Identifier: MIT. Assisted-by: Briar. No dependencies or telemetry. */
'use strict';
const endpoint='mqtt.dynamicdevices.co.uk';
const utf8=new TextEncoder(), text=new TextDecoder('utf-8',{fatal:true});
function show(id,message,state=''){const out=document.getElementById(id);out.textContent=message;out.className=state;}
function join(...arrays){const result=new Uint8Array(arrays.reduce((n,a)=>n+a.length,0));let at=0;for(const a of arrays){result.set(a,at);at+=a.length;}return result;}
function string(value){const bytes=utf8.encode(value);if(bytes.length>4096)throw Error('Input too long');return join([bytes.length>>8,bytes.length&255],bytes);}
function packet(tag,body){let n=body.length,remaining=[];do{let b=n%128;n=Math.floor(n/128);remaining.push(b|(n?128:0));}while(n);return join([tag],remaining,body);}
document.getElementById('https').addEventListener('click',async function(){
 this.disabled=true;show('https-result','Running…');
 try{const response=await fetch(`https://${endpoint}:8091/health.json`,{credentials:'omit',cache:'no-store',signal:AbortSignal.timeout(10000)});if(!response.ok)throw Error('HTTP response failed');const data=await response.json();if(data.marker!=='DD PQC browser lab')throw Error('Unexpected response');show('https-result','PASS · HTTPS Ajax returned the expected JSON.\nConfigured policy: TLS 1.3 / X25519MLKEM768; classical public-CA authentication.\nJavaScript cannot independently inspect TLS negotiation.','pass');}
 catch{show('https-result','ERROR · HTTPS delivery failed. Network, certificate, algorithm or CORS errors require investigation; this is not proof of an expected PQC rejection.','error');}finally{this.disabled=false;}
});
document.getElementById('mqtt').addEventListener('submit',function(event){
 event.preventDefault();const button=this.querySelector('button');button.disabled=true;
 const field=document.getElementById('password');let password=field.value;
 const topic='lab/browser/pqc-demo/'+crypto.randomUUID(),message='DD browser round trip '+crypto.randomUUID();
 let socket,buffer=new Uint8Array(),stage=0,finished=false;
 const finish=(ok,message)=>{if(finished)return;finished=true;clearTimeout(timer);password='';button.disabled=false;show('mqtt-result',message,ok?'pass':'error');if(socket){if(socket.readyState===WebSocket.OPEN)socket.send(packet(0xe0,[]));socket.close();}};
 const timer=setTimeout(()=>finish(false,'ERROR · WebSocket/MQTT test exceeded its 10-second deadline.'),10000);
 show('mqtt-result','Connecting directly to Mosquitto…');
 try{
  socket=new WebSocket(`wss://${endpoint}:8892/mqtt`,'mqtt');socket.binaryType='arraybuffer';
  socket.onopen=()=>{try{if(socket.protocol!=='mqtt')throw Error('Subprotocol');socket.send(packet(0x10,join(string('MQTT'),[4,0xc2,0,15],string('dd-web-'+crypto.randomUUID()),string('pqc-demo'),string(password))));password='';}catch{finish(false,'ERROR · MQTT connection setup failed.');}};
  socket.onerror=()=>finish(false,'ERROR · Browser WebSocket connection failed. The browser does not expose the TLS failure reason here.');
  socket.onclose=()=>{if(!finished)finish(false,'ERROR · Connection closed before exact delivery.');};
  socket.onmessage=event=>{try{
   if(!(event.data instanceof ArrayBuffer))throw Error('Binary transport required');buffer=join(buffer,new Uint8Array(event.data));if(buffer.length>65536)throw Error('Buffer limit');
   for(let processed=0;buffer.length && !finished;processed++){
    if(processed>=32)throw Error('Packet limit');let size=0,mult=1,at=1,b;
    do{if(at>=buffer.length)return;if(at>4)throw Error('Malformed length');b=buffer[at++];size+=(b&127)*mult;mult*=128;}while(b&128);
    if(size>4096)throw Error('Packet size');if(buffer.length<at+size)return;
    const tag=buffer[0],body=buffer.slice(at,at+size);buffer=buffer.slice(at+size);
    if(stage===0){if(tag!==0x20||body.length!==2||body[0]!==0||body[1]!==0)throw Error('Authentication refused');stage=1;socket.send(packet(0x82,join([0,1],string(topic),[0])));}
    else if(stage===1){if(tag!==0x90||body.length!==3||body[0]!==0||body[1]!==1||body[2]!==0)throw Error('Subscription refused');stage=2;socket.send(packet(0x30,join(string(topic),utf8.encode(message))));}
    else{if(tag!==0x30||body.length<2)throw Error('Unexpected publish');const n=(body[0]<<8)|body[1];if(n+2>body.length||text.decode(body.slice(2,2+n))!==topic||text.decode(body.slice(2+n))!==message)throw Error('Payload mismatch');finish(true,'PASS · Direct WSS / mqtt subprotocol / MQTT 3.1.1 / QoS 0.\nAuthenticated subscription and exact message round trip succeeded.\nConfigured hybrid PQC policy; classical public-CA authentication. TLS algorithms are not visible to JavaScript.');}
   }
  }catch{finish(false,'ERROR · MQTT authentication, subscription or exact-delivery check failed.');}};
 }catch{finish(false,'ERROR · Browser WebSocket setup failed.');}
});
