#!/usr/bin/env python3
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = ROOT / "runtime"
SOURCES = {".c", ".h", ".cpp", ".m", ".mm"}
MODULE = {"runtime/log.c"}

ALLOWED = {
    ("runtime/nvn/vulkan/textrack.c", "tt_fault"),
    ("runtime/game_file_check.c", "gfc_recent_report"),
}

WRITE = re.compile(
    r"\bv?fprintf\s*\(\s*stderr\b"
    r"|\b(?:fputs|fputc|putc|fwrite)\s*\([^;]*?\bstderr\s*\)"
    r"|\b_?write\s*\(\s*(?:2|STDERR_FILENO)\s*,"
    r"|\bperror\s*\("
    r"|\bstd::cerr\b"
    r"|\bNSLog\s*\(",
    re.S,
)
FUNCTION = re.compile(r"^[A-Za-z_][\w\s\*:<>,]*?\b(\w+)\s*\([^;{]*\)\s*(?:const\s*)?\{", re.M)


TOKEN = re.compile(r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'""", re.S)


def strip_comments(text):
    def keep_literals(m):
        s = m.group(0)
        return s if s[0] in "\"'" else re.sub(r"[^\n]", " ", s)

    return TOKEN.sub(keep_literals, text)


def function_at(text, pos):
    name = None
    for m in FUNCTION.finditer(text, 0, pos):
        name = m.group(1)
    return name


def main():
    bad = []
    for path in sorted(RUNTIME.rglob("*")):
        rel = path.relative_to(ROOT).as_posix()
        if path.suffix not in SOURCES or rel in MODULE:
            continue
        text = strip_comments(path.read_text(encoding="utf-8", errors="replace"))
        for m in WRITE.finditer(text):
            if (rel, function_at(text, m.start())) in ALLOWED:
                continue
            line = text.count("\n", 0, m.start()) + 1
            bad.append(f"{rel}:{line}: {m.group(0).split(chr(10))[0].strip()}")
    for b in bad:
        print(b)
    if bad:
        print(f"{len(bad)} direct writes to stderr in runtime/: use LOG, LOG_CRASH or LOG_REPLY (runtime/log.h)")
        return 1
    print("stderr_check: every stderr write in runtime/ goes through runtime/log.h")
    return 0


if __name__ == "__main__":
    sys.exit(main())
