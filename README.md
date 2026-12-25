# stm32-pinout-tools

Plan, check, draw and clock STM32 parts from your own STM32CubeMX install. The STM32 sibling (no balls on most of these) of
[xilinx-ballout-tools](https://github.com/zbigos/xilinx-ballout-tools).

![STM32F103C8 pinout with locked SWD, crystal and USB pins](docs/img/f103_pinout.png)

ST's database is read from your machine and is not part of this repo.

**On this page:** [quick start](#quick-start) · [planning pins](#planning-pins) · [asking about a chip](#asking-about-a-chip) ·
[drawing a pinout](#drawing-a-pinout) · [examples](#examples) · [clock tree](#clock-tree) · [extraction](#extraction) · [limits](#limits)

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
| `uart`, `spi`, `eth`, ... | a free instance of that peripheral ([all of them](#what-you-can-ask-for)) |
| `usart2`, `sdmmc1` | that instance |
| `eth:rmii`, `fmc:sdram16` | a variant |
| `spi:sck,mosi` | only those signals |
| `uart@PB6,PB7` | a UART on those pins (port names or package positions) |
| `USART1_TX@PA9`, `ETH_MDC` | that signal, on that pin if you name one |
| `adc:4`, `pwm:3`, `gpio:5` | a count of interchangeable pins |
| `uart+dma` | also reserve DMA channels (STM32F1 only) |
| `uart@left`, `seg:24@top` | prefer a side of the package: `left`, `right`, `top`, `bottom` |
| `seg:24@together com:4@together` | whichever side groups them most |
| `console=uart` | a name for the group |

SWD is reserved unless you pass `--no-swd`. A pinout never uses a pin, a signal, an EXTI line or a DMA channel twice,
and on F1 every peripheral gets one remap setting. Boot, JTAG and oscillator pins are used last.

### What you can ask for

The first variant is the default. A part that lacks a signal of the variant doesn't qualify.

| Area | Name | Variants |
|---|---|---|
| Serial | `uart` | `tx_rx` `flow` `sync` `rs485` `smartcard` |
| | `spi` | `three_wire` `nss` `ready` |
| | `i2c` | `i2c` `smbus` |
| | `i3c`, `can`, `swpmi`, `cec`, `ir` | |
| Networks and USB | `eth` | `rmii` `mii` `rgmii` |
| | `mdios` | |
| | `usb` | `device` `otg` `sof` |
| | `ulpi` | external high speed PHY |
| | `ucpd` | `cc` `deadbattery` `swap` |
| Memory | `fmc` | `sram16` `sram8` `psram` `nand8` `nand16` `sdram16` `sdram32` `lcd8` `lcd16` |
| | `quadspi` | `bk1` `bk2` `dual` |
| | `ospi` (also XSPI, HSPI) | `octal` `quad` `hex` `diffclk` |
| | `sdmmc` | `four` `one` `eight` `uhs` |
| Video | `ltdc` | `rgb565` `rgb666` `rgb888` |
| | `dsi` | `te` `lanes` |
| | `dcmi` | `eight` `ten` `fourteen` |
| | `dcmipp` | `eight` `sixteen` |
| | `csi` | two lanes |
| | `pssi` | `eight` `sixteen` |
| | `seg:N`, `com:N`, `vlcd` | segment LCD; `com:4` is COM0 to COM3 |
| Audio | `i2s` | `half` `mclk` `duplex` |
| | `sai` | `slave` `master` |
| | `dfsdm`, `mdf` | `mic` `slave` |
| | `pdm`, `spdif:N`, `audioclk` | |
| Analog | `adc:N`, `dac:N`, `vref`, `pvd` | |
| | `comp` | `single` `differential` |
| | `opamp` | `pga` `follower` |
| Timers | `pwm:N` | |
| | `bridge` (complementary PWM) | `half` `full` `fourth` `three` |
| | `encoder` | `ab` `abz` |
| | `lptim` | `out` `encoder` `pwm` `triggered` |
| | `hrtim` | one output pair |
| System | `gpio:N`, `exti:N` | `exti` pins can each have their own interrupt |
| | `hse`, `lse`, `mco`, `lsco`, `sync` | clocks |
| | `rtc:N`, `wkup:N`, `tamper:N`, `tsc` | `tsc` takes `key` `three` |
| | `swd`, `jtag`, `swo`, `trace` | `trace` takes `four` `one` |

Other peripherals work by instance name (`radio`, `tim3:ch1,ch2`), and so does any single signal. DDR, PCIe and LVDS
pins are fixed by the package, so there is nothing to plan.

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
  USART3_TX    PB10  [USART3_REMAP0]  pin is free
  USART3_RX    PB11  [USART3_REMAP0]  pin is free
  DMA USART3_TX: DMA1_Channel2 taken by SPI1_RX
  DMA USART3_RX: DMA1_Channel3 taken by SPI1_TX
```

The solving is a [CLP(FD) program in SWI-Prolog](stm32pinout/planner.pl). Python turns the part and your words into
facts, and the same input always gives the same pinout.

## Examples

Each one is the command and the unedited picture it draws. The CSV lands next to it.

### STM32F4 with both DACs

Two analog outputs, USB, a UART, I2C, SPI and two PWMs on an F407.

```bash
stm32pinout plan STM32F407VGT6 hse usb dac:2 uart i2c spi pwm:2
```

The DACs only exist on PA4 and PA5. PA5 is also the usual SPI1 clock, so the planner moves SPI1_SCK to PB3 and reminds
you that PB3 is a JTAG pin out of reset.

![F407 with two DAC outputs](docs/img/f407_dac.png)

Ask for a third and it says so: `dac: only 2 of 3 fit next to what was asked before it`. For the 48 MHz USB clock, see
[clock tree](#clock-tree).

### Motor board with some pins already decided

The three PWM outputs and the console are already routed, so they are pinned. CAN, ADC inputs and GPIOs go wherever
they fit.

```bash
stm32pinout plan STM32F407VGT6 hse can console=uart@PA9,PA10 \
    pwm=TIM1_CH1@PE9 pwm=TIM1_CH2@PE11 pwm=TIM1_CH3@PE13 adc:3 gpio:4
```

![F407 motor board](docs/img/f407_motor.png)

### STM32F103 sensor node with DMA

```bash
stm32pinout plan STM32F103C8T6 hse usb uart+dma i2c spi+dma adc:2 exti:2
```

The planner reports which DMA channel each request takes: SPI1 on channels 2 and 3, USART1 on 4 and 5.

![F103 sensor node](docs/img/f103_sensor.png)

### Ethernet, SRAM, SD card and two CAN buses

```bash
stm32pinout plan STM32F407ZGT6 hse lse eth fmc:sram8 sdio usb can can uart uart:flow spi i2c rtc wkup
```

![F407 network board](docs/img/f407_net.png)

### Parallel display, SDRAM and audio

```bash
stm32pinout plan STM32F429ZIT6 hse ltdc:rgb565 fmc:sdram16 sai:master i2c:smbus uart swo
```

![F429 display board](docs/img/f429_display.png)

A MIPI display on an F469, with 32 bit SDRAM and boot flash:

```bash
stm32pinout plan STM32F469NIH6 hse dsi:lanes fmc:sdram32 quadspi sai uart audioclk gpio:4 exti:2 ETH_MDC
```

### Camera and high speed USB

```bash
stm32pinout plan STM32F407ZGT6 hse dcmi i2s:mclk i2c usb sdio uart mco
stm32pinout plan STM32F429ZIT6 hse ulpi uart sdio i2s
```

### Mixed signal on an H7

```bash
stm32pinout plan STM32H743ZGT6 hse sdmmc quadspi:bk1 can can dfsdm pdm spdif comp comp \
    opamp:follower swpmi cec mdios hrtim hrtim lptim mco pvd sync tamper
```

### Battery powered, with a segment LCD and touch

```bash
stm32pinout plan STM32L4A6ZGT6 lse seg:24@together com:4@together vlcd tsc tsc dac:2 comp opamp lptim:encoder \
    uart=lpuart1 lsco vref swo adc:6
```

The LCD asks to be `together`: each side of the package is tried, and the one that bunches its 28 pins most wins,
here the right. Peripherals that care where they land choose their pins before the rest.

![L4 battery board](docs/img/l4_lcd.png)

### Three phase motor controller

```bash
stm32pinout plan STM32G474QET6 hse bridge:three encoder pwm:2 ucpd quadspi:dual can adc:4 ir trace:one
```

### Newer families

```bash
stm32pinout plan STM32U575ZGT6 hse ospi:octal ospi:quad pssi mdf ucpd sdmmc usb tsc tamper:2
stm32pinout plan STM32H563ZGT6 hse i3c eth:rmii fmc:psram usb uart i2s spi:ready
stm32pinout plan STM32N657X0HxQ hse eth:rgmii ltdc ospi dcmipp csi i3c mdf
```

### JTAG and trace

```bash
stm32pinout plan STM32F407VGT6 hse encoder bridge:half trace jtag --no-swd
```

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
