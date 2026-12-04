#!/usr/bin/env python3
# SPDX-License-Identifier: MIT. Assisted-by: Briar.
"""Image-bound SPDX SBOM and CycloneDX CBOM; metadata only, never key/password values.

No vulnerability/FIPS assertion or exhaustive application crypto discovery.
Installed Debian packages, explicit app files and reviewed crypto scope only.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
from urllib.parse import quote
import uuid

def output(*args):return subprocess.check_output(args,text=True,timeout=20).strip()
def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path,value):path.write_text(json.dumps(value,indent=2)+'\n')
def main():
    image=os.environ.get('PQC_IMAGE_ID','')
    if not re.fullmatch(r'sha256:[a-f0-9]{64}',image):raise RuntimeError('Exact Docker image ID required')
    evidence=json.loads(Path('/tmp/acceptance.json').read_text())
    if evidence['subjectImageId']!=image or not evidence['passed']:
        raise RuntimeError('Successful acceptance evidence for this exact image is required; run docker.sh test')
    dest=Path('/tmp/boms');dest.mkdir(exist_ok=True)
    now=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    rows=[]
    for line in output('dpkg-query','-W','-f=${Package}\t${Version}\t${Architecture}\n').splitlines():
        name,version,arch=line.split('\t');rows.append((name,version,arch))
    packages=[];relations=[];files=[]
    root='SPDXRef-Image'
    packages.append({'SPDXID':root,'name':'cheerlightsq-lab','versionInfo':image,
        'downloadLocation':'NOASSERTION','filesAnalyzed':False,'licenseConcluded':'NOASSERTION',
        'licenseDeclared':'NOASSERTION','copyrightText':'NOASSERTION',
        'comment':'versionInfo is the Docker IMAGE CONFIG digest, not a registry manifest digest or a tar checksum.'})
    for name,version,arch in rows:
        ref='SPDXRef-Package-'+hashlib.sha256((name+':'+arch).encode()).hexdigest()[:20]
        purl=f'pkg:deb/debian/{quote(name,safe="")}@{quote(version,safe="")}?' + f'arch={arch}&distro=debian-13'
        packages.append({'SPDXID':ref,'name':name,'versionInfo':version,'downloadLocation':'NOASSERTION',
            'filesAnalyzed':False,'licenseConcluded':'NOASSERTION','licenseDeclared':'NOASSERTION',
            'copyrightText':'NOASSERTION','externalRefs':[{'referenceCategory':'PACKAGE-MANAGER','referenceType':'purl','referenceLocator':purl}]})
        relations.append({'spdxElementId':root,'relationshipType':'CONTAINS','relatedSpdxElement':ref})
    for path in sorted(Path('/app').rglob('*')):
        if not path.is_file() or '__pycache__' in path.parts:continue
        relative=str(path.relative_to('/app'))
        ref='SPDXRef-File-'+hashlib.sha256(relative.encode()).hexdigest()[:20]
        files.append({'SPDXID':ref,'fileName':'./'+relative,'checksums':[{'algorithm':'SHA256','checksumValue':digest(path)}],
                      'licenseConcluded':'NOASSERTION','copyrightText':'NOASSERTION'})
        relations.append({'spdxElementId':root,'relationshipType':'CONTAINS','relatedSpdxElement':ref})
    sbom={'spdxVersion':'SPDX-2.3','dataLicense':'CC0-1.0','SPDXID':'SPDXRef-DOCUMENT',
          'name':'CheerLightsQ Docker image SBOM','documentNamespace':'https://dynamicdevices.co.uk/spdx/'+str(uuid.uuid4()),
          'creationInfo':{'created':now,'creators':['Organization: Dynamic Devices','Tool: cheerlightsq-inventory-2']},
          'documentDescribes':[root],'packages':packages,'files':files,'relationships':relations,
          'comment':'Installed dpkg package inventory and explicit /app file hashes. Not complete OS-file hashing, resolved dependency edges, runtime-download/browser/CDN inventory, licence audit or vulnerability scan. Package licences are NOASSERTION, not assumed MIT.'}
    write(dest/'sbom.spdx.json',sbom)
    components=[]
    def prop(name,value):return {'name':'dd:'+name,'value':str(value)}
    def algorithm(ref,name,primitive,status,params=None):
        details={'primitive':primitive,'executionEnvironment':'software-plain-ram'}
        if params:details['parameterSetIdentifier']=params
        components.append({'type':'cryptographic-asset','bom-ref':ref,'name':name,
            'cryptoProperties':{'assetType':'algorithm','algorithmProperties':details},
            'properties':[prop('evidence-status',status)]})
    algorithm('alg:hybrid','X25519MLKEM768','combiner','observed TLS group0x11ec on HTTPS/MQTTS/WSS')
    algorithm('alg:kem','ML-KEM-768','kem','constituent of observed hybrid group; not separately instrumented','768')
    algorithm('alg:x25519','X25519','key-agree','classical constituent of observed hybrid group')
    algorithm('alg:mldsa','ML-DSA-65','signature','observed TLS handshake and generated public certificate signature','65')
    algorithm('alg:aes','AES-256-GCM','ae','observed TLS_AES_256_GCM_SHA384','256')
    algorithm('alg:hkdf','HKDF-SHA384','kdf','inferred from observed TLS1.3 ciphersuite; not separately instrumented')
    algorithm('alg:sha384','SHA-384','hash','inferred from observed TLS1.3 ciphersuite')
    algorithm('alg:sha256','SHA-256','hash','used for artifact hashes and public certificate fingerprints','256')
    algorithm('alg:sha1','SHA-1','hash','RFC6455 WebSocket Upgrade proof; NOT certificate authentication','160')
    password_format=Path('/state/mosquitto.passwd').read_text().split(':',1)[1].split('$',2)[1]
    if password_format=='7':
        algorithm('alg:password','PBKDF2-HMAC-SHA512','kdf','Mosquitto $7$ password-file format; password/hash values omitted')
    libraries={name:version for name,version,_ in rows if name in ('openssl','libssl3t64','mosquitto','nginx','python3','libwebsockets19t64')}
    for name,version in libraries.items():
        components.append({'type':'library' if name.startswith('lib') else 'application','bom-ref':'software:'+name,'name':name,'version':version,
            'properties':[prop('evidence-status','installed dpkg package in exact image')]})
    for name in ('ca','server'):
        path=Path('/state')/(name+'.pem');cert=ssl._ssl._test_decode_cert(str(path))
        iso=lambda date:datetime.strptime(date,'%b %d %H:%M:%S %Y %Z').replace(tzinfo=timezone.utc).isoformat()
        text=output('openssl','x509','-in',str(path),'-noout','-text')
        if 'mldsa65' not in re.sub('[^a-z0-9]','',text.lower()):raise RuntimeError('Public certificate algorithm not ML-DSA65')
        components.append({'type':'cryptographic-asset','bom-ref':'certificate:'+name,'name':'Generated test '+name+' certificate',
            'cryptoProperties':{'assetType':'certificate','certificateProperties':{
                'subjectName':str(cert['subject']),'issuerName':str(cert['issuer']),
                'notValidBefore':iso(cert['notBefore']),'notValidAfter':iso(cert['notAfter']),
                'signatureAlgorithmRef':'alg:mldsa','certificateFormat':'X.509','certificateExtension':'pem'}},
            'properties':[prop('sha256-fingerprint',hashlib.sha256(ssl.PEM_cert_to_DER_cert(path.read_text())).hexdigest()),
                          prop('evidence-status','public metadata from disposable validation instance; each installation generates different keys/certificates')]})
    components.append({'type':'cryptographic-asset','bom-ref':'protocol:tls','name':'TLS 1.3',
        'cryptoProperties':{'assetType':'protocol','protocolProperties':{'type':'tls','version':'1.3'}},
        'properties':[prop('ports','8090,8890,8891'),prop('profile','X25519MLKEM768 + ML-DSA-65; no classical fallback'),
                      prop('evidence-status','25/25 strict protocol tests passed for this exact image')]})
    dependencies=[{'ref':'protocol:tls','dependsOn':['alg:hybrid','alg:mldsa','alg:aes','alg:hkdf','software:libssl3t64']},
                  {'ref':'alg:hybrid','dependsOn':['alg:kem','alg:x25519']},
                  {'ref':'certificate:ca','dependsOn':['alg:mldsa']},{'ref':'certificate:server','dependsOn':['certificate:ca','alg:mldsa']}]
    cbom={'bomFormat':'CycloneDX','specVersion':'1.6','serialNumber':'urn:uuid:'+str(uuid.uuid4()),'version':1,
          'metadata':{'timestamp':now,'component':{'type':'container','bom-ref':'image:'+image,'name':'cheerlightsq-lab','version':image},
             'properties':[prop('scope','reviewed TLS/MQTT/WSS/adapter image; not exhaustive crypto discovery'),
                           prop('image-id-kind','local Docker image config digest; no registry image was published'),
                           prop('limits','No FIPS/compliance or vulnerability-clearance claim. Browser/OS, external CDN, Docker host and complete transitive crypto callgraph excluded. Other TLS1.3 symmetric ciphers may be available; recorded AES suite is observed, not exclusive.'),
                           prop('private-material','No key, password, password hash, seed or token values included.')]},
          'components':components,'dependencies':dependencies}
    write(dest/'cbom.cdx.json',cbom)
    write(dest/'acceptance.json',evidence)
    links={name:output('ldd',path) for name,path in [('nginx','/usr/sbin/nginx'),('mosquitto','/usr/sbin/mosquitto')]}
    write(dest/'build-provenance.json',{'imageId':image,'imageIdKind':'Docker local image config digest','created':now,
        'os':output('cat','/etc/debian_version'),'architecture':output('dpkg','--print-architecture'),
        'openssl':output('openssl','version'),'pythonSsl':ssl.OPENSSL_VERSION,'cryptoLibraries':libraries,
        'nativeLinkage':links,'installedPackages':len(rows),'appFiles':len(files),
        'scope':'same-image local TCP tests, not public DNS/browser/ESP/Zephyr or running Proxmox lab qualification',
        'sourceHashes':{f['fileName']:f['checksums'][0]['checksumValue'] for f in files}})
    for path in dest.iterdir():path.chmod(0o644)
    print(f'Generated SPDX2.3 SBOM ({len(rows)} packages) and CycloneDX1.6 CBOM ({len(components)} components); no private values.')

if __name__=='__main__':main()
