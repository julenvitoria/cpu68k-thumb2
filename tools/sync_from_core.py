#!/usr/bin/env python3
"""Bring here the 68000 changes made in a core that still has its own copy.

    tools/sync_from_core.py CORE_DIR [--ref origin/megacd] [--dry-run]

CORE_DIR is a checkout of the core (megacd-retro-go-sd's layout: src/m68k,
src/cpu68k, tools/gen68k.py, tools/hot68k.py, test68k), fetched first (git
fetch: REF must be there). Takes its commits after the one recorded in
tools/core_sync.txt, up to REF, that touch those paths, and brings each one
as a commit here, author, date and message kept: every file it changed is
merged three ways (git merge-file: the core's file before and after, and
ours, which has its own changes). Each commit also records its core commit
in tools/core_sync.txt, so a run can stop anywhere.

A conflict stops it with the markers in the files: fix them, then
`git add` them and `git commit -C CORE_COMMIT` after writing "NAME COMMIT"
in tools/core_sync.txt, and run this again. After it, make -C test68k test.
"""
import argparse
import os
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


def show(core, rev, path):
    """A file of the core at rev, or None where it does not exist."""
    r = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=core, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def bring(core, c, name):
    """One core commit, merged into the working tree and committed. -> False on a conflict."""
    changed = git("diff-tree", "--no-commit-id", "-r", "--name-status", "-M", f"{c}^", c, cwd=core).splitlines()
    conflicts = []
    for line in changed:
        st, *ps = line.split("\t")
        old, new = ps[0], ps[-1]
        if here_path(new) is None and here_path(old) is None:
            continue
        dst = os.path.join(ROOT, here_path(new) or here_path(old))
        if st == "D":
            if os.path.exists(dst):
                git("rm", "-q", os.path.relpath(dst, ROOT))
            continue
        base, theirs = show(core, f"{c}^", old), show(core, c, new)
        if st.startswith("R") and here_path(old) and here_path(old) != here_path(new):
            git("mv", here_path(old), here_path(new))
        if base is None or not os.path.exists(dst):
            open(dst, "wb").write(theirs)            # (a new file: as it is)
        else:
            tmp = [dst + ".base", dst + ".theirs"]
            open(tmp[0], "wb").write(base)
            open(tmp[1], "wb").write(theirs)
            r = subprocess.run(["git", "merge-file", "-L", "here", "-L", f"{name} {c[:10]}^", "-L", f"{name} {c[:10]}",
                                dst, tmp[0], tmp[1]], cwd=ROOT)
            for t in tmp:
                os.remove(t)
            if r.returncode:
                conflicts.append(os.path.relpath(dst, ROOT))
        mode = git("ls-tree", c, "--", new, cwd=core).split()[0]
        os.chmod(dst, 0o755 if mode == "100755" else 0o644)
        git("add", os.path.relpath(dst, ROOT))
    if conflicts:
        print("conflicts in: " + ", ".join(conflicts))
        return False
    with open(STATE, "w") as f:
        f.write(f"{name} {c}\n")
    git("add", STATE)
    meta = git("log", "-1", "--format=%an <%ae>%n%aI", c, cwd=core).splitlines()
    msg = git("log", "-1", "--format=%B", c, cwd=core)
    # (the committer's date too: the same core commits on the same base make the same
    # commits here, so a scheduled run that finds nothing new changes nothing)
    subprocess.run(["git", "commit", "-q", "--author", meta[0], "--date", meta[1], "-F", "-"],
                   cwd=ROOT, input=msg, text=True, check=True, env={**os.environ, "GIT_COMMITTER_DATE": meta[1]})
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("core")
    ap.add_argument("--ref", default="origin/megacd")
    ap.add_argument("--dry-run", action="store_true", help="list the commits, apply nothing")
    a = ap.parse_args()
    core = os.path.abspath(a.core)
    name, base = open(STATE).read().split()[:2]
    try:
        head = git("rev-parse", "--verify", a.ref + "^{commit}", cwd=core).strip()
    except subprocess.CalledProcessError:
        sys.exit(f"{a.ref} is not in {core}: git fetch there first")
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
        if not bring(core, c, name):
            sys.exit(f"stopped at {c[:10]}: see the top of this script")
    if commits:
        print(f"done: tools/core_sync.txt at {commits[-1][:10]}; now make -C test68k test")


if __name__ == "__main__":
    main()
