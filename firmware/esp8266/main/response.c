/* SPDX-License-Identifier: MIT
 * Deliberately small HTTP/1.x profile, not a general HTTP client.
 * Assisted-by: Briar
 */
#include "response.h"
#include <ctype.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

int pqc_http_headers(const char *data, size_t size, size_t *body_size)
{
    size_t i, end = 0, pos, count = 0, length = 0;
    if (size > 4096) return -1;
    for (i = 3; i < size; ++i)
        if (memcmp(data + i - 3, "\r\n\r\n", 4) == 0) { end = i + 1; break; }
    if (!end) return size == 4096 ? -1 : 0;
    if (end < 19 || (memcmp(data, "HTTP/1.0 200 ", 13) != 0 &&
                     memcmp(data, "HTTP/1.1 200 ", 13) != 0)) return -1;
    pos = 0;
    while (pos + 1 < end && !(data[pos] == '\r' && data[pos + 1] == '\n')) ++pos;
    pos += 2;
    while (pos + 2 < end) {
        size_t start = pos, stop;
        while (pos + 1 < end && !(data[pos] == '\r' && data[pos + 1] == '\n')) ++pos;
        stop = pos;
        pos += 2;
        if (stop == start) break;
        if (data[start] == ' ' || data[start] == '\t') return -1;
        if (stop - start >= 18 && strncasecmp(data + start, "Transfer-Encoding:", 18) == 0)
            return -1; /* No chunked or ambiguous framing. */
        if (stop - start >= 15 && strncasecmp(data + start, "Content-Length:", 15) == 0) {
            size_t p = start + 15;
            if (++count != 1) return -1;
            while (p < stop && (data[p] == ' ' || data[p] == '\t')) ++p;
            if (p == stop || !isdigit((unsigned char)data[p])) return -1;
            while (p < stop && isdigit((unsigned char)data[p])) {
                length = length * 10 + (size_t)(data[p++] - '0');
                if (length > 65536) return -1;
            }
            while (p < stop && (data[p] == ' ' || data[p] == '\t')) ++p;
            if (p != stop) return -1;
        }
    }
    if (count != 1 || length == 0) return -1;
    *body_size = length;
    return (int)end;
}
