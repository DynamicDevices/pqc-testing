/* SPDX-License-Identifier: MIT. Assisted-by: Briar. */
#ifndef CHEERLIGHTSQ_RGB_H
#define CHEERLIGHTSQ_RGB_H
#include <stdint.h>
/* Exact documented names; output GRB, scaled to maximum channel brightness.
 * "off" is for startup only, not an accepted MQTT colour. No platform I/O. */
int cq_rgb(const char *name, uint8_t grb[3], unsigned brightness);
#endif
