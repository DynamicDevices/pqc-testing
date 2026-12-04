/* SPDX-License-Identifier: MIT */
#ifndef PQC_RESPONSE_H
#define PQC_RESPONSE_H
#include <stddef.h>
/* Return header length for a bounded, unambiguous HTTP 200 Content-Length
 * response; return 0 for incomplete headers and -1 for invalid/unsupported. */
int pqc_http_headers(const char *data, size_t size, size_t *body_size);
#endif
