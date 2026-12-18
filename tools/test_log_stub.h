#pragma once
#include <stdarg.h>
#include <stdio.h>

#ifdef __cplusplus
extern "C" {
#endif

static void test_log_write(const char *fmt, va_list ap) { vfprintf(stderr, fmt, ap); }
void rt_log(const char *fmt, ...) { va_list ap; va_start(ap, fmt); test_log_write(fmt, ap); va_end(ap); }
void rt_log_crash(const char *fmt, ...) { va_list ap; va_start(ap, fmt); test_log_write(fmt, ap); va_end(ap); }
void rt_log_reply(const char *fmt, ...) { va_list ap; va_start(ap, fmt); test_log_write(fmt, ap); va_end(ap); }

#ifdef __cplusplus
}
#endif
