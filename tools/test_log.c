#include <regex.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "log.h"

extern uint64_t rt_log_bytes;

uint64_t plat_now_ns(void) { return 1500000000ull; }
uint64_t plat_thread_id(void) { return 42; }

static FILE *out;
static int fails;

static void capture(void) {
    fflush(stderr);
    out = tmpfile();
    dup2(fileno(out), 2);
}

static char *taken(void) {
    static char buf[1 << 16];
    fflush(stderr);
    rewind(out);
    size_t got = fread(buf, 1, sizeof buf - 1, out);
    buf[got] = 0;
    fclose(out);
    capture();
    return buf;
}

static void expect(bool ok, const char *what, const char *got) {
    if (ok) return;
    fails++;
    fprintf(stdout, "FAIL %s\n  got: %.200s\n", what, got);
}

static bool matches(const char *pattern, const char *s) {
    regex_t re;
    if (regcomp(&re, pattern, REG_EXTENDED | REG_NOSUB)) return false;
    bool ok = !regexec(&re, s, 0, NULL, 0);
    regfree(&re);
    return ok;
}

int main(void) {
    const char *e = getenv("SAVAGEWIND_LOG_TIME");
    bool timed = e && strcmp(e, "0");
    const char *stamp = "0\\.000000 t42 ";
    char pat[256];
    capture();

    LOG("one\n");
    LOG("two ");
    LOG("pieces\n");
    char *s = taken();
    snprintf(pat, sizeof pat, "^%sone\n%stwo pieces\n$", timed ? stamp : "", timed ? stamp : "");
    expect(matches(pat, s), "a line of log carries the time once, also in pieces", s);

    static char longline[10000];
    memset(longline, 'x', sizeof longline - 2);
    longline[sizeof longline - 2] = '\n';
    LOG("%s", longline);
    LOG("next\n");
    s = taken();
    char *nl = strchr(s, '\n');
    expect(nl && nl - s < 8192, "a line cut at 8 KB stays under 8 KB", s);
    snprintf(pat, sizeof pat, "\n%snext\n$", timed ? stamp : "");
    expect(nl && matches(pat, nl), "a line cut at 8 KB ends in a newline, and the next one starts clean", nl ? nl : s);

    uint64_t before = rt_log_bytes;
    LOG_REPLY("reply\n");
    s = taken();
    expect(!strcmp(s, "reply\n"), "a reply has no time", s);
    expect(rt_log_bytes == before, "a reply stays out of the cap", s);

    rt_log_bytes = RT_LOG_CAP - 4;
    LOG("over the cap\n");
    LOG("after the cap\n");
    s = taken();
    snprintf(pat, sizeof pat, "^%s\\[log\\] this log reached 256 MB", timed ? stamp : "");
    expect(matches(pat, s) && !strstr(s, "cap\n"), "the cap stops lines of log, with a notice that has the time", s);

    rt_log_bytes = 0;
    LOG("open ");
    rt_log_bytes = RT_LOG_CAP;
    LOG_CRASH("crash line\n");
    LOG_CRASH("second line\n");
    s = taken();
    snprintf(pat, sizeof pat, "^%sopen \n%scrash report\ncrash line\nsecond line\n$", timed ? stamp : "", stamp);
    expect(matches(pat, s), "a crash report starts with the time and thread, and passes the full log", s);

    if (fails) return 1;
    fprintf(stdout, "test_log: ok (%s)\n", timed ? "timed" : "untimed");
    return 0;
}
