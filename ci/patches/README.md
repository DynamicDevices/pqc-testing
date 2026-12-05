# S2 Mini USB backport

Only `esp32s2mini` applies these patches in its disposable CI dependency checkouts.
The base Zephyr v4.5.0 and hal_espressif revisions stay pinned; the other board
builds remain unmodified. Patch applicability and exact HEAD checks fail closed.

- `s2mini-hal-usb.patch`: missing S2 USB HAL includes and wrapper compilation,
  adapted from [hal_espressif #694](https://github.com/zephyrproject-rtos/hal_espressif/pull/694).
- `s2mini-zephyr-cache.patch`: zero-length cache-range handling from
  [Zephyr #125458](https://github.com/zephyrproject-rtos/zephyr/pull/125458).
- The associated USB devicetree node is in `../s2mini.overlay`, loaded before
  the CDC-console snippet. `../s2mini.conf` sets the matching DWC2 stack size.

Upstream code is Apache-2.0; the existing artifact licence bundle includes the
Zephyr and HAL notices. Original patch adaptation assistance: Briar.
Artifacts include both patches and their SHA256/base-revision metadata. Hardware
enumeration and clone compatibility are still unverified. Retire this backport
when adopting a stable release that contains the complete S2 USB fixes.
