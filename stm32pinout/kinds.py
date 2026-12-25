"""Everything that can be asked for by name, and which of ST's signals it needs.

A Kind is a peripheral: it claims an instance and needs one pin per role. A role is a regex on the signal name
after the instance ("D0|DA0" takes either); a leading "~" means "only if the part has it". The first mode is the
default. A pool is counted: any that many of the matching signals, from any instance.
"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Kind:
    """One peripheral type."""
    signal: str                         # regex with groups i (instance), r (role) and optionally b (block)
    modes: dict[str, tuple[str, ...]]   # mode -> roles

    def split(self, signal: str) -> tuple[str, str] | None:
        """(instance, role) if the signal belongs to this kind."""
        match = re.fullmatch(self.signal, signal)
        if not match:
            return None
        block = match.groupdict().get("b")
        return match["i"] + (f"_{block}" if block else ""), match["r"]


def _kind(instances: str, **modes: str) -> Kind:
    """A Kind whose signals are <instance>_<role>."""
    return Kind(rf"(?P<i>{instances})_(?P<r>.+)", {name: tuple(roles.split()) for name, roles in modes.items()})


def _bits(prefix: str, low: int, high: int) -> str:
    """"D0 D1 D2" for a bus."""
    return " ".join(f"{prefix}{n}" for n in range(low, high + 1))


def _data(width: int) -> str:
    """FMC data lines, which some parts only name as multiplexed address/data."""
    return " ".join(f"D{n}|DA{n}" for n in range(width))


def _fmc() -> Kind:
    """Parallel memories and 8080-style displays. SDRAM has two banks, each with its own {bank} enables."""
    strobes, lanes = "NE[1-4] NOE NWE", "~NBL0 ~NBL1"
    sdram = f"{_data(16)} {_bits('A', 0, 11)} ~BA0 BA1|BA0 SDCLK SDCKE{{bank}} SDNE{{bank}} SDNRAS SDNCAS SDNWE NBL0 NBL1"
    nand = "NCE[234]? CLE|A16 ALE|A17 NOE NWE ~NWAIT"
    return _kind("FSMC|FMC", sram16=f"{_data(16)} {_bits('A', 0, 17)} {strobes} {lanes}",
                 sram8=f"{_data(8)} {_bits('A', 0, 18)} {strobes}",
                 psram=f"{_bits('DA', 0, 15)} {_bits('A', 16, 18)} NL {strobes} {lanes}",
                 nand8=f"{_data(8)} {nand}", nand16=f"{_data(16)} {nand}", sdram16=sdram,
                 sdram32=sdram.replace(_data(16), _data(32)) + " NBL2 NBL3",
                 lcd8=f"{_data(8)} A[0-9]+ {strobes}", lcd16=f"{_data(16)} A[0-9]+ {strobes}")


def _eth() -> Kind:
    """Ethernet MAC to PHY."""
    def pins(infix: str, names: str) -> str:
        return " ".join(f"{'~' * n.startswith('~')}({infix}_)?{n.lstrip('~')}" for n in names.split())
    return _kind(r"ETH\d?",
                 rmii="MDC MDIO " + pins("RMII", "REF_CLK CRS_DV RXD0 RXD1 TXD0 TXD1 TX_EN"),
                 mii="MDC MDIO " + pins("MII", "TX_CLK RX_CLK RX_DV RXD0 RXD1 RXD2 RXD3 TXD0 TXD1 TXD2 TXD3 TX_EN")
                 + " " + pins("MII", "~COL ~CRS ~RX_ER"),
                 rgmii="MDC MDIO " + pins("RGMII", "(GTX_CLK|TX_CLK) TX_CTL RX_CLK RX_CTL RXD0 RXD1 RXD2 RXD3 "
                                                   "TXD0 TXD1 TXD2 TXD3") + " " + pins("RGMII", "~CLK125"))


def _rgb(low_rb: int, low_g: int) -> str:
    """Parallel display lines."""
    return f"{_bits('R', low_rb, 7)} {_bits('G', low_g, 7)} {_bits('B', low_rb, 7)} CLK HSYNC VSYNC DE"


KINDS: dict[str, Kind] = {
    "uart": _kind(r"(LPUART|USART|UART)\d*", tx_rx="TX RX", flow="TX RX CTS RTS", sync="TX RX CK",
                  rs485="TX RX DE", smartcard="TX CK"),
    "spi": _kind(r"SPI\d*", three_wire="SCK MISO MOSI", nss="SCK MISO MOSI NSS", ready="SCK MISO MOSI NSS RDY"),
    "i2c": _kind(r"(FMP)?I2C\d*", i2c="SCL SDA", smbus="SCL SDA SMBA"),
    "i3c": _kind(r"I3C\d*", i3c="SCL SDA"),
    "i2s": _kind(r"I2S\d+", half="CK WS SD|SDO", mclk="CK WS SD|SDO MCK", duplex="CK WS SDO SDI"),
    "sai": Kind(r"(?P<i>SAI\d)_(?P<r>SCK|FS|SD|MCLK)_(?P<b>[AB])",
                {"slave": ("SCK", "FS", "SD"), "master": ("SCK", "FS", "SD", "MCLK")}),
    "pdm": _kind(r"SAI\d", mic=r"CK\d D\d"),
    "can": _kind(r"(FD)?CAN\d*", can="RX TX"),
    "usb": Kind(r"(?P<i>USB\d?(_OTG_[FH]S|_DRD_FS|DR)?|USBH_HS\d?)_(?P<r>DM|DP|ID|VBUS|SOF|NOE)",
                {"device": ("DM", "DP"), "otg": ("DM", "DP", "ID", "VBUS"), "sof": ("DM", "DP", "SOF")}),
    "ulpi": _kind(r"USB\w*_ULPI", ulpi=f"CK DIR NXT STP {_bits('D', 0, 7)}"),
    "ucpd": _kind(r"UCPD\d", cc="CC1 CC2", deadbattery="CC1 CC2 DBCC1|DB1 DBCC2|DB2", swap="CC1 CC2 FRSTX1?"),
    "sdmmc": _kind(r"SDMMC\d|SDIO", four="CK CMD D0 D1 D2 D3", one="CK CMD D0", eight=f"CK CMD {_bits('D', 0, 7)}",
                   uhs="CK CMD D0 D1 D2 D3 CKIN CDIR D0DIR D123DIR"),
    "quadspi": _kind(r"QUADSPI\d?", bk1=f"CLK BK1_NCS|NCS {_bits('BK1_IO', 0, 3)}",
                     bk2=f"CLK BK2_NCS|NCS {_bits('BK2_IO', 0, 3)}",
                     dual=f"CLK BK1_NCS|NCS {_bits('BK1_IO', 0, 3)} {_bits('BK2_IO', 0, 3)}"),
    "ospi": _kind(r"OCTOSPIM_P\d|XSPIM_P\d|OCTOSPI\d|XSPI\d|HSPI\d",
                  octal=f"CLK NCS1? {_bits('IO', 0, 7)} ~DQS0?", quad=f"CLK NCS1? {_bits('IO', 0, 3)}",
                  hex=f"CLK NCS1? {_bits('IO', 0, 15)} ~DQS0? ~DQS1", diffclk=f"CLK NCLK NCS1? {_bits('IO', 0, 7)} ~DQS0?"),
    "fmc": _fmc(),
    "eth": _eth(),
    "mdios": _kind("MDIOS", slave="MDC MDIO"),
    "dcmi": _kind("DCMI", eight=f"{_bits('D', 0, 7)} PIXCLK HSYNC VSYNC", ten=f"{_bits('D', 0, 9)} PIXCLK HSYNC VSYNC",
                  fourteen=f"{_bits('D', 0, 13)} PIXCLK HSYNC VSYNC"),
    "pssi": _kind("PSSI", eight=f"{_bits('D', 0, 7)} PDCK ~DE ~RDY", sixteen=f"{_bits('D', 0, 15)} PDCK ~DE ~RDY"),
    "ltdc": _kind("LTDC", rgb565=_rgb(3, 2), rgb666=_rgb(2, 2), rgb888=_rgb(0, 0)),
    "dcmipp": _kind("DCMIPP", eight=f"{_bits('D', 0, 7)} PIXCLK HSYNC VSYNC",
                    sixteen=f"{_bits('D', 0, 15)} PIXCLK HSYNC VSYNC"),
    "dsi": _kind("DSIHOST", te="TE", lanes="CKP CKN D0P D0N D1P D1N ~REXT"),
    "csi": _kind("CSI", lanes="CKP CKN D0P D0N D1P D1N ~REXT"),
    "dfsdm": _kind(r"DFSDM\d", mic=r"CKOUT DATIN\d", slave=r"CKIN\d DATIN\d"),
    "mdf": _kind(r"MDF\d|ADF\d", mic=r"CCK\d SDI\d", slave=r"CKI\d SDI\d"),
    "swpmi": _kind(r"SWPMI\d", swp="RX TX SUSPEND"),
    "comp": _kind(r"COMP\d", single="INP OUT", differential="INP INM OUT"),
    "opamp": _kind(r"OPAMP\d", pga="VINP VINM0? VOUT", follower="VINP VOUT"),
    "tsc": _kind(r"TSC_G\d|TS_G\d", key="IO1 IO2", three="IO1 IO2 IO3 IO4"),
    "encoder": _kind(r"TIM\d+", ab="CH1 CH2", abz="CH1 CH2 ETR"),
    "bridge": _kind(r"TIM\d+", half="CH1 CH1N", full="CH1 CH1N CH2 CH2N", fourth="CH4 CH4N", three="CH1 CH1N CH2 CH2N CH3 CH3N BKIN"),
    "lptim": _kind(r"LPTIM\d", out="OUT|CH1", encoder="IN1 IN2", pwm="CH1 CH2", triggered="OUT|CH1 ETR"),
    "hrtim": Kind(r"(?P<i>HRTIM\d?_CH[A-F])(?P<r>[12])", {"pair": ("1", "2")}),
    "trace": _kind("SYS|DEBUG", four="TRACECLK TRACED0 TRACED1 TRACED2 TRACED3", one="TRACECLK TRACED0"),
    "jtag": _kind("SYS|DEBUG", full="JTMS-SWDIO JTCK-SWCLK JTDI JTDO-SWO|JTDO-TRACESWO ~N?JTRST"),
}

POOLS: dict[str, str] = {
    "adc": r"ADC\d*_IN[NP]?\d+b?|SDADC\d_AIN\d+[PM]",
    "dac": r"DAC\d*_OUT\d",
    "pwm": r"TIM\d+_CH\d",
    "gpio": "",
    "exti": "",
    "wkup": r"(PWR|SYS)_WKUP\d*",
    "tamper": r"(RTC|TAMP)_(TAMP_)?(TAMP\d|IN\d)",
    "rtc": r"RTC_(OUT\d?|OUT_ALARM|OUT_CALIB|AF\d|REFIN|TS)",
    "mco": r"RCC_MCO(_\d)?",
    "lsco": r"(RCC|RTC)_LSCO",
    "swo": r"(SYS|DEBUG)_(JTDO-SWO|JTDO-TRACESWO|TRACESWO)",
    "seg": r"LCD_SEG\d+",
    "com": r"LCD_COM\d",
    "cec": r"CEC|HDMI_CEC_CEC",
    "spdif": r"SPDIFRX\d?_IN\d",
    "audioclk": r"AUDIOCLK|I2S_CKIN|SAI\d_EXTCLK",
    "ir": r"IR_OUT",
    "sync": r"(CRS\d?|TSC)_SYNC",
    "pvd": r"(PWR|SYS)_PVD_IN",
    "vref": r"VREFBUF_OUT\d?|SYS_V_?REF_?OUT(_PB\d)?",
    "vlcd": r"LCD_VLCD\d?",
}

FIXED = {"swd": ("SYS_JTMS-SWDIO", "SYS_JTCK-SWCLK"), "hse": ("RCC_OSC_IN", "RCC_OSC_OUT"),
         "lse": ("RCC_OSC32_IN", "RCC_OSC32_OUT")}

ALIASES = {"usart": "uart", "lpuart": "uart", "fdcan": "can", "sdio": "sdmmc", "qspi": "quadspi",
           "octospi": "ospi", "xspi": "ospi", "fsmc": "fmc"}

DMA_KINDS = ("uart", "spi", "i2c", "adc")


def claimed(kind: str, instance: str) -> str:
    """The piece of silicon a request takes, if it takes one whole. I2S2 is SPI2 in another coat."""
    if instance in ("SYS", "DEBUG"):
        return ""
    return instance.replace("I2S", "SPI") if kind == "i2s" else instance.removesuffix("_ULPI")


def of_instance(instance: str) -> str | None:
    """The kind a name such as USART2 or SDMMC1 belongs to."""
    for name, kind in KINDS.items():
        pattern = kind.signal.split("(?P<i>", 1)[1].rsplit(")_", 1)[0]
        if name not in ("encoder", "bridge", "trace", "jtag", "pdm", "hrtim", "sai") and re.fullmatch(pattern,
                                                                                                    instance):
            return name
    return None
