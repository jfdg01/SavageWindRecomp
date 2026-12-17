#pragma once
#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

uint64_t rt_log_bytes;
void rt_log_capped(void) {}
int rt_log_stamp(char *msg, bool ended) { (void)msg; (void)ended; return 0; }

#ifdef __cplusplus
}
#endif
