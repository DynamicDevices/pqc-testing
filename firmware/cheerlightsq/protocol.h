/* SPDX-License-Identifier: MIT
 * Bounded MQTT 3.1.1 subset shared by the embedded CheerLightsQ clients.
 * Assisted-by: Briar
 */
#ifndef CHEERLIGHTSQ_PROTOCOL_H
#define CHEERLIGHTSQ_PROTOCOL_H
#include <stddef.h>
#include <stdint.h>

#define CQ_PACKET_MAX 256
#define CQ_COLOUR_MAX 16
#define CQ_KEEPALIVE_SECONDS 30

/* No allocation, credentials or platform I/O. Packet builders return zero on
 * invalid input/insufficient space. The identity below is deliberately public. */
size_t cq_connect(uint8_t *out, size_t capacity, const char *client_id);
size_t cq_subscribe(uint8_t *out, size_t capacity, uint16_t packet_id);
/* Frame: 0 incomplete, -1 invalid/oversized, positive complete packet bytes.
 * Caller retains incomplete bytes, handles exactly one frame then advances. */
int cq_frame(const uint8_t *data, size_t size, size_t *body_offset);
/* Accept only an initial non-session CONNACK and an exact QoS0 SUBACK. */
int cq_connack(const uint8_t *data, size_t size);
int cq_suback(const uint8_t *data, size_t size, uint16_t packet_id);
/* Exact topic, non-retained QoS0 PUBLISH and documented ASCII colour only.
 * Zero means not an acceptable colour, never a successful negative test. */
int cq_colour(const uint8_t *data, size_t size, char out[CQ_COLOUR_MAX + 1]);
#endif
