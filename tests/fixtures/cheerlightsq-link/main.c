/* SPDX-License-Identifier: MIT */
int tls_connect(void);
int platform_random(void);
int main(void) { return tls_connect() == 2 * platform_random() ? 0 : 1; }
