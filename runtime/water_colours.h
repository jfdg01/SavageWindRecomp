#pragma once
#include <stdint.h>
#include <string.h>

#define WATER_COLOURS_MAX 256
#define WATER_COLOURS_WAIT 300

static inline void water_colours_table(float (*table)[4], const uint8_t (*read)[16], uint32_t n, uint32_t texel) {
    for (uint32_t i = 0; i < n; i++) {
        if (texel == 16) { memcpy(table[i], read[i], 16); continue; }
        for (int k = 0; k < 4; k++) {
            float v = (read[i][k] + 0.5f) / 255.0f;
            table[i][k] = v > 1.0f ? 1.0f : v;
        }
    }
}

void water_colour_read(const void *texel, uint32_t size);
