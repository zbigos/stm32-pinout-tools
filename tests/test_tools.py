"""Against a made-up miniature database, so no ST data is in the repository."""
import sqlite3
import zipfile
from contextlib import closing
from pathlib import Path

import pytest

from stm32pinout import query
from stm32pinout.cli import main
from stm32pinout.db import load_part
from stm32pinout.cubescraper import extract
from stm32pinout.layout import layout

NS = 'xmlns="http://example.invalid"'


def pins() -> str:
    """Pin elements of a fake part."""
    names = {1: ("VDD", "Power"), 2: ("PA0", "I/O"), 3: ("PA1", "I/O"), 4: ("VSS", "Power"),
             5: ("NRST", "Reset"), 6: ("BOOT0", "Boot"), 7: ("PB0", "I/O"), 8: ("PB1", "I/O")}
    return "".join(f'<Pin Name="{n}" Position="{i}" Type="{t}"/>' for i, (n, t) in names.items())


@pytest.fixture
def db(tmp_path: Path) -> Path:
    """A miniature CubeMX database, extracted."""
    files = {
        "mcu/STM32XTx.xml": f'<Mcu {NS} RefName="STM32XTx" Package="LQFP8" Family="STM32F1" ClockTree="X">'
                            f'<IP InstanceName="GPIO" Name="GPIO" Version="v1"/>{pins()}</Mcu>',
        "mcu/IP/GPIO-v1_Modes.xml": f'<IP {NS}><GPIO_Pin Name="PA0"><PinSignal Name="TIM2_CH1">'
                                    '<RemapBlock Name="TIM2_REMAP0"/></PinSignal></GPIO_Pin></IP>',
        "mcu/IP/DMA-x_Modes.xml": f"<IP {NS}/>",
        "mcu/IP/DMA-x_LLConfigs.xml": f"<IP {NS}/>",
        "plugins/clock/X.xml": "<Clocks/>",
        "plugins/help/DMA.xml": "<ctx_pinout_help/>",
        "plugins/other/mystery.xml": "<Mystery/>",
    }
    for name, text in files.items():
        path = tmp_path / "cube/db" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path / "cube"


def test_every_file_is_accounted_for(db: Path, tmp_path: Path) -> None:
    """Nothing is silently left out."""
    out = tmp_path / "data"
    m = extract(db, out)
    assert m["taken"] == 4
    assert sum(m["skipped"].values()) == 2                      # type: ignore[attr-defined]
    assert m["unjudged"] == {"plugins/other/*.xml <Mystery>": 1}
    assert m["missing"] == ["interrupts", "clock limits"]
    assert "plugins/other/mystery.xml" in zipfile.ZipFile(out / "samples.zip").namelist()


def test_no_xml_is_kept_and_equal_tables_are_shared(db: Path, tmp_path: Path) -> None:
    """The database is compact."""
    mcu = db / "db/mcu/STM32XTx.xml"
    (db / "db/mcu/STM32XUx.xml").write_text(mcu.read_text(), encoding="utf-8")
    extract(db, tmp_path / "data")
    assert not list((tmp_path / "data").rglob("*.xml"))
    with closing(sqlite3.connect(tmp_path / "data/stm32.db")) as out:
        rows = out.execute("SELECT pins FROM part").fetchall()
    assert len(rows) == 2 and rows[0] == rows[1]


def test_part_and_layout(db: Path, tmp_path: Path) -> None:
    """A part loads and gets pin positions."""
    extract(db, tmp_path / "data")
    part = load_part(tmp_path / "data", "STM32XTx")
    assert part.pin("PA0").functions[0].remaps == ("TIM2_REMAP0",)
    spots = {s.pins[0].position: (s.x, s.y) for s in layout(part).spots}
    assert spots["1"] == (0, 2) and spots["3"] == (2, 5) and spots["5"] == (5, 3) and spots["7"] == (3, 0)


def test_render_and_bad_pinout(db: Path, tmp_path: Path) -> None:
    """Drawing works and a bad CSV is refused."""
    data, out = str(tmp_path / "data"), tmp_path / "out"
    assert main(["--data", data, "extract", str(db)]) == 0
    csv = tmp_path / "p.csv"
    csv.write_text("pin,signal,group\nPA0,TIM2_CH1,motor\n", encoding="utf-8")
    assert main(["--data", data, "render", "STM32XTx", "--pinout", str(csv), "--out", str(out)]) == 0
    assert (out / "STM32XTx.png").stat().st_size > 0
    csv.write_text("pin,signal\nPA0,A\n2,B\n", encoding="utf-8")
    assert main(["--data", data, "render", "STM32XTx", "--pinout", str(csv), "--out", str(out)]) == 2


def test_interrogation(db: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The query commands answer."""
    data = str(tmp_path / "data")
    mcu = tmp_path / "cube/db/mcu/STM32XTx.xml"
    mcu.write_text(mcu.read_text().replace('<Pin Name="PA0" Position="2" Type="I/O"/>',
                   '<Pin Name="PA0" Position="2" Type="I/O"><Signal Name="TIM2_CH1"/></Pin>'))
    assert main(["--data", data, "extract", str(db)]) == 0
    capsys.readouterr()
    assert main(["--data", data, "periph", "STM32XT6", "TIM"]) == 0
    out = capsys.readouterr().out
    assert "PA0 (pin 2, TIM2_REMAP0)" in out
    assert main(["--data", data, "info", "STM32XTx"]) == 0
    assert "TIM2" in capsys.readouterr().out
    assert main(["--data", data, "periph", "STM32XTx", "SPI"]) == 2


def test_module_package_is_drawn_on_its_grid(db: Path, tmp_path: Path) -> None:
    """Modules use ST's package view."""
    view = db / "db/packageViews/LQFP8_STM32XTx.xml"
    view.parent.mkdir()
    cells = "".join(f'<Mapping Position="{i}" LGAmapping="A{i}"/>' for i in range(1, 9))
    view.write_text(f"<PackageMapping>{cells}</PackageMapping>", encoding="utf-8")
    extract(db, tmp_path / "data")
    part = load_part(tmp_path / "data", "STM32XTx")
    assert part.pin("A2").name == "PA0" and layout(part).row_names == ["A"]


def test_search_understands_st_names(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A real part number finds ST's file name for it."""
    monkeypatch.setattr(query, "part_names", lambda _: ["STM32F103C(8-B)Tx", "STM32F407V(E-G)Tx"])
    for text in ("F103C8", "f103cb", "STM32F103C8T6", "103C(8"):
        assert query.search(tmp_path, text) == ["STM32F103C(8-B)Tx"]
    assert query.search(tmp_path, "F103C6") == []
