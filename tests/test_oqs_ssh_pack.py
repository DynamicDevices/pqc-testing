"""Exercise helper orchestration with a fake Mac toolchain, not compilation.

No source downloads, real build, Mac execution or prefix installation occurs.
Assisted-by: Briar.
"""
import json
import os
import shutil
import hashlib
import io
import runpy
import zipfile
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT=Path(__file__).resolve().parents[1]/"examples/oqs-ssh"
FAKE=r'''
import json,os,sys
from pathlib import Path
tool=Path(sys.argv[0]).name
args=sys.argv[1:]
with open(os.environ['PQC_TEST_TRACE'],'a') as f:f.write(json.dumps([tool]+args)+'\n')
base=Path(os.environ['PQC_TEST_ROOT'])
if tool=='uname':print('Darwin')
elif tool=='brew':print(base/'openssl')
elif tool=='xcode-select':print('/fake/CommandLineTools')
elif tool=='curl':Path(args[args.index('--output')+1]).touch()
elif tool=='shasum':
 lines=sys.stdin.read().splitlines()
 assert lines==['750c684c4864eee3545f1fb975c941c5a9056d175b577e2bedf9ec36df16acca  ssh.tar.gz','83c6e6cff490638312e1e20ed5de593fb5d7bfab162235f6238f519d6a1feafb  oqs.tar.gz']
elif tool=='tar':
 name='openssh-4c308effc8c92dc4bcbfde10327109457626c043' if args[-1]=='ssh.tar.gz' else 'liboqs-5a1a854b0dc9f2141bdc771c555ee60c37950183'
 p=Path(name);p.mkdir()
 if name.startswith('openssh'):
  config=p/'configure';config.write_text('#!/bin/sh\nexit 0\n');config.chmod(0o755)
elif tool=='make':
 assert args==['-j2','ssh','ssh-keygen','scp'],'Unexpected server or install target: '+repr(args)
 for name in ['ssh','ssh-keygen','scp']:
  p=Path(name)
  p.write_text('#!/bin/sh\ncase "$*" in\n-V) echo "fake OQS client" >&2;;\n"-Q key") echo ssh-mldsa-65;;\n"-Q kex") echo mlkem768x25519-sha256;;\n*) exit 1;;\nesac\n')
  p.chmod(0o755)
elif tool not in ['cmake','ninja','autoconf','automake','autoreconf']:
 raise RuntimeError('Unexpected mocked tool '+tool)
'''

class MacHelperTests(unittest.TestCase):
 def test_public_download_matches_sources_and_has_no_keys(self):
  package=runpy.run_path(str(ROOT/'package.py'))
  data=package['archive_bytes']()
  destination=ROOT.parents[1]/'site/downloads'
  name=package['NAME']
  self.assertEqual((destination/name).read_bytes(),data,
                   'Regenerate the public pack: python3 examples/oqs-ssh/package.py')
  self.assertEqual((destination/(name+'.sha256')).read_text(),
                   hashlib.sha256(data).hexdigest()+'  '+name+'\n')
  with zipfile.ZipFile(io.BytesIO(data)) as archive:
   self.assertEqual(sorted(archive.namelist()),['LICENSE','README.md','SHA256SUMS','mac-client.sh'])
   for line in archive.read('SHA256SUMS').decode().splitlines():
    digest,member=line.split('  ',1)
    self.assertEqual(hashlib.sha256(archive.read(member)).hexdigest(),digest)
   self.assertNotIn(b'PRIVATE KEY-----',data)
   self.assertIn(b'no host key or known_hosts file',
                 (ROOT.parents[1]/'site/ssh/index.html').read_bytes())
 def test_shell_syntax(self):
  subprocess.run(['sh','-n',str(ROOT/'mac-client.sh')],check=True)
 def test_client_only_install_and_existing_prefix_refusal(self):
  with tempfile.TemporaryDirectory(prefix='mac-helper-test-',dir=ROOT) as folder:
   base=Path(folder);tools=base/'tools';tools.mkdir()
   for tool in ['uname','brew','xcode-select','curl','shasum','tar','make','cmake','ninja','autoconf','automake','autoreconf']:
    p=tools/tool;p.write_text('#!'+sys.executable+'\n'+textwrap.dedent(FAKE));p.chmod(0o755)
   headers=base/'openssl/include/openssl';headers.mkdir(parents=True);(headers/'ssl.h').touch()
   prefix=base/'prefix';trace=base/'trace.jsonl'
   # Run a standalone copy: the build must not depend on companion files.
   standalone=base/'mac-client.sh'
   shutil.copyfile(ROOT/'mac-client.sh',standalone)
   env=dict(os.environ,PATH=str(tools)+os.pathsep+os.environ['PATH'],PQC_PREFIX=str(prefix),PQC_TEST_ROOT=str(base),PQC_TEST_TRACE=str(trace),TMPDIR=str(base))
   result=subprocess.run(['sh',str(standalone)],env=env,capture_output=True,text=True,timeout=20)
   self.assertEqual(result.returncode,0,result.stderr)
   events=[json.loads(line) for line in trace.read_text().splitlines()]
   self.assertEqual([x for x in events if x[0]=='make'],[['make','-j2','ssh','ssh-keygen','scp']])
   self.assertEqual(sorted(p.name for p in (prefix/'bin').iterdir()),['scp','ssh','ssh-keygen'])
   self.assertFalse((prefix/'sbin').exists())
   self.assertIn('No login key was created and no connection was attempted.',result.stdout)
   self.assertEqual([x for x in events if x[0]=='brew' and x[1:2]==['install']],
                    [['brew','install','autoconf','automake','cmake','ninja','openssl@3']])
   self.assertEqual((next(base.glob('dd-oqs-client.*'))/'compat.h').read_text(),
                    'struct sshkey;\nvoid sshkey_clear_pkey(struct sshkey *);\nstruct kex;\nvoid kex_reset_keys(struct kex *);\n')
   again=subprocess.run(['sh',str(ROOT/'mac-client.sh')],env=env,capture_output=True,text=True,timeout=20)
   self.assertNotEqual(again.returncode,0)
   self.assertIn('Refusing to overwrite',again.stderr)
   after=[json.loads(line) for line in trace.read_text().splitlines()]
   self.assertEqual([x for x in after if x[0]=='make'],[['make','-j2','ssh','ssh-keygen','scp']])
   self.assertEqual([x for x in after if x[0]=='brew'],[x for x in events if x[0]=='brew'])

if __name__=='__main__':unittest.main()
