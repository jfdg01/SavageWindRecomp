#include <stdatomic.h>

#include "game_sites.h"
#include "hle.h"
#include "water_colours.h"

typedef struct {
    uint32_t source, step, size, table, texel;
    uint8_t read[WATER_COLOURS_MAX][16];
    _Atomic uint32_t nread;
    uint32_t waited;
    bool one_by_one, running;
} WaterJob;

static WaterJob water_small = {.source = 0x660, .step = 0x688, .size = 0x778, .table = 0x780, .texel = 4};
static WaterJob water_float = {.source = 0x648, .step = 0x670, .size = 0x760, .table = 0x768, .texel = 16};

RT_ON_RESET(water_colours_reset) {
    WaterJob *jobs[] = {&water_small, &water_float};
    for (int i = 0; i < 2; i++) {
        atomic_store(&jobs[i]->nread, 0);
        jobs[i]->waited = 0;
        jobs[i]->one_by_one = jobs[i]->running = false;
    }
}

void water_colour_read(const void *texel, uint32_t size) {
    WaterJob *w = size == water_small.texel ? &water_small : &water_float;
    uint32_t n = atomic_load(&w->nread);
    if (size != w->texel || n >= WATER_COLOURS_MAX) return;
    memcpy(w->read[n], texel, size);
    atomic_store(&w->nread, n + 1);
}

static bool water_job(Cpu *c, WaterJob *w, uint64_t entry) {
    uint64_t job = c->x[0];
    if (w->running) return false;
    uint32_t n = LD32(job + w->size), step = LD32(job + w->step);
    if (!LD64(job + w->source) || !n || n > WATER_COLOURS_MAX || w->one_by_one) return false;
    if (step == 0) {
        atomic_store(&w->nread, 0);
        w->waited = 0;
        w->running = true;
        for (uint32_t i = 0; i < 2 * n; i++) {
            Cpu call = *c;
            guest_call(&call, entry);
        }
        w->running = false;
        return true;
    }
    if (step != 2 * n) return false;
    if (atomic_load(&w->nread) < n) {
        if (++w->waited < WATER_COLOURS_WAIT) return true;
        LOG("[water] %u of %u colours read back: one by one, as the game does\n", atomic_load(&w->nread), n);
        w->one_by_one = true;
        ST32(job + w->step, 0);
        return false;
    }
    water_colours_table((void *)(uintptr_t)LD64(job + w->table), w->read, n, w->texel);
    return false;
}

bool rt_water_colours_small(Cpu *c) { return water_job(c, &water_small, g_site.water_colours_small); }
bool rt_water_colours_float(Cpu *c) { return water_job(c, &water_float, g_site.water_colours_float); }
