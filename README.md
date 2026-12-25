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

### Design files

A board can live in a YAML (or JSON) file and be planned again whenever it changes:

```yaml
name: Greenhouse sensor node
description: Logs soil moisture and light.
part: STM32F103C8T6
swd: true                       # the default; false leaves the debug pins to you
pins:                           # name: request, written as on the command line
  usb: usb
  log: uart+dma
  probes: adc:2@left
```

The names label the pins in the CSV and the picture. `stm32pinout design board.yaml` takes the same `--keep` and
`--out` as `plan`, and further requests after the file name are added to it.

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

Each board is a [design file](examples/designs), shown here from `part` down (its name and description are the
heading and text above it). The picture is what the command draws, and the CSV lands next to it.

### Portable music player

Plays files off an SD card: a parallel RGB screen with its framebuffer in SDRAM, an external audio DAC on SAI
with I2C control, buttons along the left edge, USB for copying music and SWO for profiling the decoder.

```yaml
part: STM32F429ZIT6
pins:
  crystal: hse
  screen: ltdc:rgb565
  sdram: fmc:sdram16
  card: sdio
  audio: sai:master
  codec_control: i2c
  debug: uart
  trace_out: swo
  buttons: gpio:5@left
  usb: usb
```

```bash
stm32pinout design examples/designs/music_player.yaml
```

![Portable music player](docs/img/designs/music_player.png)

### USB synthesiser voice

A small synth module: MIDI over USB or DIN, stereo out of both DACs, an OLED for the patch name, patches in SPI
flash and two dimmed LEDs.

```yaml
part: STM32F407VGT6
pins:
  crystal: hse
  usb: usb
  audio_out: dac:2
  din_midi: uart@right
  oled: i2c
  flash: spi
  leds: pwm:2
```

```bash
stm32pinout design examples/designs/synth.yaml
```

![USB synthesiser voice](docs/img/designs/synth.png)

### 3D printer mainboard

Talks to the toolhead over CAN: a heater and two fans on PWM, three thermistors, endstops and a probe. The
console and PWM pins were routed first, so they are pinned; the analog and switch inputs go towards their
connectors on the left.

```yaml
part: STM32F407VGT6
pins:
  crystal: hse
  bus: can
  console: uart@PA9,PA10
  heater: TIM1_CH1@PE9
  part_fan: TIM1_CH2@PE11
  hotend_fan: TIM1_CH3@PE13
  thermistors: adc:3@left
  endstops: gpio:4@left
```

```bash
stm32pinout design examples/designs/printer.yaml
```

![3D printer mainboard](docs/img/designs/printer.png)

### Greenhouse sensor node

Logs soil moisture and light, reads an I2C climate sensor, streams to an SPI radio with DMA and takes a USB
cable for setup. The two interrupt lines wake it on a door switch and a rain sensor.

```yaml
part: STM32F103C8T6
pins:
  crystal: hse
  usb: usb
  log: uart+dma
  climate: i2c
  radio: spi+dma
  probes: adc:2
  wake: exti:2
```

```bash
stm32pinout design examples/designs/greenhouse.yaml
```

![Greenhouse sensor node](docs/img/designs/greenhouse.png)

### Industrial protocol gateway

A DIN rail box that bridges two CAN buses and serial devices to Ethernet: packet buffers in external SRAM,
configuration on SD card, a battery backed clock and a tamper switch on the lid.

```yaml
part: STM32F407ZGT6
pins:
  crystal: hse
  clock_crystal: lse
  ethernet: eth
  buffers: fmc:sram8
  sd: sdio
  usb: usb
  can_a: can
  can_b: can
  console: uart
  modbus: uart:flow
  expansion_spi: spi
  sensors: i2c
  rtc_out: rtc
  wake: wkup
```

```bash
stm32pinout design examples/designs/gateway.yaml
```

![Industrial protocol gateway](docs/img/designs/gateway.png)

### Boat instrument panel

A MIPI touch display showing engine and navigation data, with a 32 bit SDRAM framebuffer, assets in quad SPI
flash, warning chimes, buttons and alarm inputs along the bottom edge, and NMEA on a serial port and on CAN.

```yaml
part: STM32F469NIH6
pins:
  crystal: hse
  display: dsi:lanes
  sdram: fmc:sdram32
  assets: quadspi
  chime: sai
  nmea: uart
  audio_clock: audioclk
  buttons: gpio:4@bottom
  alarms: exti:2@bottom
  nmea2000: can
```

```bash
stm32pinout design examples/designs/dashboard.yaml
```

![Boat instrument panel](docs/img/designs/dashboard.png)

### Video doorbell

A camera on the parallel port clocked from MCO, a microphone and speaker on I2S, clips on SD card and a Wi-Fi
module on a UART.

```yaml
part: STM32F407ZGT6
pins:
  crystal: hse
  camera: dcmi
  audio: i2s:mclk
  camera_control: i2c
  usb: usb
  card: sdio
  wifi: uart
  camera_clock: mco
```

```bash
stm32pinout design examples/designs/doorbell.yaml
```

![Video doorbell](docs/img/designs/doorbell.png)

### Field audio recorder

Records to SD card from an I2S converter and hands the files to a laptop over high speed USB through an
external PHY.

```yaml
part: STM32F429ZIT6
pins:
  crystal: hse
  usb_phy: ulpi
  console: uart
  card: sdio
  converter: i2s
```

```bash
stm32pinout design examples/designs/recorder.yaml
```

![Field audio recorder](docs/img/designs/recorder.png)

### Soundbar

Takes SPDIF from the TV, plays through a codec on SAI clocked by an external audio oscillator, and listens with a
PDM microphone for room calibration. HDMI-CEC follows the TV's volume buttons.

```yaml
part: STM32H743ZGT6
pins:
  crystal: hse
  spdif_in: spdif
  codec: sai
  codec_control: i2c
  audio_clock: audioclk
  room_mic: pdm
  hdmi_cec: cec
```

```bash
stm32pinout design examples/designs/soundbar.yaml
```

![Soundbar](docs/img/designs/soundbar.png)

### Rack mounted data acquisition card

Samples through isolated sigma-delta modulators, trips on comparators, buffers one input with the op-amp and
drives test pulses from the high resolution timers. It logs to SD card and flash, reports over two CAN buses, and
the chassis reads its status over MDIO.

```yaml
part: STM32H743ZGT6
pins:
  crystal: hse
  card: sdmmc
  flash: quadspi:bk1
  can_a: can
  can_b: can
  isolated_adc: dfsdm
  trip_high: comp
  trip_low: comp
  buffer: opamp:follower
  chassis: mdios
  pulse_a: hrtim
  pulse_b: hrtim
  event_counter: lptim
  clock_out: mco
  supply_monitor: pvd
  clock_reference: sync
  seal: tamper
```

```bash
stm32pinout design examples/designs/daq.yaml
```

![Rack mounted data acquisition card](docs/img/designs/daq.png)

### Battery powered thermostat

Runs for years on two cells: segment LCD, two touch keys, an analog front end for the temperature sensor and
valve, and a low power UART to the radio. The LCD asks to be grouped on whichever side works best.

```yaml
part: STM32L4A6ZGT6
pins:
  clock_crystal: lse
  segments: seg:24@together
  commons: com:4@together
  lcd_supply: vlcd
  key_up: tsc
  key_down: tsc
  valve: dac:2
  temperature_alarm: comp
  sensor_amp: opamp
  dial: lptim:encoder
  radio: lpuart1
  radio_clock: lsco
  reference: vref
  trace_out: swo
  analog: adc:6
```

```bash
stm32pinout design examples/designs/thermostat.yaml
```

![Battery powered thermostat](docs/img/designs/thermostat.png)

### Handheld payment terminal

Reads contact cards on a smartcard UART, talks to the secure SIM of its NFC front end over single wire protocol,
scans a keypad on the right edge, prints to an infrared receipt printer and reports to the till over USB.

```yaml
part: STM32L4A6ZGT6
pins:
  clock_crystal: lse
  card_slot: uart:smartcard
  sim: swpmi
  keypad: gpio:7@right
  card_present: exti:1
  usb: usb
  printer: ir
  beeper: pwm
```

```bash
stm32pinout design examples/designs/payment.yaml
```

![Handheld payment terminal](docs/img/designs/payment.png)

### E-bike motor controller

Three half bridges with a break input, the motor's encoder, current and voltage sensing, USB-C power
negotiation and a CAN link to the handlebar display. Gate signals on one side, analog on the other.

```yaml
part: STM32G474QET6
pins:
  crystal: hse
  gates: bridge:three@bottom
  motor_encoder: encoder
  lights: pwm:2
  usb_c: ucpd
  log_flash: quadspi:dual
  handlebar: can
  sensing: adc:4@left
  beeper: pwm
  trace_port: trace:one
```

```bash
stm32pinout design examples/designs/ebike.yaml
```

![E-bike motor controller](docs/img/designs/ebike.png)

### Machine condition monitor

Bolted to a motor or gearbox: a parallel sensor front end buffering into PSRAM, a digital microphone for
bearing noise, records on flash and SD card, USB-C power, a touch button and tamper switches on the housing.

```yaml
part: STM32U575ZGT6
pins:
  crystal: hse
  ram: ospi:octal
  flash: ospi:quad
  frontend: pssi
  mic: mdf
  usb_c: ucpd
  card: sdmmc
  usb: usb
  button: tsc
  housing: tamper:2
```

```bash
stm32pinout design examples/designs/monitor.yaml
```

![Machine condition monitor](docs/img/designs/monitor.png)

### Building automation controller

Sits in a cabinet: sensors on I3C, Ethernet to the building network, PSRAM for history, USB for
commissioning, a service UART and audio for announcements.

```yaml
part: STM32H563ZGT6
pins:
  crystal: hse
  sensors: i3c
  ethernet: eth:rmii
  history: fmc:psram
  usb: usb
  service: uart
  audio: i2s
  adc_link: spi:ready
```

```bash
stm32pinout design examples/designs/building.yaml
```

![Building automation controller](docs/img/designs/building.png)

### Smart camera

Runs a network on two cameras, a MIPI one and a parallel thermal sensor, shows the result on a screen and ships
events over gigabit Ethernet.

```yaml
part: STM32N657X0HxQ
pins:
  crystal: hse
  ethernet: eth:rgmii
  screen: ltdc
  memory: ospi
  thermal_camera: dcmipp
  camera: csi
  sensors: i3c
  mic: mdf
```

```bash
stm32pinout design examples/designs/smart_camera.yaml
```

![Smart camera](docs/img/designs/smart_camera.png)

### Robot wheel controller on the bench

One wheel of a robot during firmware work: encoder in, a half bridge out, and the full JTAG and trace port for
profiling the control loop.

```yaml
part: STM32F407VGT6
swd: false              # the jtag entry takes these pins itself
pins:
  crystal: hse
  wheel_encoder: encoder
  motor: bridge:half@right
  trace_port: trace
  debug_port: jtag
```

```bash
stm32pinout design examples/designs/robot_bench.yaml
```

![Robot wheel controller on the bench](docs/img/designs/robot_bench.png)

## Exporting to STM32CubeMX

```bash
stm32pinout plan STM32F103C8T6 hse usart1+dma spi1 i2c1 adc:1 pwm:1 can usb gpio:2 --ioc
```

`--ioc` also writes `out/pinout.ioc`, a project to open in CubeMX. It works with `design` too. Nothing is written
unless the plan succeeds and every signal can be expressed. Only the **STM32F103** is supported.

The project says what goes on which pin and in which mode, with CubeMX's defaults for the rest. To set in CubeMX:

- `gpio` pins are written as inputs.
- DMA channels are in normal mode with low priority.
- Peripheral settings such as baud rate are left alone, and only DMA and system interrupts are enabled.
- With `usb` and `hse`, the clocks are set for an 8 MHz crystal and 48 MHz. Otherwise they are untouched.

Of the timers, only PWM outputs can be exported.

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
