#!/usr/bin/env python3
# SPDX-License-Identifier: MIT. Assisted-by: Briar.
"""Real local CA-verified HTTPS-to-MQTTS acceptance, including failure controls."""
import http.client
import json
from pathlib import Path
import ssl
from transport_test import TLS, group_check, mqtt_connect, packet, send, string, require
LAST_ROWS=[]

def request(method,path='/api/cheerlights',body=None,origin='https://stanford-clark.com',headers=None):
    context=ssl.create_default_context(cafile='/state/ca.pem')
    context.minimum_version=context.maximum_version=ssl.TLSVersion.TLSv1_3
    client=http.client.HTTPSConnection('localhost',8090,context=context,timeout=15)
    fields={'Content-Type':'application/json'}
    if origin:fields['Origin']=origin
    if headers:fields.update(headers)
    try:
        client.request(method,path,body=body,headers=fields)
        response=client.getresponse();data=response.read(65536)
        return response.status,dict((k.lower(),v) for k,v in response.getheaders()),data
    finally:client.close()

def main():
    rows=[]
    def check(name,callback):
        try:callback();rows.append((name,'PASS'))
        except Exception as error:rows.append((name,'FAIL'));print(f'FAIL {name}: {type(error).__name__}: {error}')
    def preflight():
        status,headers,_=request('OPTIONS',headers={'Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'content-type'})
        require(status==200 and headers.get('access-control-allow-origin')=='https://stanford-clark.com','CORS preflight not accepted')
        require(headers.get('access-control-allow-headers','').lower()=='content-type','Missing JSON CORS header')
    check('Allowed-origin JSON preflight',preflight)
    def deliver():
        with TLS(8890,Path('/state/ca.pem')) as sub:
            group_check(sub,'X25519MLKEM768')
            require(mqtt_connect(sub,{'username':'pqc-demo','password':'public-pqc-demo'},'api-observer')==0,'Observer refused')
            send(sub,0x82,b'\x00\x01\x00'+string('cheerlights')+b'\x00')
            require(packet(sub)==(0x90,b'\x00\x01\x00\x00'),'Subscription refused')
            status,headers,data=request('POST',body=b'{"colour":"purple"}')
            require(status==200 and json.loads(data)['success']==1,'POST not acknowledged')
            require(headers.get('access-control-allow-origin')=='https://stanford-clark.com','Actual POST lacks CORS')
            tag,body=packet(sub);size=int.from_bytes(body[:2],'big')
            require(tag==0x30 and body[2:2+size]==b'cheerlights' and body[2+size:]==b'\x00purple','Adapter did not reach independent subscriber')
            send(sub,0xe0,b'')
    check('HTTPS JSON -> broker acknowledgement -> independent MQTTS colour delivery',deliver)
    def expected(status_expected,method='POST',**kwargs):
        status,headers,data=request(method,**kwargs)
        require(status==status_expected,f'Expected HTTP{status_expected}, got {status}')
        if status_expected!=404:require(json.loads(data)['success']==0,'Error did not match existing UI contract')
        return headers
    check('Invalid colour rejected',lambda:expected(400,body=b'{"colour":"infrared"}'))
    check('Arbitrary topic/destination rejected',lambda:expected(400,body=b'{"colour":"red","topic":"other"}'))
    check('Malformed JSON rejected',lambda:expected(400,body=b'{'))
    check('Wrong content type rejected',lambda:expected(415,body=b'colour=red',headers={'Content-Type':'text/plain'}))
    def denied_origin():
        headers=expected(403,body=b'{"colour":"red"}',origin='https://unrelated.invalid')
        require('access-control-allow-origin' not in headers,'Unrelated origin was allowed')
    check('Unlisted origin rejected',denied_origin)
    check('GET cannot change colours',lambda:expected(405,method='GET'))
    def unchanged_html():
        status,headers,body=request('GET',path='/cheerlights/')
        require(status==200 and b"const webhookUrl = '/api/cheerlights';" in body,'Missing one-line HTML adaptation')
        require(b'public-pqc-demo' not in body and b'colour-gateway' not in body and b'new WebSocket' not in body,'MQTT moved into Andy HTML')
    check('HTTP example has no MQTT credentials or browser MQTT client',unchanged_html)
    def throttle():
        seen=False
        for _ in range(20):
            status,headers,body=request('POST',body=b'{"colour":"green"}')
            if status==429:
                require('retry-after' in headers,'Missing Retry-After');seen=True;break
            require(status==200,'Unexpected error before rate limit')
        require(seen,'Rate limiter did not reject burst')
    check('Public colour endpoint rate limit returns HTTP429',throttle)
    LAST_ROWS[:]=[{'test':name,'status':status} for name,status in rows]
    for name,status in rows:print(f'{status:4} {name}')
    passed=sum(status=='PASS' for _,status in rows)
    print(f'Adapter: {passed}/{len(rows)} passed. HTTP200/success1 means broker acknowledgement, not physical LEDs.')
    return int(passed!=len(rows))

if __name__=='__main__':raise SystemExit(main())
