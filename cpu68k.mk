# cpu68k.mk — include from a core's Makefile to build the Thumb-2 68000 core.
#
#   CPU68K_DIR      := lib/cpu68k-thumb2            (this folder, e.g. a submodule)
#   CPU68K_GEN_DIR  := build/cpu68k                 (where the generated files go)
#   CPU68K_DEFS     := -DCPU68K_MULTI ...           (the options: README.md)
#   CPU68K_HOT      := hot68k.txt                   (optional: the core's hot list)
#   CPU68K_CC       := arm-none-eabi-gcc            (optional: for the offsets)
#   CPU68K_CPUFLAGS := -mcpu=cortex-m7 ...          (optional: the same)
#   include $(CPU68K_DIR)/cpu68k.mk
#
# Then: CPU68K_C_SOURCES (Musashi and the C side), CPU68K_ASM_SOURCES (the
# generated handlers) and CPU68K_CFLAGS (the defines it always needs, the
# core's CPU68K_DEFS and the include folders), to add to the core's own lists.
# The core compiles every file with CPU68K_CFLAGS, the assembly too.
#
# The generator runs when the Makefile is read, into a scratch folder; a file
# is copied to CPU68K_GEN_DIR only if it changed, so nothing rebuilds for
# nothing.

CPU68K_CC       ?= $(if $(GCC_PATH),$(GCC_PATH)/)arm-none-eabi-gcc
CPU68K_CPUFLAGS ?= -mcpu=cortex-m7 -mthumb -mfloat-abi=hard -mfpu=fpv5-d16
CPU68K_GEN_DIR  ?= build/cpu68k
# (always: Musashi's 68000 byte order on a little-endian host, its full
# tables, and the hooks to the Thumb-2 core)
CPU68K_CFLAGS := -DLSB_FIRST -DTABLES_FULL -DCPU68K $(CPU68K_DEFS) \
  -I$(CPU68K_DIR)/m68k -I$(CPU68K_DIR)/src -I$(CPU68K_GEN_DIR)

CPU68K_GEN := $(shell mkdir -p $(CPU68K_GEN_DIR)/new && \
  python3 $(CPU68K_DIR)/tools/gen68k.py $(CPU68K_GEN_DIR)/new $(CPU68K_DIR)/m68k \
    $(if $(CPU68K_HOT),--hot $(CPU68K_HOT)) >/dev/null && \
  $(CPU68K_DIR)/tools/gen_offsets.sh $(CPU68K_CC) $(CPU68K_CPUFLAGS) -O2 $(CPU68K_CFLAGS) \
    > $(CPU68K_GEN_DIR)/new/cpu68k_offsets.h && \
  for f in $(CPU68K_GEN_DIR)/new/*; do \
    cmp -s $$f $(CPU68K_GEN_DIR)/$$(basename $$f) || cp $$f $(CPU68K_GEN_DIR)/; done && echo ok)
ifneq ($(CPU68K_GEN),ok)
$(error cpu68k: generating the core failed (run $(CPU68K_DIR)/tools/gen68k.py by hand to see why))
endif

CPU68K_C_SOURCES   := $(CPU68K_DIR)/m68k/m68kcpu.c $(CPU68K_DIR)/src/cpu68k.c \
                      $(CPU68K_GEN_DIR)/cpu68k_table.c   # (the jump table without CPU68K_CONST_JT)
CPU68K_ASM_SOURCES := $(CPU68K_GEN_DIR)/cpu68k_gen.S
