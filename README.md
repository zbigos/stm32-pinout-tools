# stm32-pinout-tools

Plan, check, draw and clock STM32 parts from your own STM32CubeMX install. The STM32 sibling (no balls on most of these) of
[xilinx-ballout-tools](https://github.com/zbigos/xilinx-ballout-tools).

![STM32F103C8 pinout with locked SWD, crystal and USB pins](docs/img/f103_pinout.png)

ST's database is read from your machine and is not part of this repo.

**On this page:** [quick start](#quick-start) · [planning pins](#planning-pins) · [asking about a chip](#asking-about-a-chip) ·
[drawing a pinout](#drawing-a-pinout) · [clock tree](#clock-tree) · [extraction](#extraction) · [limits](#limits)

## Quick start

Needs Python 3.10 or newer, [SWI-Prolog](https://www.swi-prolog.org/) for the planner (`sudo apt install swi-prolog`)
and an installed [STM32CubeMX](https://www.st.com/en/development-tools/stm32cubemx.html).

```bash
git clone https://github.com/zbigos/stm32-pinout-tools && cd stm32-pinout-tools
pip install -e .
stm32pinout extract "/mnt/c/Users/<you>/AppData/Local/Programs/STM32CubeMX"   # once; writes data/
stm32pinout plan STM32F103C8T6 hse usb uart i2c spi adc:4
```

That `extract` path is for WSL with CubeMX installed on Windows. Point it at wherever yours is.

## Planning pins

Say what you need. The planner picks the pins, or tells you what stands in the way.

```console
$ stm32pinout plan STM32F103C8T6 hse usb console=uart+dma i2c spi adc:4 pwm:3
  adc      ADC1_IN0         PA0
  ...
  console  USART1_TX        PA9   USART1_REMAP0
  console  USART1_RX        PA10  USART1_REMAP0
  ...
note: DMA USART1 RX: DMA1_Channel5
note: DMA USART1 TX: DMA1_Channel4
out/pinout.csv
out/pinout.png
```

| You write | You get |
|---|---|
| `uart`, `spi`, `i2c`, `can`, `usb` | a free instance: TX/RX, SCK/MISO/MOSI, SCL/SDA, RX/TX, DM/DP |
| `usart2`, `spi1` | that instance |
| `spi:sck,mosi`, `uart:tx,rx,cts,rts` | only those signals |
| `uart@PB6,PB7` | a UART on those pins (port names or package positions) |
| `USART1_TX@PA9` | that signal on that pin |
| `adc:4`, `pwm:3` | that many analog inputs or timer channels |
| `gpio:5`, `exti:3` | plain pins; `exti` ones can each have their own interrupt |
| `uart+dma` | also reserve DMA channels (STM32F1 only) |
| `hse`, `lse` | the crystal pins |
| `console=uart` | a name for the group |

SWD is reserved unless you pass `--no-swd`. A pinout never uses a pin, a signal, an EXTI line or a DMA channel twice,
and on F1 every peripheral gets one remap setting. Boot, JTAG and oscillator pins are used last.

### Checking and changing a pinout

`--keep` takes a CSV of `pin,signal,group,locked`, holds every row where it is and fails if the rows can't coexist.
On its own it is a check. With more requests it adds to the design.

```bash
stm32pinout plan STM32F103C8T6 --keep examples/f103_bluepill.csv              # is this legal?
stm32pinout plan STM32F103C8T6 --keep examples/f103_bluepill.csv uart can     # and add these
```

When something doesn't fit, you see who holds what:

```console
$ stm32pinout plan STM32F103C8T6 spi1+dma usart3+dma
error: usart3 does not fit with the 2 requests before it. Its options:
  USART3_TX    PB10  [USART3_REMAP0]  free, but its remap clashes
  USART3_RX    PB11  [USART3_REMAP0]  free, but its remap clashes
  DMA USART3_TX: DMA1_Channel2 taken by SPI1_RX
  DMA USART3_RX: DMA1_Channel3 taken by SPI1_TX
```

The solving is a [CLP(FD) program in SWI-Prolog](stm32pinout/planner.pl). Python turns the part and your words into
facts, and the same input always gives the same pinout.

## Asking about a chip

Parts can be named by their ordinary part number (`STM32F103C8T6`) or by ST's file name (`STM32F103C(8-B)Tx`).

| Question | Command |
|---|---|
| Which parts match? | `stm32pinout parts F103C8` |
| What peripherals does it have? | `stm32pinout info STM32F103C8T6` |
| Where can USART1 go? | `stm32pinout periph STM32F103C8T6 USART1` |
| What can PB6 do? | `stm32pinout pin STM32F103C8T6 PB6` |

```console
$ stm32pinout periph STM32F103C8T6 USART1
USART1_CK   PA8 (pin 29)
USART1_CTS  PA11 (pin 32)
USART1_RTS  PA12 (pin 33)
USART1_RX   PA10 (pin 31, USART1_REMAP0),  PB7 (pin 43, USART1_REMAP1)
USART1_TX   PA9 (pin 30, USART1_REMAP0),  PB6 (pin 42, USART1_REMAP1)

remap settings (one choice per peripheral moves all its signals):
  USART1_REMAP0          USART1_RX=PA10  USART1_TX=PA9
  USART1_REMAP1          USART1_RX=PB7  USART1_TX=PB6

$ stm32pinout pin STM32F103C8T6 PB6
PB6  position 42  I/O
  I2C1_SCL               I2C1_REMAP0
  TIM4_CH1               TIM4_REMAP0
  USART1_TX              USART1_REMAP1
```

`periph` takes a family of peripherals (`USART`), one of them (`USART1`) or one signal (`USART1_TX`).

## Drawing a pinout

List your pins in a CSV. `pin` is a port name or a package position, `group` picks the colour, and `locked` draws a
padlock on pins that must not move.

```csv
pin,signal,group,locked
PA13,SYS_JTMS-SWDIO,swd,yes
PD0,RCC_OSC_IN,crystal,yes
PA9,USART1_TX,uart,
```

```bash
stm32pinout render STM32F103C8T6 --pinout examples/f103_bluepill.csv   # out/*.png and *.pdf
```

The picture at the top is the output for [`examples/f103_bluepill.csv`](examples/f103_bluepill.csv). Leave out
`--pinout` for the bare package.

## Clock tree

Say what is fitted and what you need. The solver picks sources, dividers and multipliers within the limits in ST's
files.

| Option | Meaning |
|---|---|
| `--hse 8` | crystal or clock on OSC_IN, in MHz |
| `--lse` | a 32.768 kHz crystal is fitted |
| `--use usb adc` | clocks that must be legal: `usb`, `sdio`, `rtc`, `adc`, ... |
| `--want sysclk=72` | targets: `sysclk`, `hclk`, `pclk1`, `pclk2`, `timclk1`, `timclk2`, `adc`, `usb`, `sdio`, `rtc`, `mco` |

Without a `sysclk` target it tries the fastest first.

```console
$ stm32pinout clock STM32F103C8T6 --hse 8 --use usb adc --want sysclk=72
settings:
  HSEDivPLL                    RCC_HSE_PREDIV_DIV1
  PLLSourceVirtual             RCC_PLLSOURCE_HSE
  PLLMUL                       RCC_PLL_MUL9
  SYSCLKSource                 RCC_SYSCLKSOURCE_PLLCLK
  APB1CLKDivider               RCC_HCLK_DIV2
  USBPrescaler                 RCC_USBCLKSOURCE_PLL_DIV1_5
  ADCPresc                     RCC_ADCPCLK2_DIV6
  ...
clocks:
  sysclk   72 MHz
  pclk1    36 MHz
  adc      12 MHz
  usb      48 MHz
  ...
```

It also draws the tree, with blocks where CubeMX puts them and the clocks in use coloured by their source.

![STM32F103 clock tree at 72 MHz](docs/img/f103_clock.png)

`stm32pinout clock STM32F407VGT6 --hse 8 --use usb` gives 168 MHz with USB at 48 MHz:

![STM32F407 clock tree at 168 MHz](docs/img/f407_clock.png)

## Extraction

`extract` turns CubeMX's XML into one SQLite file, `data/stm32.db`, which is all the other commands read. Use
`--data DIR` before the command to keep it elsewhere.

Every file in CubeMX's database ends up in one of three states, listed in `data/report.txt`:

| State | Meaning |
|---|---|
| taken | converted into `stm32.db` |
| skipped | not needed, for the reason in [`cuberules.py`](stm32pinout/cuberules.py) |
| unjudged | no rule yet; an example of each kind goes into `data/samples.zip` |

A newer CubeMX may add unjudged files. Add a rule for them in `cuberules.py`.

## Limits

- **`render` does not check.** Use `plan --keep` for that.
- **DMA is only checked on STM32F1.** Other families are planned on pins alone.
- **No electrical or errata rules,** such as 5 V tolerance, pin current or ST's erratum notes.
- **The clock solver has only been tried on the F103 and F407.** Confirm its settings in CubeMX before relying on them.
- **The clock drawing is not CubeMX's.** Positions are ST's; block sizes and wire routes are this tool's.
- **Some packages can't be drawn,** including the STM32MP1/MP2 BGAs and a few WLCSP parts.

## Tests

```bash
pip install -e .[test]
pytest
```
