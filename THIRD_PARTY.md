# Third-party components

The MIT licence at the repository root covers Dynamic Devices' original code
and documentation. It does not relicense dependencies or their source code.
Third-party source is fetched separately and excluded from this repository.

The browser installer self-hosts integrity-pinned runtime packages:

- [esptool-js](https://github.com/espressif/esptool-js), 0.7.1, Apache-2.0.
- [@noble/hashes](https://github.com/paulmillr/noble-hashes), 2.4.0, MIT.
- esptool-js embeds [pako](https://github.com/nodeca/pako), 2.1.0, MIT/Zlib,
  and [atob-lite](https://github.com/hughsk/atob-lite), 2.0.0, MIT.

Their complete upstream `LICENSE` files are published at
`vendor/esptool-js/LICENSE`, `vendor/noble/LICENSE`, `vendor/pako/LICENSE` and
`vendor/atob-lite/LICENSE.md` beside the site. Package
tarball URLs and SHA-512 digests are recorded in `firmware_site.py`.

The experiments use:

- [Zephyr](https://github.com/zephyrproject-rtos/zephyr), commit
  `dccb09599635bdff17633fa7e9dab014b91dce90`.
- [pq-crystals/dilithium](https://github.com/pq-crystals/dilithium), commit
  `d35ba3fe5449bee3e6d43e1f296c3ca818bd36be`.
- [OpenSSL](https://github.com/openssl/openssl), version 3.5.5.
- [Mosquitto](https://github.com/eclipse-mosquitto/mosquitto), version 2.0.22
  in the local broker attempt; that attempt did not complete successfully.
  The deployed lab uses Debian Mosquitto2.0.21 with OpenSSL3.5.9; the live Python
  client validation used OpenSSL3.5.5. These identify tested environments, not
  a recommendation to freeze security updates.

Before adding or distributing dependency source or binaries, retain the exact
upstream licence and notices from the selected version and check applicable
distribution obligations. Downloading or linking a dependency does not make
it MIT-licensed.
