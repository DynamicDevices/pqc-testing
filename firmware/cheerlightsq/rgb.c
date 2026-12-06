/* SPDX-License-Identifier: MIT. Assisted-by: Briar. */
#include "rgb.h"
#include <stddef.h>
#include <string.h>

int cq_rgb(const char *name, uint8_t grb[3], unsigned brightness)
{
    static const struct { const char *name; uint8_t r, g, b; } colours[] = {
        {"red", 255, 0, 0}, {"green", 0, 128, 0}, {"blue", 0, 0, 255},
        {"cyan", 0, 255, 255}, {"white", 255, 255, 255}, {"oldlace", 253, 245, 230},
        {"magenta", 255, 0, 255}, {"yellow", 255, 255, 0}, {"orange", 255, 165, 0},
        {"pink", 255, 192, 203}, {"purple", 128, 0, 128}, {"off", 0, 0, 0}
    };
    if (!grb) return 0;
    memset(grb, 0, 3);
    if (!name || brightness > 16) return 0;
    for (size_t i = 0; i < sizeof(colours) / sizeof(colours[0]); ++i) {
        if (strcmp(name, colours[i].name)) continue;
        grb[0] = (colours[i].g * brightness + 127) / 255;
        grb[1] = (colours[i].r * brightness + 127) / 255;
        grb[2] = (colours[i].b * brightness + 127) / 255;
        return 1;
    }
    return 0;
}
