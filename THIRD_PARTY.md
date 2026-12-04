# Third-party components

The MIT licence at the repository root covers Dynamic Devices' original code
and documentation. It does not relicense dependencies or their source code.
Third-party source is fetched separately and excluded from this repository.

The AndySC Docker handoff under `examples/andysc/` includes a one-line webhook
patch for Andy Stanford-Clark's existing page, not his full HTML source. Its
bundled example UIs and adapter are new Dynamic Devices MIT code. No licence for
Andy's original page or its external Tailwind styling is asserted or changed.
The Docker image uses official Debian packages, whose upstream licences are not
replaced by this repository's MIT licence. See its SBOM and stated licence-audit
limits; NOASSERTION is not a claim that a dependency is MIT.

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
# CheerLights artwork

`site/cheerlights/cheerlightsq-hero.webp` is the modified PQC/CheerLightsQ
hero supplied and selected by Alex for this page on 4 December 2026. The
supplied 1672×941 image was converted to WebP without cropping. It is
illustrative AI-generated artwork, not a security certification or an
endorsement by any depicted person or entertainment franchise. Artwork is
separate from the repository's MIT code licence; no additional rights or
third-party licence are asserted here.

`site/cheerlights/andy-stanford-clark.webp` is the AI-generated illustration
supplied and selected by Alex for this lab, made with ChatGPT Images using
[Andy and Triceratops](https://commons.wikimedia.org/wiki/File:Andy_and_Triceratops.jpg)
by Gizmo~enwiki as the photographic reference. The reference is licensed under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/); this adaptation
is distributed under the same licence, not the repository's MIT code licence.
Changes include the painterly treatment, Christmas tree, laptop/workshop scene
and connected-mousetrap Easter egg. The supplied version retains the reference
photo's model triceratops. The image was compressed to WebP for the page.
Neither the image nor the credits imply Andy's or the photographer's endorsement.
