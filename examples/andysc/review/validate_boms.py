#!/usr/bin/env python3
# SPDX-License-Identifier: MIT. Assisted-by: Briar.
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request
import jsonschema

def canonical(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()

def main():
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser(description='Validate locally against pinned official schemas; never uploads an inventory.')
    parser.add_argument('--schema-dir',type=Path,default=root/'review'/'schemas')
    parser.add_argument('--bom-dir',type=Path,default=root/'boms')
    parser.add_argument('--fetch-schemas',action='store_true',help='Explicitly download the two public schemas, not data about your image')
    args=parser.parse_args()
    meta=json.loads((root/'review'/'schema-sources.json').read_text())
    for bom,name in [('sbom.spdx.json','spdx-schema.json'),('cbom.cdx.json','bom-1.6.schema.json')]:
        target=args.schema_dir/name
        if args.fetch_schemas:
            with urllib.request.urlopen(meta['schemas'][name]['url'],timeout=20) as response:
                raw=response.read(2_000_001)
            if len(raw)>2_000_000:raise RuntimeError('Schema exceeds expected download bound')
            schema=json.loads(raw)
        else:schema=json.loads(target.read_text())
        if canonical(schema)!=meta['schemas'][name]['canonical_sha256']:
            raise RuntimeError(f'{name}: pinned schema differs; review before updating the recorded digest')
        if args.fetch_schemas:
            target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        jsonschema.Draft7Validator.check_schema(schema)
        jsonschema.Draft7Validator(schema).validate(json.loads((args.bom_dir/bom).read_text()))
        print(f'PASS {bom}: official schema and canonical SHA256 verified')
    evidence=json.loads((args.bom_dir/'acceptance.json').read_text())
    provenance=json.loads((args.bom_dir/'build-provenance.json').read_text())
    if not evidence['passed'] or evidence['subjectImageId']!=provenance['imageId']:
        raise RuntimeError('Test evidence does not bind to the recorded image')
    print('PASS acceptance/provenance image identity matches')

if __name__=='__main__':main()
