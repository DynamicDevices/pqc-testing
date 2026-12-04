# Repository map and maintenance

For setup use the [documentation index](README.md); for interpretation use
the [test guide](test-guide.md). This map is not a security audit.

| Path | Purpose |
| --- | --- |
| `protocol_tests.py` | Recommended protocol CLI. Strict 25-check suite by default; ECDSA comparison only when explicitly selected. |
| `server_test.py`, `websocket_tls.py` | Strict suite implementation, reports, TLS observation and direct WSS framing; not a second independent suite. |
| `lab_api.py` | Fixed server-side website test API, not arbitrary remote commands. |
| `simulator_test.py`, `host/` | Zephyr native application with host OpenSSL, not MCU TLS. |
| `run.py`, `firmware_test.py`, `transport_test.py`, `certificate_test.py` | Local build/emulation, signature, comparison-transport and certificate experiments. Some generate local keys/results; follow the test order. |
| `src/`, `prj.conf`, `crypto.cmake`, `CMakeLists.txt`, `west.yml` | Zephyr reference firmware and pinned workspace configuration. |
| `firmware/esp8266/` | Separate ESP8266 prototype with its own evidence limits. |
| `ci/`, `.github/workflows/`, `ci_runner.py` | Org-runner checks, firmware builds, offline tests and Pages publication. |
| `firmware_inventory.py`, `firmware_site.py` | Artifact-bound inventories and verified firmware publication, not fresh compilation in Pages. |
| `site/` | Technical hub, SSH downloads and friendly CheerLights page. Browser runtime dependencies are populated by the existing publication process. |
| `examples/andysc/` | Standalone integration/Docker pack, adapter, release builder and recorded inventories. Its copied helpers belong to the separate Docker build context. |
| `examples/oqs-ssh/` | Build-only Mac client helper, use guide and public ZIP builder; no enrolled keys or server deployment. |
| `docs/`, `docs/results/`, `tests/` | Guides, dated reports and offline Python/JavaScript regressions, including fake serial and packaging fixtures. |

Do not delete a copied Docker helper just because a root module looks similar.
Review both consumers before changing shared behavior. Never copy private runtime
data into examples or treat old reports as live-health checks.

## Validate a source-only checkout

Python 3 and Node 24 suffice for the normal offline checks. No SDK, lab password
or USB device is required:

```sh
python3 -m unittest discover -s tests -v
python3 -m compileall -q .
node --test tests/*.test.mjs
```

Documentation tests check relative inline Markdown file links, not remote URL
availability or generated anchors. CLI-help smoke tests cover only argparse
entry points: do not run every experiment with `--help`, because some would
execute the experiment rather than parse that option.

The official inventory-schema test may skip locally. To run it explicitly:

```sh
python3 -m venv .venv-schema
.venv-schema/bin/python -m pip install jsonschema==4.25.1
.venv-schema/bin/python firmware_inventory.py \
  --schema-dir /absolute/path/outside/repository/pqc-schemas --fetch-schemas
PQC_SCHEMA_DIR=/absolute/path/outside/repository/pqc-schemas \
  .venv-schema/bin/python -m unittest discover -s tests \
  -p test_firmware_inventory.py -v
```

Installing/fetching uses the network; fixture validation uses the pinned cache.
Do not commit either. CI has a separate required schema-validation step; an
ordinary local run with a skip is not equivalent to that step.

## Maintain downloads and publication

When changing the Mac script, its guide or repository licence, regenerate and
check the key-free public ZIP:

```sh
python3 examples/oqs-ssh/package.py
python3 -m unittest discover -s tests -p test_oqs_ssh_pack.py -v
```

The tests verify explicit membership, current source bytes and embedded hashes.
A checksum is not proof of trusted origin. For a new public version, update
versioned names, links and fixtures together; never silently replace an older
published release. The [Docker guide](../examples/andysc/README.md) and
[inventory guide](inventories.md) own their distinct release/evidence builders.

CI uses `dd-esl-proxmox` with actual runner/group verification, not hosted CI.
Up-to-date `offline-tests` and the selected local-review process are required;
see [CONTRIBUTING](../CONTRIBUTING.md). Firmware workflows and their artifacts
are separate. Build success is not network/hardware acceptance. Main changes
under `site/` trigger Pages; verify deployment separately from PR merge.

Keep keys, passwords, private infrastructure and raw logs out of source.
The documented restricted public demo identity is the sole public-credential
exception. Never weaken profiles, ACLs, trust or negative controls to tidy a test.
Original docs are MIT licensed. Assisted-by: Briar.
