"""The peripheral table."""
import pytest

from stm32pinout.kinds import KINDS, claimed, of_instance


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_modes_are_well_formed(kind: str) -> None:
    """A "~" for optional only works in front."""
    for roles in KINDS[kind].modes.values():
        assert roles and all("~" not in role[1:] for role in roles)


def test_instances_and_claims() -> None:
    """Names map back to kinds, and shared silicon is claimed once."""
    assert of_instance("USART2") == "uart" and of_instance("SDMMC1") == "sdmmc" and of_instance("TIM1") is None
    assert claimed("i2s", "I2S2") == "SPI2" and claimed("trace", "SYS") == ""
    assert claimed("ulpi", "USB_OTG_HS_ULPI") == "USB_OTG_HS"
