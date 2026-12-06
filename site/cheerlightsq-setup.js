/* SPDX-License-Identifier: MIT. Assisted-by: Briar. USB-local only. */
export function encodeSetup(ssid, password, unixTime) {
  const encoder = new TextEncoder();
  if (typeof ssid !== 'string' || typeof password !== 'string' || ssid.includes('\0') || password.includes('\0') ||
      encoder.encode(ssid).length < 1 || encoder.encode(ssid).length > 32 ||
      encoder.encode(password).length < 8 || encoder.encode(password).length > 63 ||
      !Number.isSafeInteger(unixTime) || unixTime < 1767225600 || unixTime >= 4102444800)
    throw Error('Use an SSID of 1–32 UTF-8 bytes, a WPA2 password of 8–63 bytes and a valid device clock.');
  const payload = encoder.encode(JSON.stringify({cmd: 'configure', ssid, password, unix_time: unixTime}) + '\n');
  if (payload.length > 512) { payload.fill(0); throw Error('Device setup line is too long.'); }
  return payload;
}

const messages = [
  /^CQ_SETUP_READY protocol=1 persistence=ram baud=115200$/,
  /^CQ_CONFIG_ACCEPTED persistence=ram$/, /^CQ_CONFIG_REJECTED$/,
  /^CQ_WIFI_(CONNECTED|UNAVAILABLE)$/,
  /^CQ_TLS_VERIFIED version=TLS1\.3 required_group=X25519MLKEM768 required_auth=MLDSA65$/,
  /^CQ_SUBSCRIBED topic=cheerlights qos=0$/,
  /^COLOUR received=(red|green|blue|cyan|white|oldlace|magenta|yellow|orange|pink|purple) topic=cheerlights$/,
  /^CQ_DISCONNECTED tls_error=-?\d{1,10} verify_flags=\d{1,10}$/,
  /^CQ_RETRY seconds=\d{1,5}$/,
  /^CQ_MEMORY phase=(before_tls|after_tls|after_disconnect) free=\d{1,10} minimum=\d{1,10} largest=\d{1,10} stack_free=\d{1,10}$/,
  /^CheerLightsQ ESP32 experimental client; serial colours only$/,
  /^CheerLightsQ ESP32-S2 experimental client; HW-705 RGB shield$/,
  /^CQ_LED_READY gpio=33 count=1 order=GRB brightness=16$/,
];

// Render only known, non-secret client statuses on the Wi-Fi setup page. This
// also suppresses unexpected UART echo, even when it arrives across chunks.
export class ClientConsole {
  ready = false;
  line = '';
  overflow = false;
  sensitive = [];
  hide(...values) { this.sensitive = values.filter(value => typeof value === 'string' && value.length); }
  push(text) {
    const accepted = [];
    for (const char of text) {
      if (char === '\n') {
        const line = this.line.replace(/\r$/, '');
        if (!this.overflow && !this.sensitive.some(value => line.includes(value)) && messages.some(pattern => pattern.test(line))) {
          accepted.push(line);
          if (line === 'CQ_SETUP_READY protocol=1 persistence=ram baud=115200') this.ready = true;
          if (line === 'CQ_CONFIG_ACCEPTED persistence=ram') this.ready = false;
        }
        this.line = ''; this.overflow = false;
      } else if (this.line.length < 256) this.line += char;
      else this.overflow = true;
    }
    return accepted;
  }
}
