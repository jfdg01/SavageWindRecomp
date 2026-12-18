#include "load_cost.h"

#include <string.h>

#include "hle.h"
#include "prof.h"
#include "rt.h"

#define AFTER_NS 5000000000ull
#define SLOW_FRAME_NS 33000000ull

typedef struct { uint64_t t, frame; LoadCounters c; } Mark;

static _Atomic bool g_pressed;
static struct {
    uint64_t frame, prev_t;
    bool asked, from_title, loading, screen;
    Mark ask;
    uint64_t up_first, up_at, screen_ns;
    bool after;
    Mark end;
    uint64_t slowest_ns, slow_frames;
} g_load;

RT_ON_RESET(load_cost_reset) { memset(&g_load, 0, sizeof g_load); atomic_store(&g_pressed, false); }

void load_cost_press(void) { atomic_store_explicit(&g_pressed, true, memory_order_relaxed); }

static Mark mark(uint64_t t) {
    Mark m = {.t = t, .frame = g_load.frame};
    load_cost_counters(&m.c);
    return m;
}

static unsigned long long ms(uint64_t ns) { return (ns + 500000) / 1000000; }

static void log_cost(const Mark *a, const Mark *b) {
    uint64_t d[PC_COUNT];
    for (int i = 0; i < PC_COUNT; i++) d[i] = b->c.pc[i] - a->c.pc[i];
    unsigned long long before = ms(g_load.up_first - a->t), screen = ms(g_load.screen_ns);
    unsigned long long after = ms(b->t - g_load.up_first - g_load.screen_ns);
    LOG("[load] cost total_ms=%llu before_ms=%llu screen_ms=%llu after_ms=%llu"
        " disk_reads=%llu disk_mb=%.1f disk_ms_sum=%llu"
        " main_cpu_ms=%llu astc_ms_sum=%llu yaz0_ms_sum=%llu yaz0_calls=%llu core_wait_ms_sum=%llu core_waits=%llu"
        " upload_mb=%.1f gpu_wait_ms_sum=%llu pipelines=%llu pipeline_waits=%llu pipeline_wait_ms=%llu"
        " page_faults=%llu frames=%llu\n",
        before + screen + after, before, screen, after,
        (unsigned long long)d[PC_FILE_READS], d[PC_FILE_BYTES] / 1048576.0, ms(d[PC_FILE_NS]),
        (unsigned long long)(b->c.main_us - a->c.main_us + 500) / 1000, ms(d[PC_ASTC_NS]), ms(d[PC_YAZ0_NS]),
        (unsigned long long)d[PC_YAZ0_CALLS], ms(d[PC_CORE_WAIT_NS]), (unsigned long long)d[PC_CORE_WAITS],
        d[PC_UPLOAD_BYTES] / 1048576.0, ms(d[PC_GPU_WAIT_NS]), (unsigned long long)d[PC_BUILDS],
        (unsigned long long)d[PC_BUILD_WAITS], ms(d[PC_BUILD_WAIT_NS]),
        (unsigned long long)(b->c.page_faults - a->c.page_faults), (unsigned long long)(b->frame - a->frame));
}

static void log_after(uint64_t t) {
    Mark now = mark(t);
    const Mark *a = &g_load.end;
    LOG("[load] after seconds=%.2f slowest_frame_ms=%.1f frames_over_33ms=%llu pipeline_waits=%llu pipeline_wait_ms=%llu\n",
        (t - a->t) / 1e9, g_load.slowest_ns / 1e6, (unsigned long long)g_load.slow_frames,
        (unsigned long long)(now.c.pc[PC_BUILD_WAITS] - a->c.pc[PC_BUILD_WAITS]),
        ms(now.c.pc[PC_BUILD_WAIT_NS] - a->c.pc[PC_BUILD_WAIT_NS]));
    g_load.after = false;
}

enum { PHASE_ASK = 1, PHASE_SCREEN, PHASE_CONTROL };

static void ask(uint64_t t) {
    g_load.ask = mark(t);
    g_load.asked = true;
    SW_COUNT("load phase", PHASE_ASK);
}

void load_cost_frame(const LoadFrame *f) {
    bool pressed = atomic_exchange_explicit(&g_pressed, false, memory_order_relaxed);
    bool control = !f->screen && !f->title && (!f->event || f->paused);
    g_load.frame++;
    if (g_load.after) {
        uint64_t ns = f->t - g_load.prev_t;
        if (ns > g_load.slowest_ns) g_load.slowest_ns = ns;
        g_load.slow_frames += ns > SLOW_FRAME_NS;
        if (f->screen || f->t - g_load.end.t >= AFTER_NS) log_after(f->t);
    }
    g_load.prev_t = f->t;

    if (!g_load.loading) {
        if (f->title) {
            if (pressed || !g_load.from_title) ask(f->t);
            g_load.from_title = true;
        } else if (f->screen || !control) {
            if (!g_load.asked) ask(f->t);
        } else if (!g_load.from_title) g_load.asked = false;
        if (f->screen) {
            g_load.loading = true, g_load.up_first = f->t, g_load.screen_ns = 0;
            SW_COUNT("load phase", PHASE_SCREEN);
        }
    }
    if (f->screen && !g_load.screen) g_load.up_at = f->t;
    if (!f->screen && g_load.screen) g_load.screen_ns += f->t - g_load.up_at;
    g_load.screen = f->screen;
    if (!g_load.loading || f->screen || (!control && !f->title)) return;

    if (control) {
        g_load.end = mark(f->t);
        log_cost(&g_load.ask, &g_load.end);
        SW_COUNT("load phase", PHASE_CONTROL);
        g_load.after = true, g_load.slowest_ns = g_load.slow_frames = 0;
    }
    g_load.loading = g_load.asked = g_load.from_title = false;
}
