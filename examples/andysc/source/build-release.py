"""Package only reviewed public files, never private volumes or schema caches.
SPDX-License-Identifier: MIT. Assisted-by: Briar.
"""
import hashlib
import json
from pathlib import Path
import zipfile

root=Path(__file__).resolve().parents[1]
files=[]
for directory in ['docker','boms','assets']:
    for path in (root/directory).rglob('*'):
        if not path.is_file() or '__pycache__' in path.parts:continue
        if path.name=='.env' or path.suffix in ('.pem','.key','.sig','.pyc'):
            raise RuntimeError(f'Refusing unexpected private/generated input: {path.name}')
        files.append(path)
for name in ['README.md','TEST-RESULTS.md','RELEASE.md','andysc-webhook.patch',
             'review/schema-sources.json','review/validate_boms.py',
             'source/build-pack.py','source/build-release.py','CheerLightsQ-for-AndySC-v2.pdf']:
    files.append(root/name)
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
manifest=root/'SOURCE-SHA256SUMS'
manifest.write_text(''.join(f'{sha(path)}  {path.relative_to(root)}\n' for path in sorted(files)))
files.append(manifest)
archive=root/'CheerLightsQ-for-AndySC-v2.zip'
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as zipped:
    for path in sorted(files):zipped.write(path,Path('CheerLightsQ-v2')/path.relative_to(root))
with zipfile.ZipFile(archive) as zipped:
    if zipped.testzip():raise RuntimeError('ZIP integrity failed')
assets=[archive,root/'CheerLightsQ-for-AndySC-v2.pdf']+[root/'boms'/name for name in
        ['sbom.spdx.json','cbom.cdx.json','acceptance.json','build-provenance.json']]
(root/'SHA256SUMS').write_text(''.join(f'{sha(path)}  {path.name}\n' for path in assets))
print(f'Packaged {len(files)} public files; ZIP integrity passed. No runtime volumes or private certificate/key files included.')
print(archive)
