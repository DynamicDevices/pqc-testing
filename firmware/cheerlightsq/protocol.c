/* SPDX-License-Identifier: MIT
 * Assisted-by: Briar
 */
#include "protocol.h"
#include <string.h>

static size_t string_field(uint8_t *out, const char *text, size_t length)
{
    out[0] = (uint8_t)(length >> 8);
    out[1] = (uint8_t)length;
    memcpy(out + 2, text, length);
    return length + 2;
}

size_t cq_connect(uint8_t *out, size_t capacity, const char *client_id)
{
    uint8_t body[128] = {0, 4, 'M', 'Q', 'T', 'T', 4, 0xc2, 0,
                         CQ_KEEPALIVE_SECONDS};
    size_t n = 0, pos = 10, i;
    if (!out || !client_id) return 0;
    while (n <= 32 && client_id[n]) n++;
    if (!n || n > 32) return 0;
    for (i = 0; i < n; i++) {
        char c = client_id[i];
        if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
              (c >= '0' && c <= '9') || c == '-')) return 0;
    }
    pos += string_field(body + pos, client_id, n);
    pos += string_field(body + pos, "pqc-demo", 8);
    pos += string_field(body + pos, "public-pqc-demo", 15);
    if (capacity < pos + 2) return 0;
    out[0] = 0x10;
    out[1] = (uint8_t)pos;
    memcpy(out + 2, body, pos);
    return pos + 2;
}

size_t cq_subscribe(uint8_t *out, size_t capacity, uint16_t packet_id)
{
    if (!out || capacity < 18 || !packet_id) return 0;
    out[0] = 0x82;
    out[1] = 16;
    out[2] = (uint8_t)(packet_id >> 8);
    out[3] = (uint8_t)packet_id;
    string_field(out + 4, "cheerlights", 11);
    out[17] = 0;
    return 18;
}

int cq_frame(const uint8_t *data, size_t size, size_t *body_offset)
{
    size_t i, length = 0, multiplier = 1;
    if (!data || !body_offset) return -1;
    *body_offset = 0;
    if (size < 2) return 0;
    for (i = 1; i <= 4; i++) {
        uint8_t b;
        if (i >= size) return 0;
        b = data[i];
        length += (b & 127u) * multiplier;
        if (length > CQ_PACKET_MAX - i - 1) return -1;
        if (!(b & 128u)) {
            /* Reject overlong variable-byte encodings too. */
            if (i > 1 && b == 0) return -1;
            *body_offset = i + 1;
            return size < length + i + 1 ? 0 : (int)(length + i + 1);
        }
        multiplier *= 128;
    }
    return -1;
}

int cq_connack(const uint8_t *data, size_t size)
{
    static const uint8_t expected[] = {0x20, 2, 0, 0};
    return data && size == sizeof(expected) &&
           memcmp(data, expected, sizeof(expected)) == 0;
}

int cq_suback(const uint8_t *data, size_t size, uint16_t packet_id)
{
    return data && packet_id && size == 5 && data[0] == 0x90 && data[1] == 3 &&
           data[2] == (packet_id >> 8) && data[3] == (packet_id & 255) &&
           data[4] == 0;
}

int cq_colour(const uint8_t *data, size_t size, char out[CQ_COLOUR_MAX + 1])
{
    static const char *const colours[] = {"red", "green", "blue", "cyan",
        "white", "oldlace", "magenta", "yellow", "orange", "pink", "purple"};
    size_t offset, length, i;
    int total;
    if (!out) return 0;
    out[0] = '\0';
    total = cq_frame(data, size, &offset);
    if (total <= 0 || (size_t)total != size || data[0] != 0x30 ||
        size < offset + 13 || data[offset] != 0 || data[offset + 1] != 11 ||
        memcmp(data + offset + 2, "cheerlights", 11)) return 0;
    offset += 13;
    length = size - offset;
    if (!length || length > CQ_COLOUR_MAX) return 0;
    for (i = 0; i < sizeof(colours) / sizeof(colours[0]); i++) {
        if (length == strlen(colours[i]) &&
            memcmp(data + offset, colours[i], length) == 0) {
            memcpy(out, colours[i], length + 1);
            return 1;
        }
    }
    return 0;
}
