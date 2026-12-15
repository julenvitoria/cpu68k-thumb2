# cpu68k-thumb2

*[Leer en español](README.es.md)*

A Motorola 68000 interpreter in Thumb-2 assembly for the Cortex-M7, made for the Game & Watch
(STM32H7B0) cores of [Retro-Go SD](https://github.com/sylverb/game-and-watch-retro-go-sd). It
runs the 68000 of the Mega Drive core ([gwenesis-retro-go-sd](https://github.com/julenvitoria/gwenesis-retro-go-sd))
and both 68000s of the Mega-CD core ([megacd-retro-go-sd](https://github.com/julenvitoria/megacd-retro-go-sd)).

- **Generated, not hand-written.** `tools/gen68k.py` writes one handler per operation, size
  and addressing modes (42,480 of the 65,536 opcodes run natively; the rest are illegal or
  rare and go to Musashi).
- **Musashi underneath.** It keeps Musashi's state (`m68k.h`), memory map and API shape, and
  any opcode without a native handler runs Musashi's own, so the core is always complete.
- **Fast paths for memory.** One entry per 64 KB bank: plain RAM or ROM is read and written
  in place, everything else goes through the bank's handlers.
- **ITCM where it matters.** The hottest handlers (by a profile of what games run) and a
  two-level jump table go to zero-wait ITCM; the rest runs from wherever the core's code is.
- **Tested.** `test68k/` runs [SingleStepTests/680x0](https://github.com/SingleStepTests/680x0)
  (about a million single instructions) on QEMU's Cortex-M7: the same results as Musashi, but
  for two documented cases.

In the Mega Drive core, measured on the console against the same core with Musashi, the CPU
load went down by 10 to 16 points at the same 60 fps (Sonic 2 71.8% → 62.3%, Gunstar Heroes
82.5% → 66.2%, Streets of Rage 2 72.1% → 59.3%).

## Layout

| Path | What |
| ---- | ---- |
| `tools/gen68k.py` | The generator: `cpu68k_gen.S` (the handlers), `cpu68k_table.c` (the jump table, run-length), `cpu68k_fallback.h` (the thunks to Musashi). |
| `tools/gen_offsets.sh`, `src/offsets.c` | The offsets of the CPU state for the assembly (`cpu68k_offsets.h`). |
| `tools/hot68k.py` | Chooses the handlers that go to ITCM, from opcode counts of a core's games. |
| `src/cpu68k.c`, `src/cpu68k.h` | The C side: init, memory maps, the run loop, the slow memory accesses. |
| `m68k/` | Musashi 3.3, Genesis Plus GX's version as Gwenesis keeps it, with the hooks for this core (`-DCPU68K`). |
| `test68k/` | The SingleStepTests harness (QEMU `mps2-an500`), see its README. |
| `cpu68k.mk` | The Makefile fragment a core includes. |

## Using it in a core

Add it as a submodule and include `cpu68k.mk`:

```make
CPU68K_DIR     := lib/cpu68k-thumb2
CPU68K_GEN_DIR := build/cpu68k
CPU68K_DEFS    := -DCPU68K_CONST_JT          # the options below
CPU68K_HOT     := hot68k.txt                  # optional: the core's hot list
include $(CPU68K_DIR)/cpu68k.mk

C_SOURCES   += $(CPU68K_C_SOURCES)
ASM_SOURCES += $(CPU68K_ASM_SOURCES)
CFLAGS      += $(CPU68K_CFLAGS)              # the assembly too
```

The generator runs when the Makefile is read (Python 3, no packages). Then, in C:

```c
m68k_init();                       /* Musashi's state, as before */
/* fill m68k.memory_map[0..255]: base (host address of the bank) and handlers */
cpu68k_init();                     /* the jump table */
cpu68k_map_update();               /* after any change to the memory map */
m68k_pulse_reset();
cpu68k_run(cycles);                /* instead of m68k_run(): same units */
```

- **Cycles** are Gwenesis' master cycles: 7 per 68000 cycle (a Mega Drive's 68000 runs at the
  master clock / 7). Another machine multiplies its 68000 cycle budget by 7.
- **Memory**: `memory_map[bank].base` is the host address of the 64 KB bank, in Gwenesis' byte
  order (16-bit words in host order: byte `A` is at `base[A ^ 1]`). A bank with handlers goes
  through them; `cpu68k_set_page()` marks banks whose handlers only read or write `base` as
  plain memory. A long that straddles two banks is read from the first bank's host page.
- **Interrupts and reset** are Musashi's (`m68k_set_irq()`, `m68k_pulse_reset()`), unchanged.

The linker script places three sections: `.cpu68k_itcm*` (hot handlers, in ITCM), and with
`CPU68K_ITCM_JT` `.cpu68k_itcm0` at ITCM address 0 (`KEEP`); `.rodata.cpu68k_jt` holds the
whole jump table with `CPU68K_CONST_JT`. Without an ITCM, map `.cpu68k_itcm*` with `.text`.

### Options (`CPU68K_DEFS`)

| Define | What |
| ------ | ---- |
| `CPU68K_CONST_JT` | The 256 KB jump table as read-only data (flash), built by the generator, instead of in RAM at `cpu68k_init()`. |
| `CPU68K_ITCM_JT` | A two-level jump table in ITCM (a page per 16 opcodes, 4 KB + 32 bytes per page). Needs the core's hot list (`CPU68K_HOT`). |
| `CPU68K_MULTI` | More than one 68000 (the Mega-CD's two): the code is shared and runs the CPU `m68k_cur` points at; each CPU after the first gets its own maps with `cpu68k_set_maps()` before its `m68k_init()`. |
| `CPU68K_IDLE_SKIP` | A main CPU spinning on `TST.B/W abs.w` + `BNE/BEQ` to itself, on RAM at `$FFFF8000` and up, skips to the end of its run. Mega Drive RAM; check it suits the machine. |
| `GWENESIS_MCD` | Mega-CD only: polling detection, the main CPU's bus refresh delay (as Genesis Plus GX) and code run from a bank of handlers (1M Word RAM). Needs the core's `shared.h` on the include path. |
| `CPU68K_PROF_H` | `'"header.h"'` with `PROF_ENTER()` / `PROF_LEAVE()` around each CPU's run, for a core's profiler. |
| `CPU68K_OPHIST` | (host builds) counts the opcodes run in `cpu68k_ophist[65536]`, for `tools/hot68k.py`. |

### The hot list

Which handlers go to ITCM depends on what the games run. Count the opcodes of a few games
with a host build (`-DCPU68K_OPHIST`), one `opcode count` per line and game, then:

```sh
tools/hot68k.py --elf core.elf --bytes 26000 game1.txt game2.txt ... > hot68k.txt
```

Without a list, the generator guesses from the instruction families (no two-level table).

## Testing

```sh
cd test68k
make data SST=/path/to/680x0/68000/v1   # once: the tests to binary
make test                               # the Thumb-2 core on QEMU
make test-musashi                       # Musashi, the reference
```

`TC=` is the toolchain prefix (`arm-none-eabi-` on the PATH by default), `QEMU=` the emulator
(`qemu-system-arm` by default). Today: 821,973 tests, 10,256 failures against Musashi's
10,254. Both share the data's known quirks (see `test68k/README.md`); the two extra are the
long that straddles two banks.

## Keeping cores in step

Fixes are made here, checked with `test68k`, and each core moves its submodule:
`git submodule update --remote lib/cpu68k-thumb2`, build, test. Dependabot can open that pull
request in each core by itself (`.github/dependabot.yml` there, ecosystem `gitsubmodule`).

While a core still has its own copy (the Mega-CD core, until it moves to the submodule),
`tools/sync_from_core.py CORE_DIR` brings its commits here, one by one, with the paths of this
repository; `tools/core_sync.txt` says up to which core commit. `.github/workflows/sync.yml`
does it every day by itself: with new commits it runs the SingleStepTests on QEMU
(`test68k/check.py`, against `test68k/expected.txt`) and opens a pull request with both
results, which you merge; a conflict opens an issue instead. GitHub Actions must be allowed to
open pull requests (Settings → Actions → General → Workflow permissions).

Musashi's own upstream, Genesis Plus GX's `core/m68k`, is watched once a month by
`.github/workflows/upstream.yml`: a commit there after the date in `tools/upstream.txt` opens
an issue to look at.

## Licence and credits

- `tools/`, `src/`, `test68k/`, `cpu68k.mk`: MIT (`LICENSE`), julenvitoria.
- `m68k/`: Musashi, © 1998-2001 Karl Stenerud, free for any non-commercial purpose (see
  `m68k/readme.txt`), with Eke-Eke's changes for Genesis Plus GX and bzhxx's for Gwenesis.
  The core links Musashi in, so a program built with it carries Musashi's terms.
- The tests: [SingleStepTests/680x0](https://github.com/SingleStepTests/680x0) (not included).
