#!/usr/bin/env python3
# SPDX-License-Identifier: MIT. Assisted-by: Briar.
"""Fixed-colour HTTP-to-MQTTS adapter, reachable only through Nginx's Unix socket.

Public colour control, not visitor authentication. CORS is not authentication.
No remote destination, credential or MQTT topic is accepted from a request.
"""
from collections import OrderedDict, deque
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import socketserver
import threading
import time

from transport_test import TLS, group_check, mqtt_connect, packet, send, string, require

STATE=Path('/state')
COLOURS=frozenset('red green blue cyan white oldlace magenta yellow orange pink purple'.split())

def parse_colour(raw):
    payload=json.loads(raw)
    if not isinstance(payload,dict) or set(payload)!={'colour'} or not isinstance(payload['colour'],str) or payload['colour'] not in COLOURS:
        raise ValueError('Choose one of the eleven lowercase colour names')
    return payload['colour']

def accepted_publication(tag,body):
    # MQTT5 PUBACK0x10 (No matching subscribers) is a SUCCESS reason, not a
    # delivery error. Both0x00 and0x10 mean the broker accepted the message.
    # Never treat0x80+ rejection reasons as success.
    return tag==0x40 and body[:2]==b'\x00\x01' and (len(body)==2 or body[2] in (0x00,0x10))

def publish(colour):
    config=json.loads((STATE/'config.json').read_text())
    credentials={'username':'colour-gateway','password':(STATE/'adapter-password.txt').read_text().strip()}
    with TLS(8890,STATE/'ca.pem',hostname=config['hostname']) as client:
        group_check(client,'X25519MLKEM768')
        require(mqtt_connect(client,credentials,secrets.token_hex(8))==0,'Broker login failed')
        send(client,0x32,string('cheerlights')+b'\x00\x01\x00'+colour.encode('ascii'))
        tag,body=packet(client)
        require(accepted_publication(tag,body),'Broker did not acknowledge publication')
        send(client,0xe0,b'')

class RateLimit:
    def __init__(self):self.lock=threading.Lock();self.clients=OrderedDict();self.all=deque()
    def allow(self,client):
        now=time.monotonic()
        with self.lock:
            while self.all and self.all[0]<now-60:self.all.popleft()
            history=self.clients.pop(client,deque())
            while history and history[0]<now-60:history.popleft()
            allowed=len(history)<12 and len(self.all)<60
            if allowed:history.append(now);self.all.append(now)
            self.clients[client]=history
            if len(self.clients)>256:self.clients.popitem(last=False)
            return allowed

LIMIT=RateLimit()
class Handler(BaseHTTPRequestHandler):
    server_version='CheerLightsQ'
    def setup(self):
        super().setup();self.connection.settimeout(12)
    def log_message(self,fmt,*args):
        # Never log request bodies, passwords or attacker-controlled headers.
        pass
    def reply(self,status,payload,origin=None):
        body=json.dumps(payload,separators=(',',':')).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Vary','Origin')
        if origin:self.send_header('Access-Control-Allow-Origin',origin)
        if status==429:self.send_header('Retry-After','10')
        if self.command=='OPTIONS' and status==200:
            self.send_header('Access-Control-Allow-Methods','POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers','Content-Type')
            self.send_header('Access-Control-Max-Age','300')
        self.end_headers();self.wfile.write(body)
    def allowed_origin(self):
        origin=self.headers.get('Origin')
        if origin and origin not in self.server.allowed_origins:
            self.reply(403,{'success':0,'message':'Origin not allowed'})
            return False,None
        return True,origin
    def do_OPTIONS(self):
        if self.path!='/api/cheerlights':return self.reply(404,{'success':0,'message':'Not found'})
        allowed,origin=self.allowed_origin()
        if not allowed:return
        if self.headers.get('Access-Control-Request-Method','POST')!='POST':
            return self.reply(405,{'success':0,'message':'Use POST'},origin)
        requested=self.headers.get('Access-Control-Request-Headers','content-type').lower().split(',')
        if any(header.strip()!='content-type' for header in requested):
            return self.reply(400,{'success':0,'message':'Only Content-Type is supported'},origin)
        self.reply(200,{'success':1},origin)
    def do_POST(self):
        if self.path!='/api/cheerlights':return self.reply(404,{'success':0,'message':'Not found'})
        allowed,origin=self.allowed_origin()
        if not allowed:return
        if self.headers.get('Content-Type','').split(';')[0].strip().lower()!='application/json':
            return self.reply(415,{'success':0,'message':'Use application/json'},origin)
        if self.headers.get('Transfer-Encoding'):
            return self.reply(400,{'success':0,'message':'Content-Length required'},origin)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=256:raise ValueError()
        except ValueError:return self.reply(413,{'success':0,'message':'Request must be 1 to 256 bytes'},origin)
        try:
            raw=self.rfile.read(length)
            if len(raw)!=length:raise ValueError()
            colour=parse_colour(raw)
        except (ValueError,UnicodeError):return self.reply(400,{'success':0,'message':'Invalid colour request'},origin)
        if not LIMIT.allow(self.headers.get('X-Real-IP','local')):
            return self.reply(429,{'success':0,'message':'Too many requests; please wait'},origin)
        try:publish(colour)
        except Exception:return self.reply(502,{'success':0,'message':'Secure broker delivery failed'},origin)
        self.reply(200,{'success':1,'colour':colour},origin)
    def do_GET(self):self.reply(405,{'success':0,'message':'Use POST'})

class UnixHTTP(socketserver.ThreadingMixIn,HTTPServer):
    address_family=__import__('socket').AF_UNIX
    daemon_threads=True
    allow_reuse_address=True
    def __init__(self,address,handler):
        self.slots=threading.BoundedSemaphore(4)
        super().__init__(address,handler,bind_and_activate=False)
        # HTTPServer.server_bind assumes an Internet address. Bind the Unix
        # socket directly and initialise only the fields needed by HTTP handlers.
        self.server_name='localhost';self.server_port=0
        socketserver.TCPServer.server_bind(self);self.server_activate()
    def process_request(self,request,address):
        if not self.slots.acquire(blocking=False):self.shutdown_request(request);return
        try:super().process_request(request,address)
        except BaseException:self.slots.release();raise
    def process_request_thread(self,request,address):
        try:super().process_request_thread(request,address)
        finally:self.slots.release()

def main():
    import os
    os.umask(0o077)
    path=Path('/run/cheerlights-api.sock')
    if path.exists():path.unlink()
    server=UnixHTTP(str(path),Handler)
    server.allowed_origins=set(json.loads((STATE/'config.json').read_text())['allowed_origins'])
    server.serve_forever()

if __name__=='__main__':main()
