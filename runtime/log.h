#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#ifndef RT_LOG_CAP
#define RT_LOG_CAP (256ull << 20)
#endif

void rt_log(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
void rt_log_crash(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
void rt_log_reply(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

#define LOG(...) rt_log(__VA_ARGS__)
#define LOG_CRASH(...) rt_log_crash(__VA_ARGS__)
#define LOG_REPLY(...) rt_log_reply(__VA_ARGS__)

#ifdef __cplusplus
}
#endif
