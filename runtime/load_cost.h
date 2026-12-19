#pragma once
#include <stdbool.h>
#include <stdint.h>

#include "perfcount.h"

typedef struct { uint64_t pc[PC_COUNT], page_faults, main_us; } LoadCounters;
typedef struct { uint64_t t; bool screen, event, paused, title; } LoadFrame;

void load_cost_counters(LoadCounters *c);
void load_cost_press(void);
void load_cost_frame(const LoadFrame *f);
bool load_cost_files_on(void);
void load_cost_file(const char *path, uint64_t bytes, uint64_t t);
