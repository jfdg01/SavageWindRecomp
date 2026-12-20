#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../runtime/hle.h"
#include "../runtime/rt.h"
#include "test_log_stub.h"

static char g_log[8192];
#undef LOG
#define LOG(...) snprintf(g_log + strlen(g_log), sizeof g_log - strlen(g_log), __VA_ARGS__)
#include "../runtime/load_cost.c"

int g_prof_on;
uint32_t g_prof_gen;
static char g_phases[64];
uint32_t prof_register(ProfSite *s) { return s->id = 1; }
void prof_put_gen(uint32_t gen, uint32_t kind, uint32_t site, uint64_t t0, uint64_t t1, uint64_t val) {
    (void)gen, (void)site, (void)t0, (void)val;
    if (kind == PROF_COUNTER) g_phases[strlen(g_phases)] = (char)('0' + t1);
}

#define MS 1000000ull
static LoadCounters g_now;
static uint64_t g_t;

void load_cost_counters(LoadCounters *c) { *c = g_now; }

enum { PLAY = 0, SCREEN = 1, EVENT = 2, PAUSED = 4, TITLE = 8 };
static void run(int state, int n_ms, int frame_ms) {
    for (int at = 0; at < n_ms; at += frame_ms) {
        g_t += (uint64_t)frame_ms * MS;
        load_cost_frame(&(LoadFrame){g_t, state & SCREEN, state & EVENT, state & PAUSED, state & TITLE});
    }
}

static double value(const char *line, const char *key) {
    const char *l = strstr(g_log, line);
    assert(l);
    char k[64];
    snprintf(k, sizeof k, " %s=", key);
    const char *v = strstr(l, k);
    assert(v && v < strchr(l, '\n'));
    return atof(v + strlen(k));
}
static int lines(const char *line) {
    int n = 0;
    for (const char *p = g_log; (p = strstr(p, line)); p++) n++;
    return n;
}
static void fresh(void) { load_cost_reset(); g_log[0] = 0; run(PLAY, 100, 10); memset(g_phases, 0, sizeof g_phases); }

static void test_travel(void) {
    fresh();
    g_prof_on = 1;
    run(PAUSED, 500, 10);
    run(EVENT, 120, 10);
    g_now.pc[PC_FILE_BYTES] += 3 << 20, g_now.pc[PC_FILE_READS] += 7, g_now.pc[PC_YAZ0_CALLS] += 2;
    g_now.pc[PC_YAZ0_NS] += 40 * MS, g_now.main_us += 90000, g_now.page_faults += 11;
    run(SCREEN | EVENT, 3000, 20);
    run(EVENT, 200, 10);
    assert(!g_log[0]);
    run(PLAY, 10, 10);
    g_prof_on = 0;
    assert(!strcmp(g_phases, "123"));
    assert(value("cost", "before_ms") == 130 && value("cost", "screen_ms") == 2990 && value("cost", "after_ms") == 200);
    assert(value("cost", "total_ms") == 3320);
    assert(value("cost", "disk_mb") == 3 && value("cost", "disk_reads") == 7 && value("cost", "page_faults") == 11);
    assert(value("cost", "yaz0_calls") == 2 && value("cost", "yaz0_ms_sum") == 40 && value("cost", "main_cpu_ms") == 90);
    assert(value("cost", "frames") == 12 + 150 + 20);
    assert(!lines("after seconds"));
    run(PLAY, 50, 50);
    g_now.pc[PC_BUILD_WAITS] += 4, g_now.pc[PC_BUILD_WAIT_NS] += 6 * MS;
    run(PLAY, 6000, 10);
    assert(lines("after seconds") == 1 && value("after seconds", "slowest_frame_ms") == 50);
    assert(!strstr(g_log, "seconds=1") && strstr(g_log, "seconds=2.00 "));
    assert(value("after seconds", "frames_over_33ms") == 1 && value("after seconds", "pipeline_waits") == 4);
}

static void test_continue(void) {
    fresh();
    run(TITLE, 4000, 10);
    load_cost_press(), run(TITLE, 1000, 10);
    load_cost_press(), run(TITLE, 600, 10);
    run(PLAY, 100, 10);
    run(SCREEN, 5000, 10);
    run(SCREEN | EVENT, 100, 10);
    run(PLAY, 10, 10);
    assert(lines("cost") == 1 && value("cost", "before_ms") == 700 && value("cost", "screen_ms") == 5100);
    assert(value("cost", "after_ms") == 0 && value("cost", "total_ms") == 5800);
}

static void test_second_load(void) {
    fresh();
    run(SCREEN, 1000, 10);
    run(PLAY, 1000, 10);
    run(EVENT, 100, 10);
    run(SCREEN, 1000, 10);
    run(PLAY, 10, 10);
    assert(lines("cost") == 2 && lines("after seconds") == 1);
    assert(strstr(g_log, "seconds=1.10 "));
    run(PLAY, 5100, 10);
    assert(lines("after seconds") == 2);
}

static void test_one_load(void) {
    fresh();
    run(EVENT, 100, 10);
    run(PLAY, 100, 10);
    assert(!g_log[0]);
    run(SCREEN, 1000, 10);
    run(EVENT, 300, 10);
    run(SCREEN, 500, 10);
    run(PLAY, 10, 10);
    assert(lines("cost") == 1 && value("cost", "before_ms") == 0);
    assert(value("cost", "screen_ms") == 1500 && value("cost", "after_ms") == 300);

    fresh();
    run(SCREEN, 1000, 10);
    run(TITLE, 8000, 10);
    assert(!g_log[0]);
}

static void read_file(const char *path, int mb) {
    g_now.pc[PC_FILE_READS]++, g_now.pc[PC_FILE_BYTES] += (uint64_t)mb << 20;
    if (load_cost_files_on()) load_cost_file(path, (uint64_t)mb << 20, g_t);
}

static void test_files(void) {
    fresh();
    read_file("Old.sbfres", 5);
    run(PLAY, 10, 10);
    assert(!lines("file path"));

    setenv("SAVAGEWIND_LOAD_FILES", "1", 1);
    fresh();
    read_file("Old.sbfres", 5);
    run(SCREEN, 100, 10);
    read_file("Map/A.pack", 2);
    run(SCREEN, 100, 10);
    read_file("Map/B.pack", 1), read_file("Map/A.pack", 3);
    run(PLAY, 10, 10);
    assert(lines("file path") == 2 && !strstr(g_log, "Old.sbfres"));
    assert(value("path=Map/A.pack", "reads") == 2 && value("path=Map/A.pack", "mb") == 5);
    assert(value("path=Map/A.pack", "first_ms") == 90 && value("path=Map/B.pack", "first_ms") == 190);
    assert(value("path=Map/A.pack", "mb") + value("path=Map/B.pack", "mb") == value("cost", "disk_mb"));

    fresh();
    run(SCREEN, 100, 10);
    run(PLAY, 10, 10);
    assert(lines("cost") == 1 && !lines("file path"));
    unsetenv("SAVAGEWIND_LOAD_FILES");
}

int main(void) {
    test_files();
    test_travel();
    test_continue();
    test_second_load();
    test_one_load();
    puts("load cost: ok");
    return 0;
}
