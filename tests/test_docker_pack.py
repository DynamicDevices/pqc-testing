# SPDX-License-Identifier: MIT. Assisted-by: Briar.
"""Offline controls; real Docker/TLS evidence is separately image-bound."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]/'examples'/'andysc'

class PackEvidence(unittest.TestCase):
    def test_exact_image_and_source_bindings(self):
        evidence=json.loads((ROOT/'boms/acceptance.json').read_text())
        provenance=json.loads((ROOT/'boms/build-provenance.json').read_text())
        self.assertTrue(evidence['passed'])
        self.assertEqual(evidence['subjectImageId'],provenance['imageId'])
        self.assertEqual(len(evidence['protocol']['tests']),25)
        self.assertTrue(all(row['status']=='PASS' for row in evidence['protocol']['tests']))
        self.assertEqual(len(evidence['adapter']),10)
        self.assertTrue(all(row['status']=='PASS' for row in evidence['adapter']))
        for name,digest in provenance['sourceHashes'].items():
            path=ROOT/'docker'/name.removeprefix('./')
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),digest,name)
    def test_nonroot_loopback_defaults_and_no_baked_secrets(self):
        compose=(ROOT/'docker/compose.yaml').read_text()
        self.assertIn('127.0.0.1',compose);self.assertIn('cap_drop: [ALL]',compose)
        self.assertIn('read_only: true',compose);self.assertIn('no-new-privileges:true',compose)
        self.assertNotIn('privileged: true',compose);self.assertNotIn('docker.sock',compose)
        self.assertNotIn(':1883',compose)
        for name in ['sbom.spdx.json','cbom.cdx.json','acceptance.json','build-provenance.json']:
            text=(ROOT/'boms'/name).read_text()
            self.assertNotIn('BEGIN PRIVATE KEY',text);self.assertNotIn('BEGIN ENCRYPTED PRIVATE KEY',text)
            self.assertNotIn('BEGIN OPENSSH PRIVATE KEY',text)
    def test_no_implicit_mosquitto_default_listener(self):
        text=(ROOT/'docker/mosquitto.conf').read_text()
        prefix=text.split('listener 8890',1)[0]
        self.assertNotIn('max_qos',prefix)
        self.assertEqual(text.count('max_qos 1'),2)

def load_tests(loader,tests,pattern):
    path=ROOT/'docker'
    spec=importlib.util.spec_from_file_location('andysc_adapter',path/'adapter.py')
    adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(adapter)
    controls=importlib.util.spec_from_file_location('andysc_controls',path/'tests/test_adapter.py')
    module=importlib.util.module_from_spec(controls)
    previous=sys.modules.get('adapter')
    sys.modules['adapter']=adapter
    try:controls.loader.exec_module(module)
    finally:
        if previous is None:del sys.modules['adapter']
        else:sys.modules['adapter']=previous
    tests.addTests(loader.loadTestsFromModule(module))
    return tests
