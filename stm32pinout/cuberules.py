"""Which files of a CubeMX database are used, and why the others are not."""
# (pattern on the path relative to db/, taken?, what it is or why it is skipped). First match wins.
RULES: list[tuple[str, bool, str]] = [
    (r"(.*/)?\.git/.*", False, "git bookkeeping"),
    (r"(.*/)?(LICENSE|[^/]*\.md)", False, "licence and documentation"),
    (r"(.*/)?boards?/.*\.ioc", False, "example board projects, not chip data"),
    (r"mcu/STM32[^/]*\.xml", True, "part: pins, signals, peripherals"),
    (r"mcu/families\.xml", True, "part index"),
    (r"mcu/(rules|compatibility)\.xml", True, "pin warnings and compatibility rules"),
    (r"mcu/memory/[^/]*\.xml", True, "memory map"),
    (r"packageViews/[^/]*\.xml", True, "pin number to grid position, for module packages"),
    (r"package\.xml", True, "database version"),
    (r"mcu/IP/[^/]*DefMapping\.xml", False, "HAL to LL name translation, for code generation"),
    (r"mcu/IP/[^/]*LLConfigs\.xml", False, "which LL calls to generate"),
    (r"mcu/IP/[^/]*_Modes\.xml", True, "peripheral modes, pin needs, parameter limits"),
    (r"mcu/IP/NVIC[^/]*\.xml", True, "interrupts"),
    (r"plugins/clock/[^/]*\.xml", True, "clock trees"),
    (r"plugins/clock/images/.*", False, "drawings for CubeMX's clock screen"),
    (r"mcu/config/DTConfig/.*", False, "Linux device tree generation"),
    (r"mcu/config/([^/]*(Configs[^/]*|DefMapping|_)\.xml|llConfig/.*|RegisterCallBack)", False, "which library calls to generate"),
    (r"mcu/defines", False, "renamed HAL macros, for code generation"),
    (r"(templates|extra_templates)/.*", False, "code generation templates"),
    (r"mcu/(bootpath|rot|lpbam)/.*", False, "boot security and low-power wizards"),
    (r"mcu/(packs|memory/firmwares_db)/.*", False, "middleware and radio firmware packs"),
    (r"contextual/.*", False, "tooltip help text"),
    (r"plugins/power/.*", False, "power consumption calculator"),
    (r"plugins/(mcufinder|boardmanager)/.*", False, "part and board selector"),
    (r"plugins/(projectmanager|updater|libextractor|pinoutconfig)/.*", False, "CubeMX's own machinery and icons"),
]
HELP_ROOT, HELP_REASON = "ctx_pinout_help", "tooltip help text"
NEEDED = {"parts": r"mcu/STM32", "GPIO alternate functions": r"mcu/IP/GPIO-", "DMA mapping": r"mcu/IP/B?DMA-",
          "interrupts": r"mcu/IP/NVIC", "clock limits": r"mcu/IP/RCC-", "clock trees": r"plugins/clock/"}
