#include "../runtime/water_colours.c"
#include <stdio.h>

GameSites g_site = {.water_colours_small = 1, .water_colours_float = 2};
uint64_t rt_log_bytes;
void rt_log_capped(void) {}

static int fails;
#define CHECK(c) do { if (!(c)) { printf("line %d: %s\n", __LINE__, #c); fails++; } } while (0)

enum { N = 88 };
static uint8_t job[0x800];
static float table[N][4];
static int draws;

void guest_call(Cpu *c, uint64_t entry) {
    uint64_t step = c->x[0] + (entry == g_site.water_colours_small ? water_small.step : water_float.step);
    CHECK(!(entry == 1 ? rt_water_colours_small(c) : rt_water_colours_float(c)));
    if (LD32(step) % 2 == 0) draws++;
    ST32(step, LD32(step) + 1);
}

static Cpu start(const WaterJob *w, uint64_t source) {
    uint64_t j = (uint64_t)(uintptr_t)job;
    memset(job, 0, sizeof job);
    memset(table, 0, sizeof table);
    draws = 0;
    ST64(j + w->source, source);
    ST32(j + w->size, N);
    ST64(j + w->table, (uint64_t)(uintptr_t)table);
    return (Cpu){.x[0] = j};
}

static void colour(int i, uint32_t size) {
    float f[4] = {(float)i, 0.1f, -2.0f, 1e-3f};
    uint8_t b[4] = {(uint8_t)i, 0, 255, 127};
    water_colour_read(size == 4 ? (void *)b : (void *)f, size);
}

static void batch(const WaterJob *w, bool (*hook)(Cpu *)) {
    Cpu c = start(w, 1);
    uint64_t step = c.x[0] + w->step;
    CHECK(hook(&c) && draws == N && LD32(step) == 2 * N);
    for (int i = 0; i < N; i++) {
        CHECK(hook(&c) && table[0][1] == 0);
        colour(i, w->texel);
        colour(200, 20 - w->texel);
    }
    CHECK(!hook(&c) && draws == N);
    for (int i = 0; i < N; i++) {
        if (w->texel == 16) CHECK(table[i][0] == (float)i && table[i][1] == 0.1f && table[i][2] == -2.0f && table[i][3] == 1e-3f);
        else CHECK(table[i][0] == (i + 0.5f) / 255.0f && table[i][1] == 0.5f / 255.0f && table[i][2] == 1.0f &&
                   table[i][3] == 127.5f / 255.0f);
    }
    ST32(step, 2 * N + 1);
    CHECK(!hook(&c));
}

int main(void) {
    for (int load = 0; load < 2; load++) {
        batch(&water_small, rt_water_colours_small);
        batch(&water_float, rt_water_colours_float);
    }
    Cpu c = start(&water_small, 0);
    CHECK(!rt_water_colours_small(&c) && draws == 0);

    c = start(&water_small, 1);
    CHECK(rt_water_colours_small(&c));
    int waited = 0;
    while (rt_water_colours_small(&c)) waited++;
    CHECK(waited == WATER_COLOURS_WAIT - 1 && LD32(c.x[0] + water_small.step) == 0);
    CHECK(!rt_water_colours_small(&c) && draws == N);
    water_colours_reset();
    batch(&water_small, rt_water_colours_small);
    if (!fails) printf("water colours: ok\n");
    return fails != 0;
}
