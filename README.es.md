# cpu68k-thumb2

*[Read in English](README.md)*

Un intérprete del Motorola 68000 en ensamblador Thumb-2 para el Cortex-M7, hecho para los
cores de la Game & Watch (STM32H7B0) con [Retro-Go SD](https://github.com/sylverb/game-and-watch-retro-go-sd).
Mueve el 68000 del core de Mega Drive ([gwenesis-retro-go-sd](https://github.com/julenvitoria/gwenesis-retro-go-sd))
y los dos 68000 del core de Mega-CD ([megacd-retro-go-sd](https://github.com/julenvitoria/megacd-retro-go-sd)).

- **Generado, no escrito a mano.** `tools/gen68k.py` escribe un handler por operación, tamaño
  y modos de direccionamiento (42.480 de los 65.536 opcodes van nativos; el resto son ilegales
  o raros y van a Musashi).
- **Musashi debajo.** Mantiene el estado de Musashi (`m68k.h`), su mapa de memoria y la forma
  de su API, y cualquier opcode sin handler propio ejecuta el de Musashi: el core siempre está
  completo.
- **Memoria por vía rápida.** Una entrada por banco de 64 KB: la RAM o ROM normal se lee y
  escribe en su sitio; lo demás pasa por los handlers del banco.
- **ITCM donde cuenta.** Los handlers más usados (según lo que ejecutan los juegos) y una
  tabla de saltos de dos niveles van a la ITCM, sin esperas; el resto corre donde esté el
  código del core.
- **Probado.** `test68k/` pasa [SingleStepTests/680x0](https://github.com/SingleStepTests/680x0)
  (cerca de un millón de instrucciones sueltas) en el Cortex-M7 de QEMU: los mismos resultados
  que Musashi, salvo dos casos documentados.

En el core de Mega Drive, medido en la consola frente al mismo core con Musashi, el uso de CPU
bajó de 10 a 16 puntos a los mismos 60 fps (Sonic 2 71,8 % → 62,3 %, Gunstar Heroes
82,5 % → 66,2 %, Streets of Rage 2 72,1 % → 59,3 %).

## Contenido

| Ruta | Qué es |
| ---- | ------ |
| `tools/gen68k.py` | El generador: `cpu68k_gen.S` (los handlers), `cpu68k_table.c` (la tabla de saltos, comprimida), `cpu68k_fallback.h` (los saltos a Musashi). |
| `tools/gen_offsets.sh`, `src/offsets.c` | Los offsets del estado de la CPU para el ensamblador (`cpu68k_offsets.h`). |
| `tools/hot68k.py` | Elige los handlers que van a ITCM a partir de lo que ejecutan los juegos de un core. |
| `src/cpu68k.c`, `src/cpu68k.h` | La parte en C: inicio, mapas de memoria, el bucle de ejecución, los accesos lentos. |
| `m68k/` | Musashi 3.3, la versión de Genesis Plus GX tal como la tiene Gwenesis, con los enganches para este core (`-DCPU68K`). |
| `test68k/` | El banco de pruebas de SingleStepTests (QEMU `mps2-an500`); mira su README. |
| `cpu68k.mk` | El trozo de Makefile que incluye un core. |

## Usarlo en un core

Añádelo como submódulo e incluye `cpu68k.mk`:

```make
CPU68K_DIR     := lib/cpu68k-thumb2
CPU68K_GEN_DIR := build/cpu68k
CPU68K_DEFS    := -DCPU68K_CONST_JT          # las opciones de abajo
CPU68K_HOT     := hot68k.txt                  # opcional: la lista de handlers del core
include $(CPU68K_DIR)/cpu68k.mk

C_SOURCES   += $(CPU68K_C_SOURCES)
ASM_SOURCES += $(CPU68K_ASM_SOURCES)
CFLAGS      += $(CPU68K_CFLAGS)              # también para el ensamblador
```

El generador se ejecuta al leer el Makefile (Python 3, sin paquetes). Después, en C:

```c
m68k_init();                       /* el estado de Musashi, como siempre */
/* rellena m68k.memory_map[0..255]: base (dirección del banco) y handlers */
cpu68k_init();                     /* la tabla de saltos */
cpu68k_map_update();               /* tras cualquier cambio en el mapa */
m68k_pulse_reset();
cpu68k_run(cycles);                /* en vez de m68k_run(): mismas unidades */
```

- **Ciclos:** los ciclos maestros de Gwenesis, 7 por ciclo del 68000 (el 68000 de la Mega Drive
  va al reloj maestro / 7). Otra máquina multiplica por 7 los ciclos de su 68000.
- **Memoria:** `memory_map[banco].base` es la dirección del banco de 64 KB en el orden de bytes
  de Gwenesis (palabras de 16 bits en el orden del host: el byte `A` está en `base[A ^ 1]`). Un
  banco con handlers pasa por ellos; `cpu68k_set_page()` marca como memoria normal los bancos
  cuyos handlers solo leen o escriben `base`. Un long que cruza dos bancos se lee de la página
  del primero.
- **Interrupciones y reset:** las de Musashi (`m68k_set_irq()`, `m68k_pulse_reset()`), sin cambios.

El script del enlazador coloca tres secciones: `.cpu68k_itcm*` (los handlers más usados, en
ITCM); con `CPU68K_ITCM_JT`, `.cpu68k_itcm0` en la dirección 0 de la ITCM (`KEEP`); y
`.rodata.cpu68k_jt`, la tabla de saltos entera con `CPU68K_CONST_JT`. Sin ITCM, pon
`.cpu68k_itcm*` junto a `.text`.

### Opciones (`CPU68K_DEFS`)

| Define | Qué hace |
| ------ | -------- |
| `CPU68K_CONST_JT` | La tabla de saltos de 256 KB como datos de solo lectura (en flash), hecha por el generador, en vez de construirla en RAM en `cpu68k_init()`. |
| `CPU68K_ITCM_JT` | Una tabla de saltos de dos niveles en ITCM (una página por cada 16 opcodes; 4 KB + 32 bytes por página). Necesita la lista del core (`CPU68K_HOT`). |
| `CPU68K_MULTI` | Más de un 68000 (los dos del Mega-CD): el código es común y ejecuta la CPU a la que apunta `m68k_cur`; cada CPU después de la primera recibe sus mapas con `cpu68k_set_maps()` antes de su `m68k_init()`. |
| `CPU68K_IDLE_SKIP` | Una CPU principal que espera en `TST.B/W abs.w` + `BNE/BEQ` a sí misma, sobre RAM desde `$FFFF8000`, salta al final de su tramo. Es la RAM de la Mega Drive: comprueba que sirve para la máquina. |
| `GWENESIS_MCD` | Solo Mega-CD: detección de sondeo, el retardo de refresco del bus de la CPU principal (como Genesis Plus GX) y código ejecutado desde un banco de handlers (Word RAM en modo 1M). Necesita el `shared.h` del core en las rutas de include. |
| `CPU68K_PROF_H` | `'"cabecera.h"'` con `PROF_ENTER()` / `PROF_LEAVE()` alrededor de cada CPU, para el profiler de un core. |
| `CPU68K_OPHIST` | (en el PC) cuenta los opcodes ejecutados en `cpu68k_ophist[65536]`, para `tools/hot68k.py`. |

### La lista de handlers

Qué handlers van a ITCM depende de lo que ejecutan los juegos. Cuenta los opcodes de unos
cuantos juegos con una versión para PC (`-DCPU68K_OPHIST`), una línea `opcode cuenta` por
opcode y un archivo por juego, y luego:

```sh
tools/hot68k.py --elf core.elf --bytes 26000 juego1.txt juego2.txt ... > hot68k.txt
```

Sin lista, el generador la deduce por familias de instrucciones (sin tabla de dos niveles).

## Pruebas

```sh
cd test68k
make data SST=/ruta/a/680x0/68000/v1    # una vez: los tests a binario
make test                               # el core Thumb-2 en QEMU
make test-musashi                       # Musashi, la referencia
```

`TC=` es el prefijo del compilador (`arm-none-eabi-` del PATH por defecto) y `QEMU=` el
emulador (`qemu-system-arm` por defecto). Hoy: 821.973 tests, 10.256 fallos frente a los
10.254 de Musashi. Los dos comparten las rarezas conocidas de los datos (mira
`test68k/README.md`); los dos de más son el long que cruza dos bancos.

## Mantener los cores al día

Los arreglos se hacen aquí, se comprueban con `test68k`, y cada core mueve su submódulo:
`git submodule update --remote lib/cpu68k-thumb2`, compilar, probar. Dependabot puede abrir
ese pull request en cada core solo (`.github/dependabot.yml` allí, ecosistema `gitsubmodule`).

Mientras un core tenga aún su propia copia (el de Mega-CD, hasta que pase al submódulo),
`tools/sync_from_core.py CARPETA_DEL_CORE` trae aquí sus commits uno a uno, con las rutas de
este repositorio; `tools/core_sync.txt` dice hasta qué commit del core.
`.github/workflows/sync.yml` lo hace solo cada día: si hay commits nuevos, pasa los
SingleStepTests en QEMU (`test68k/check.py`, contra `test68k/expected.txt`) y abre un pull
request con los dos resultados, que tú fusionas; si hay un conflicto, abre un issue. GitHub
Actions tiene que poder abrir pull requests (Settings → Actions → General → Workflow
permissions).

El origen de Musashi, `core/m68k` de Genesis Plus GX, se vigila una vez al mes con
`.github/workflows/upstream.yml`: un commit allí posterior a la fecha de `tools/upstream.txt`
abre un issue para revisarlo.

## Licencia y créditos

- `tools/`, `src/`, `test68k/`, `cpu68k.mk`: MIT (`LICENSE`), julenvitoria.
- `m68k/`: Musashi, © 1998-2001 Karl Stenerud, libre para cualquier uso no comercial (mira
  `m68k/readme.txt`), con los cambios de Eke-Eke para Genesis Plus GX y de bzhxx para Gwenesis.
  El core enlaza Musashi, así que un programa hecho con él lleva las condiciones de Musashi.
- Los tests: [SingleStepTests/680x0](https://github.com/SingleStepTests/680x0) (no incluidos).
