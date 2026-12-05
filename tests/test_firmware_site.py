"""Installer publisher tests: synthetic archives only, no firmware builds."""
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import firmware_site as site
import firmware_inventory as inventory

POLICY = json.loads((site.ROOT / 'site/firmware-targets.json').read_text())
HEAD = 'a' * 40


def archive(target, mutate=None, modern=False, flash_kib=False):
    files = {'zephyr.bin': b'\xe9\x01\x02\x03', 'zephyr.elf': b'ELF fixture', 'zephyr.map': b'map fixture',
             'zephyr.config': b'CONFIG_FLASH_SIZE=4194304\nCONFIG_ESP_SIMPLE_BOOT=y\n',
             'LICENSE': b'MIT', 'THIRD_PARTY.md': b'notices'}
    for label in ('ZEPHYR', 'HAL-ESPRESSIF', 'HAL-XTENSA', 'DILITHIUM'):
        files[label + '-LICENSE'] = b'upstream licence fixture'
    s2mini = target['artifact_board'] == 'esp32s2mini'
    if modern:
        files['zephyr.config'] = b'CONFIG_ESP_SIMPLE_BOOT=y\n'
        if flash_kib:
            files['zephyr.config'] += b'CONFIG_FLASH_SIZE=4096\n'
        files['zephyr.dts'] = b'compiled DTS fixture; validated by pinned builder'
    if s2mini:
        files['zephyr.config'] = (b'CONFIG_ESP_SIMPLE_BOOT=y\nCONFIG_SOC="esp32s2"\n'
                                  b'CONFIG_USB_DEVICE_STACK_NEXT=y\nCONFIG_USBD_CDC_ACM_CLASS=y\n'
                                  b'CONFIG_CDC_ACM_SERIAL_INITIALIZE_AT_BOOT=y\n'
                                  b'CONFIG_STACK_SENTINEL=y\nCONFIG_MAIN_STACK_SIZE=49152\n')
        files['zephyr.dts'] = b'compiled DTS fixture; validated by pinned builder'
    manifest = dict(board=target['board'], chip=target.get('chip', target['artifact_board']), profile=target['profile'],
                    source_head=HEAD, boot_method='ESP_SIMPLE_BOOT; unsigned development image',
                    flash_offset=hex(target['offset']), image_bytes=4,
                    zephyr_revision='b'*40, reference_revision='c'*40 if target['profile']=='mldsa44' else None,
                    modules={'hal_espressif':'d'*40,'hal_xtensa':'e'*40}, sdk_version='1.0.1', build_image='sha256:'+'f'*64,
                    sha256={k: site.sha256(v) for k, v in files.items()})
    if s2mini or modern:
        manifest.update(flash_bytes=4194304, psram_enabled=False)
    docs = inventory.make_documents(manifest)
    files.update(docs)
    manifest['sha256'].update({k:site.sha256(v) for k,v in docs.items()})
    if mutate:
        mutate(manifest, files)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as z:
        prefix = target['profile'] + '/'
        for name, value in files.items():
            z.writestr(prefix + name, value)
        z.writestr(prefix + 'manifest.json', json.dumps(manifest))
    return stream.getvalue()


class API:
    def __init__(self):
        self.run = dict(id=7, run_attempt=1, workflow_id=8, head_sha=HEAD, head_branch='main',
                        head_repository={'full_name': site.REPO}, actor={'login': 'ajlennon'},
                        event='push', status='completed', conclusion='success', html_url='https://github.com/build')
        self.compare = {'status': 'identical', 'files': []}
        self.jobs = [dict(name=name, status='completed', conclusion='success', runner_id=139,
                          runner_name='dd-esl-proxmox', runner_group_id=1) for name in POLICY['channels']['esp32']['jobs']]

    def json(self, path):
        if '/runs?' in path:
            return {'workflow_runs': [self.run]}
        if path.startswith('compare/'):
            return self.compare
        if '/jobs?' in path:
            return {'jobs': self.jobs}
        return {'id': 8}


class FirmwareSiteTests(unittest.TestCase):
    def test_pinned_runtime_includes_bundled_dependency_notices(self):
        self.assertEqual(set(site.PACKAGES), {'esptool-js', 'noble', 'pako', 'atob-lite'})
    def test_eight_images_published_from_four_verified_artifacts(self):
        class Complete(API):
            def __init__(self):
                super().__init__()
                self.downloads = []

            def json(self, path):
                if '/artifacts?' in path:
                    return {'artifacts': [dict(id=i, name='pqc-' + board + '-' + HEAD)
                                          for i, board in enumerate(('esp32', 'esp32s3', 'esp32c3', 'esp32s2mini'))]}
                return super().json(path)

            def archive(self, artifact):
                self.downloads.append(artifact['id'])
                board = ('esp32', 'esp32s3', 'esp32c3', 'esp32s2mini')[artifact['id']]
                output = io.BytesIO()
                with zipfile.ZipFile(output, 'w') as destination:
                    for target in POLICY['targets'][:8]:
                        if target['artifact_board'] == board:
                            with zipfile.ZipFile(io.BytesIO(archive(target))) as source:
                                for name in source.namelist():
                                    destination.writestr(name, source.read(name))
                return output.getvalue()

        api = Complete()
        with tempfile.TemporaryDirectory() as temp:
            result = site.catalogue(api, POLICY, Path(temp))
            self.assertEqual(len([b for b in result['builds'] if b['available']]), 8)
            self.assertEqual(len(api.downloads), 4)
            for entry in result['builds'][:8]:
                self.assertEqual(entry['run_attempt'], 1)
                manifest = json.loads((Path(temp) / entry['manifest']).read_text())
                self.assertEqual(manifest['source_head'], entry['source_head'])
                self.assertEqual(entry['flash_bytes'], 4194304)
                self.assertEqual(site.sha256((Path(temp) / entry['config']).read_bytes()), manifest['sha256']['zephyr.config'])
                self.assertEqual(site.sha256((Path(temp) / entry['parts'][0]['path']).read_bytes()), entry['parts'][0]['sha256'])
                for evidence in entry['inventories'].values():
                    self.assertEqual(site.sha256((Path(temp) / evidence['path']).read_bytes()), evidence['sha256'])
                self.assertIn('/attempt-1/', entry['manifest'])
                self.assertIn(entry['evidence_sha256'], entry['manifest'])
                with zipfile.ZipFile(Path(temp) / entry['inventories']['evidence.zip']['path']) as bundle:
                    self.assertIn('zephyr.bin', bundle.namelist())
                    self.assertIn('claims.json', bundle.namelist())
                    self.assertIn('SHA256SUMS', bundle.namelist())

    def test_latest_validated_and_no_older_success_fallback(self):
        api = API()
        self.assertEqual(site.latest(api, POLICY['channels']['esp32'])['id'], 7)
        for key, value in [('status', 'queued'), ('conclusion', 'failure'), ('head_branch', 'other')]:
            changed = API()
            changed.run[key] = value
            with self.assertRaises(ValueError):
                site.latest(changed, POLICY['channels']['esp32'])

    def test_wrong_runner_or_missing_job(self):
        for key, value in [('runner_id', 140), ('runner_group_id', 2), ('conclusion', 'skipped')]:
            api = API()
            api.jobs[0][key] = value
            with self.assertRaises(ValueError):
                site.latest(api, POLICY['channels']['esp32'])
        api = API()
        api.jobs.pop()
        with self.assertRaises(ValueError):
            site.latest(api, POLICY['channels']['esp32'])

    def test_complete_source_freshness(self):
        for diff in [{'status': 'behind', 'files': []}, {'status': 'ahead', 'files': [{}] * 300},
                     {'status': 'ahead', 'files': [{'filename': 'new', 'previous_filename': 'src/main.c'}]}]:
            with self.assertRaises(ValueError):
                site.check_fresh(diff, ['src/'])
        site.check_fresh({'status': 'ahead', 'files': [{'filename': 'README.md'}]}, ['src/'])

    def test_valid_matrix_archives_include_exact_configuration_and_manifest(self):
        for target in POLICY['targets'][:8]:
            with self.subTest(target=target['id']):
                files, size = site.image_from_archive(archive(target), target, HEAD)
                self.assertEqual(size, 4194304)
                self.assertEqual(site.sha256(files['zephyr.config']), json.loads(files['build-manifest.json'])['sha256']['zephyr.config'])

    def test_s2mini_flash_usb_stack_psram_and_dts_guards(self):
        target = next(t for t in POLICY['targets'] if t['id'] == 'esp32s2mini-mldsa44')
        for change in (lambda m, f: m.update(chip='esp32s2mini'),
                       lambda m, f: m.update(flash_bytes=8388608),
                       lambda m, f: m.update(flash_bytes=True),
                       lambda m, f: m.update(psram_enabled=True),
                       lambda m, f: f.pop('zephyr.dts'),
                       lambda m, f: f.update({'zephyr.dts': b'tampered'})):
            with self.subTest(change=change), self.assertRaises((ValueError, KeyError)):
                site.image_from_archive(archive(target, change), target, HEAD)
        for line in (b'CONFIG_USBD_CDC_ACM_CLASS=y', b'CONFIG_USB_DEVICE_STACK_NEXT=y',
                     b'CONFIG_CDC_ACM_SERIAL_INITIALIZE_AT_BOOT=y',
                     b'CONFIG_STACK_SENTINEL=y', b'CONFIG_MAIN_STACK_SIZE=49152'):
            def remove_required(m, f):
                f['zephyr.config'] = f['zephyr.config'].replace(line, b'')
                m['sha256']['zephyr.config'] = site.sha256(f['zephyr.config'])
            with self.subTest(line=line), self.assertRaises(ValueError):
                site.image_from_archive(archive(target, remove_required), target, HEAD)

    def test_zephyr_45_devicetree_flash_for_every_matrix_target(self):
        for target in POLICY['targets'][:8]:
            with self.subTest(target=target['id']):
                files, size = site.image_from_archive(archive(target, modern=True), target, HEAD)
                self.assertEqual(size, 4194304)
                with zipfile.ZipFile(io.BytesIO(files['evidence.zip'])) as bundle:
                    self.assertIn('zephyr.dts', bundle.namelist())
                for change in (lambda m, f: m.pop('flash_bytes'),
                               lambda m, f: m.update(flash_bytes=True),
                               lambda m, f: m.update(flash_bytes=-1),
                               lambda m, f: f.pop('zephyr.dts'),
                               lambda m, f: f.update({'zephyr.dts': b'tampered'})):
                    with self.assertRaises((ValueError, KeyError)):
                        site.image_from_archive(archive(target, change, modern=True), target, HEAD)

    def test_c3_kconfig_kib_matches_devicetree_bytes_without_relaxing_capacity(self):
        for target in POLICY['targets']:
            if target.get('artifact_board') != 'esp32c3':
                continue
            files, size = site.image_from_archive(archive(target, modern=True, flash_kib=True), target, HEAD)
            self.assertEqual(size, 4194304)
            self.assertIn(b'CONFIG_FLASH_SIZE=4096', files['zephyr.config'])
            for capacity in (2097152, 8388608):
                with self.assertRaisesRegex(ValueError, 'Contradictory flash'):
                    site.image_from_archive(archive(target, lambda m, f: m.update(flash_bytes=capacity),
                                                    modern=True, flash_kib=True), target, HEAD)

    def test_invalid_archive_identity_hash_boot_bounds_notices(self):
        target = POLICY['targets'][0]
        changes = [lambda m, f: m.update(board='wrong'), lambda m, f: m.update(source_head='b'*40),
                   lambda m, f: m.update(flash_offset='0x0'), lambda m, f: f.update({'zephyr.bin': b'bad'}),
                   lambda m, f: f.update({'zephyr.config': b'CONFIG_FLASH_SIZE=1\n'}),
                   lambda m, f: f.update({'../unsafe': b'x'}), lambda m, f: f.pop('LICENSE'),
                   lambda m, f: m['sha256'].update({'LICENSE': '0'*64})]
        for change in changes:
            with self.assertRaises((ValueError, KeyError)):
                site.image_from_archive(archive(target, change), target, HEAD)

    def test_missing_forged_inventory_and_tampered_elf_fail_closed(self):
        target = POLICY['targets'][0]
        for change in (lambda m, f: f.pop('sbom.spdx.json'),
                       lambda m, f: f.update({'cbom.cdx.json': b'{}'}),
                       lambda m, f: f.update({'zephyr.elf': b'changed'})):
            with self.assertRaises((ValueError, KeyError)):
                site.image_from_archive(archive(target, change), target, HEAD)

    def test_same_artifact_produces_identical_content_addressed_bundle(self):
        target = POLICY['targets'][0]
        raw = archive(target)
        first, _ = site.image_from_archive(raw, target, HEAD)
        second, _ = site.image_from_archive(raw, target, HEAD)
        self.assertEqual(first['evidence.zip'], second['evidence.zip'])

    def test_unavailable_catalogue_is_explicit_and_never_publishes_binary(self):
        class Offline:
            def json(self, path):
                raise ValueError('Pending build')
        with tempfile.TemporaryDirectory() as temp:
            result = site.catalogue(Offline(), POLICY, Path(temp))
            self.assertEqual(len(result['builds']), len(POLICY['targets']))
            self.assertFalse(any(b['available'] for b in result['builds']))
            self.assertFalse(list(Path(temp).rglob('*.bin')))
            self.assertIn('distribution', result['builds'][-1]['reason'])


if __name__ == '__main__':
    unittest.main()
