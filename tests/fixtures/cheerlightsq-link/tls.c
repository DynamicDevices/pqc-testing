/* SPDX-License-Identifier: MIT */
int kem(void);
int certificate_verify(void);
int tls_connect(void) { return kem() + certificate_verify(); }
