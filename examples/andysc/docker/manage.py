#!/usr/bin/env python3
# SPDX-License-Identifier: MIT. Assisted-by: Briar.
"""Non-root bootstrap, process supervision and explicit local acceptance."""
import json
import os
from pathlib import Path
import re
import secrets
import signal
import ssl
import subprocess
import sys
import time
from urllib.parse import urlsplit

STATE = Path('/state')
AUTHORITY = Path('/authority')

def command(*args):
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
    if result.returncode:
        raise RuntimeError(f'{args[0]} failed (exit {result.returncode}); no secrets printed')
    return result.stdout

def bootstrap(host, origins):
    if not re.fullmatch(r'(?=.{1,253}$)[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?', host):
        raise ValueError('Use a DNS hostname, not a URL, IP literal, port or shell expression')
    if any(not label or len(label)>63 or label.startswith('-') or label.endswith('-') for label in host.split('.')):
        raise ValueError('Invalid DNS hostname')
    allowed = set(origins.split(','))
    allowed.add(f'https://{host}:8090')
    for origin in allowed:
        uri = urlsplit(origin)
        if uri.scheme != 'https' or not uri.hostname or uri.username or uri.password or uri.path or uri.query or uri.fragment:
            raise ValueError('Origins must be exact HTTPS scheme://host[:port], comma-separated; no paths or wildcards')
    if any(STATE.iterdir()) or any(AUTHORITY.iterdir()):
        raise RuntimeError('State already exists; refusing to replace keys. Reuse it with up. See renewal/reset instructions.')
    os.umask(0o077)
    ca_key = AUTHORITY/'ca-key.pem'
    leaf_key = STATE/'server-key.pem'
    command('openssl','genpkey','-algorithm','ML-DSA-65','-out',str(ca_key))
    command('openssl','req','-new','-x509','-key',str(ca_key),'-out',str(STATE/'ca.pem'),'-days','365',
            '-subj','/CN=CheerLightsQ independent lab CA','-addext','basicConstraints=critical,CA:TRUE,pathlen:0',
            '-addext','keyUsage=critical,keyCertSign,cRLSign')
    command('openssl','genpkey','-algorithm','ML-DSA-65','-out',str(leaf_key))
    csr=STATE/'server.csr'
    command('openssl','req','-new','-key',str(leaf_key),'-out',str(csr),'-subj',f'/CN={host}')
    ext=STATE/'server.ext'
    sans = f'DNS:{host}' + (',DNS:localhost' if host != 'localhost' else '')
    ext.write_text(f'basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectAltName={sans}\n')
    command('openssl','x509','-req','-in',str(csr),'-CA',str(STATE/'ca.pem'),'-CAkey',str(ca_key),
            '-set_serial',str(secrets.randbits(128) or 1),'-days','30','-extfile',str(ext),'-out',str(STATE/'server.pem'))
    (STATE/'server-chain.pem').write_bytes((STATE/'server.pem').read_bytes()+(STATE/'ca.pem').read_bytes())
    csr.unlink();ext.unlink()
    adapter_password, test_password = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    (STATE/'adapter-password.txt').write_text(adapter_password+'\n')
    (STATE/'test-password.txt').write_text(test_password+'\n')
    passwd=STATE/'mosquitto.passwd'
    passwd.write_text(f'colour-gateway:{adapter_password}\npqc-test:{test_password}\npqc-demo:public-pqc-demo\n')
    command('mosquitto_passwd','-U',str(passwd))
    (STATE/'config.json').write_text(json.dumps({'hostname':host,'allowed_origins':sorted(allowed)},indent=2)+'\n')
    print('Generated independent ML-DSA-65 CA and 30-day server certificate. No passwords displayed.')
    print(command('openssl','x509','-in',str(STATE/'ca.pem'),'-noout','-fingerprint','-sha256').decode().strip())
    print('CA signing key remains in the bootstrap-only authority volume; it is NOT mounted into the running lab.')

def config():
    return json.loads((STATE/'config.json').read_text())

def health():
    from transport_test import TLS, group_check
    # Mosquitto 2 can create an implicit default listener if listener-specific
    # directives (notably max_qos) precede the first explicit listener.
    # Inspect real sockets; Docker EXPOSE is not a listener/security check.
    listeners=set()
    for path in ('/proc/net/tcp','/proc/net/tcp6'):
        for line in Path(path).read_text().splitlines()[1:]:
            fields=line.split()
            address,port=fields[1].split(':')
            if fields[3]=='0A' and set(address)=={'0'}:listeners.add(int(port,16))
    if listeners!={8090,8890,8891}:
        raise RuntimeError(f'Unexpected wildcard TCP listeners: {sorted(listeners)}')
    host=config()['hostname']
    with TLS(8090, STATE/'ca.pem',hostname=host) as client:
        group_check(client,'X25519MLKEM768')
        client.write(b'GET / HTTP/1.0\r\nHost: localhost\r\n\r\n')
        if b'200' not in client.read().split(b'\r\n',1)[0]:
            raise RuntimeError('HTTPS unhealthy')

def serve():
    config()  # Fail before launching anything if init was not completed.
    children=[]
    stopping=False
    def stop(signum=None,frame=None):
        nonlocal stopping
        stopping=True
        for child in children:
            if child.poll() is None:child.terminate()
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    try:
        for argv in [('/usr/sbin/mosquitto','-c','/app/mosquitto.conf'),
                     ('python3','/app/adapter.py'),
                     ('/usr/sbin/nginx','-c','/app/nginx.conf','-g','daemon off;')]:
            children.append(subprocess.Popen(argv))
        while not stopping:
            if any(child.poll() is not None for child in children):
                raise RuntimeError('A lab component exited; stopping the whole container')
            time.sleep(.25)
    finally:
        stop()
        end=time.monotonic()+10
        for child in children:
            try:child.wait(timeout=max(.1,end-time.monotonic()))
            except subprocess.TimeoutExpired:child.kill();child.wait()

def versions():
    print(command('openssl','version').decode().strip())
    print('Python ssl:',ssl.OPENSSL_VERSION)
    print(command('dpkg-query','-W','-f=${Package} ${Version}\n','nginx','mosquitto','libssl3t64').decode().strip())

def acceptance():
    import adapter_test
    from server_test import report
    from datetime import datetime, timezone
    # localhost is an explicit SAN on this independent lab certificate; these
    # controls use real CA/name checks, with no DNS or TLS monkeypatching.
    health()
    result=subprocess.run(['python3','/app/protocol_tests.py','--host','localhost',
        '--cafile','/state/ca.pem','--username','pqc-test','--password-file','/state/test-password.txt','--json'],
        capture_output=True,text=True,timeout=120)
    if not result.stdout.strip():raise RuntimeError('Protocol runner failed before producing evidence')
    protocol=json.loads(result.stdout)
    report(protocol['tests'],endpoints=protocol['endpoints'],environment=protocol['environment'])
    api_result=adapter_test.main()
    evidence={'timestamp':datetime.now(timezone.utc).isoformat(),
              'subjectImageId':os.environ.get('PQC_IMAGE_ID','unknown'),
              'protocol':protocol,'adapter':adapter_test.LAST_ROWS,
              'passed':result.returncode==0 and api_result==0}
    Path('/tmp/acceptance.json').write_text(json.dumps(evidence,indent=2)+'\n')
    return int(not evidence['passed'])

if __name__=='__main__':
    try:
        action=sys.argv[1] if len(sys.argv)>1 else 'serve'
        if action=='init':bootstrap(sys.argv[2],sys.argv[3])
        elif action=='serve':serve()
        elif action=='health':health()
        elif action=='ca':sys.stdout.write((STATE/'ca.pem').read_text())
        elif action=='versions':versions()
        elif action=='test':
            # Negative probes must be able to OFFER TLS1.2/classical algorithms.
            # Do not inherit the SERVER-only strict policy into the test client:
            # that fails locally before sending ClientHello, proving nothing.
            # The running Nginx/broker/adapter policy is entirely unchanged.
            environment=dict(os.environ,OPENSSL_CONF='/etc/ssl/openssl.cnf')
            os.execvpe('python3',['python3','-c','import manage; raise SystemExit(manage.acceptance())'],environment)
        else:raise ValueError('Unknown action')
    except Exception as error:
        print(f'Lab operation failed: {error}',file=sys.stderr)
        sys.exit(1)
