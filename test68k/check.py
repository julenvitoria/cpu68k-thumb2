#!/usr/bin/env python3
"""Runs make test and make test-multi and compares the failures with expected.txt.

    test68k/check.py            (from anywhere; TC= and QEMU= as for make)

Exit 1 if a run has more failures than expected.txt says, or did not finish.
Fewer is good news: it says so, and expected.txt can be lowered.
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    want = {}
    for line in open(os.path.join(HERE, "expected.txt")):
        line = line.split("#")[0].split()
        if line:
            want[line[0]] = int(line[1])
    bad = False
    for target, name in (("test", "cpu68k"), ("test-multi", "multi")):
        r = subprocess.run(["make", "-s", "-C", HERE, target], capture_output=True, text=True)
        m = re.search(r"TOTAL \[\w+\] (\d+) run, (\d+) fail", r.stdout + r.stderr)
        if not m:
            print(f"{name}: no total ({target} exit {r.returncode})\n" + (r.stdout + r.stderr)[-2000:])
            bad = True
            continue
        run, fail = int(m.group(1)), int(m.group(2))
        verdict = "OK" if fail == want[name] else "FEWER" if fail < want[name] else "MORE"
        print(f"{name}: {run} run, {fail} failures (expected {want[name]}): {verdict}")
        bad |= fail > want[name]
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
