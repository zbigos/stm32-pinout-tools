"""Fixed blocks of a STM32F103 .ioc, as CubeMX 6.19 writes them."""


def irq(priority: int, handler: bool) -> str:
    """An NVIC entry, enabled."""
    flag = "true" if handler else "false"
    return f"true\\:{priority}\\:0\\:false\\:false\\:true\\:false\\:{flag}\\:{flag}"


SYSTEM_IRQS: dict[str, str] = {
    **{f"{name}_IRQn": irq(0, False) for name in ("BusFault", "DebugMonitor", "HardFault", "MemoryManagement",
                                                  "NonMaskableInt", "PendSV", "SVCall", "UsageFault")},
    "SysTick_IRQn": "true\\:15\\:0\\:false\\:false\\:true\\:false\\:true\\:false",
    "PriorityGroup": "NVIC_PRIORITYGROUP_4",
    "ForceEnableDMAVector": "true",
}

# 8 MHz crystal, PLL times 6: 48 MHz for the core and for USB, ADC at 12 MHz
USB_CLOCK: dict[str, str] = {f"RCC.{key}": value for key, value in {
    "ADCFreqValue": "12000000", "ADCPresc": "RCC_ADCPCLK2_DIV4", "AHBFreq_Value": "48000000",
    "APB1CLKDivider": "RCC_HCLK_DIV2", "APB1Freq_Value": "24000000", "APB1TimFreq_Value": "48000000",
    "APB2Freq_Value": "48000000", "APB2TimFreq_Value": "48000000", "FCLKCortexFreq_Value": "48000000",
    "FamilyName": "M", "HCLKFreq_Value": "48000000", "MCOFreq_Value": "48000000",
    "PLLCLKFreq_Value": "48000000", "PLLMCOFreq_Value": "24000000", "PLLMUL": "RCC_PLL_MUL6",
    "SYSCLKFreq_VALUE": "48000000", "SYSCLKSource": "RCC_SYSCLKSOURCE_PLLCLK", "TimSysFreq_Value": "48000000",
    "USBFreq_Value": "48000000", "VCOOutput2Freq_Value": "8000000",
}.items()}
USB_CLOCK["RCC.IPParameters"] = ",".join(key.removeprefix("RCC.") for key in USB_CLOCK)


def dma_lines(requests: list[tuple[str, str]]) -> dict[str, str]:
    """One block per (request, channel), with CubeMX's defaults: normal mode, low priority."""
    out = {"Dma.RequestsNb": str(len(requests))}
    for n, (name, channel) in enumerate(requests):
        width = "HALFWORD" if name.startswith("ADC") else "BYTE"
        direction = "MEMORY_TO_PERIPH" if name.endswith("_TX") else "PERIPH_TO_MEMORY"
        settings = {
            "Direction": f"DMA_{direction}", "Instance": channel, "MemDataAlignment": f"DMA_MDATAALIGN_{width}",
            "MemInc": "DMA_MINC_ENABLE", "Mode": "DMA_NORMAL", "PeriphDataAlignment": f"DMA_PDATAALIGN_{width}",
            "PeriphInc": "DMA_PINC_DISABLE", "Priority": "DMA_PRIORITY_LOW",
        }
        out[f"Dma.Request{n}"] = name
        out |= {f"Dma.{name}.{n}.{key}": value for key, value in settings.items()}
        out[f"Dma.{name}.{n}.RequestParameters"] = ",".join(settings)
    return out
