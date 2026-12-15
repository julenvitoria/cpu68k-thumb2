#!/bin/sh
# Run a harness ELF on QEMU mps2-an500 (Cortex-M7).
#   test68k/run_qemu.sh build/harness_asm.elf [-v N] data/*.bin
# QEMU= the emulator: qemu-system-arm (default), or gwemu's binary, which is a
# QEMU too (its AppRun).
QEMU=${QEMU:-qemu-system-arm}
elf=$1; shift
cd "$(dirname "$0")"
SDL_VIDEODRIVER=dummy exec "$QEMU" -M mps2-an500 -display none -serial none -monitor none \
    -semihosting-config enable=on,target=native -kernel "$elf" -append "$*" 2>&1 | grep -v '^gwemu'
