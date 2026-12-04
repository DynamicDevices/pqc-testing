/* SPDX-License-Identifier: MIT */
int signature_verify(void);
int certificate_verify(void) { return signature_verify(); }
