#include "log.h"

#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "platform.h"

#define LOG_STAMP 64
#define LOG_LINE 8192

uint64_t rt_log_bytes;

static bool log_time;
static uint64_t log_t0;
static __thread bool log_midline;
static int log_crash_begun;

__attribute__((constructor)) static void log_init(void) {
    const char *e = getenv("SAVAGEWIND_LOG_TIME");
    log_t0 = plat_now_ns();
    log_time = e && strcmp(e, "0");
}

static int log_format(char *msg, const char *fmt, va_list ap) {
    int cap = LOG_LINE - LOG_STAMP;
    int n = vsnprintf(msg, (size_t)cap, fmt, ap);
    if (n < 0) return -1;
    if (n >= cap) {
        n = cap - 1;
        msg[n - 1] = '\n';
    }
    return n;
}

static int log_stamp(char *msg) {
    char s[LOG_STAMP];
    uint64_t us = (plat_now_ns() - log_t0) / 1000;
    int n = snprintf(s, sizeof s, "%llu.%06llu t%llu ", (unsigned long long)(us / 1000000),
                     (unsigned long long)(us % 1000000), (unsigned long long)plat_thread_id());
    if (n < 0 || n >= (int)sizeof s) return 0;
    memcpy(msg - n, s, (size_t)n);
    return n;
}

void rt_log(const char *fmt, ...) {
    char buf[LOG_LINE], *msg = buf + LOG_STAMP;
    va_list ap;
    va_start(ap, fmt);
    int n = log_format(msg, fmt, ap);
    va_end(ap);
    if (n < 0) return;
    bool mid = log_midline;
    log_midline = !(n > 0 && msg[n - 1] == '\n');
    if (log_time && !mid) {
        int p = log_stamp(msg);
        msg -= p;
        n += p;
    }
    uint64_t before = __atomic_fetch_add(&rt_log_bytes, (uint64_t)n, __ATOMIC_RELAXED);
    if (before >= RT_LOG_CAP) return;
    if (before + (uint64_t)n >= RT_LOG_CAP) {
        msg = buf + LOG_STAMP;
        n = snprintf(msg, LOG_LINE - LOG_STAMP, "[log] this log reached %llu MB: later lines are left out until the "
                     "next start, crash reports still come through\n", (unsigned long long)(RT_LOG_CAP >> 20));
        if (log_time) {
            int p = log_stamp(msg);
            msg -= p;
            n += p;
        }
        if (mid) {
            *--msg = '\n';
            n++;
        }
        log_midline = false;
    }
    fwrite(msg, 1, (size_t)n, stderr);
}

void rt_log_crash(const char *fmt, ...) {
    char buf[LOG_LINE], *msg = buf + LOG_STAMP;
    if (!__atomic_exchange_n(&log_crash_begun, 1, __ATOMIC_ACQ_REL)) {
        int p = log_stamp(msg);
        memcpy(msg, "crash report\n", 14);
        if (log_midline) {
            msg[-p - 1] = '\n';
            p++;
            log_midline = false;
        }
        fwrite(msg - p, 1, (size_t)p + 13, stderr);
    }
    va_list ap;
    va_start(ap, fmt);
    int n = log_format(msg, fmt, ap);
    va_end(ap);
    if (n > 0) fwrite(msg, 1, (size_t)n, stderr);
}

void rt_log_reply(const char *fmt, ...) {
    char buf[LOG_LINE], *msg = buf + LOG_STAMP;
    va_list ap;
    va_start(ap, fmt);
    int n = log_format(msg, fmt, ap);
    va_end(ap);
    if (n > 0) fwrite(msg, 1, (size_t)n, stderr);
}
