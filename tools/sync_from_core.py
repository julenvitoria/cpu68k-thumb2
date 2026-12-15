#!/usr/bin/env python3
"""Bring here the 68000 changes made in a core that still has its own copy.

    tools/sync_from_core.py CORE_DIR [--ref origin/megacd] [--dry-run]

CORE_DIR is a checkout of the core (megacd-retro-go-sd's layout: src/m68k,
src/cpu68k, tools/gen68k.py, tools/hot68k.py, test68k). Takes its commits
after the one recorded in tools/core_sync.txt, up to REF, that touch those
paths; rewrites the paths to this repository's layout and applies them with
`git am -3`, one commit each, author and message kept; each one also records
its core commit in tools/core_sync.txt, so a run can stop anywhere.

A conflict stops `git am` as usual: fix it, `git am --continue`, write
"NAME COMMIT" (that core commit) in tools/core_sync.txt, `git commit --amend`,
and run this again. After it, run test68k (make test).
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATE = os.path.join(HERE, "core_sync.txt")

# core path -> path here (first match wins)
PATHS = [
    ("src/cpu68k/gen_offsets.sh", "tools/gen_offsets.sh"),
    ("src/cpu68k/", "src/"),
    ("src/m68k/", "m68k/"),
    ("tools/gen68k.py", "tools/gen68k.py"),
    ("tools/hot68k.py", "tools/hot68k.py"),
    ("test68k/", "test68k/"),
]


def git(*args, cwd=ROOT, **kw):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, **kw).stdout


def here_path(p):
    for src, dst in PATHS:
        if p == src or (src.endswith("/") and p.startswith(src)):
            return dst + p[len(src):]
    return None


def rewrite(patch):
    """The core's paths to ours in a format-patch mail; hunks of other files are dropped."""
    out, keep = [], True
    for line in patch.splitlines(keepends=True):
        m = re.match(r"diff --git a/(\S+) b/(\S+)", line)
        if m:
            a, b = here_path(m.group(1)), here_path(m.group(2))
            keep = a is not None and b is not None
            if keep:
                out.append(f"diff --git a/{a} b/{b}\n")
            continue
        if line.startswith("-- \n"):             # (the mail's signature: the end of the diffs)
            keep = True
        if not keep:
            continue
        m = re.match(r"(--- a/|\+\+\+ b/|rename from |rename to |copy from |copy to )(\S+)(.*)", line, re.S)
        if m and here_path(m.group(2)):
            line = m.group(1) + here_path(m.group(2)) + m.group(3)
        out.append(line)
    return "".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("core")
    ap.add_argument("--ref", default="origin/megacd")
    ap.add_argument("--dry-run", action="store_true", help="list the commits, apply nothing")
    a = ap.parse_args()
    core = os.path.abspath(a.core)
    name, base = open(STATE).read().split()[:2]
    head = git("rev-parse", a.ref, cwd=core).strip()
    paths = [p.rstrip("/") for p, _ in PATHS]
    commits = git("rev-list", "--reverse", "--no-merges", f"{base}..{head}", "--", *paths, cwd=core).split()
    print(f"{name}: {len(commits)} commit(s) to bring, {base[:10]}..{head[:10]}")
    for c in commits:
        print("  " + git("log", "-1", "--format=%h %s", c, cwd=core).strip())
    if a.dry_run:
        return
    if git("status", "--porcelain", "--untracked-files=no").strip():
        sys.exit("this repository has uncommitted changes: commit or stash them first")
    for c in commits:
        mail = git("format-patch", "-1", "--stdout", c, "--", *paths, cwd=core)
        r = subprocess.run(["git", "am", "-3"], cwd=ROOT, input=rewrite(mail), text=True)
        if r.returncode:
            sys.exit(f"git am stopped at {c[:10]}: see the top of this script")
        with open(STATE, "w") as f:
            f.write(f"{name} {c}\n")
        git("add", STATE)
        git("commit", "-q", "--amend", "--no-edit")
    if commits:
        print(f"done: tools/core_sync.txt at {commits[-1][:10]}; now make -C test68k test")


if __name__ == "__main__":
    main()
