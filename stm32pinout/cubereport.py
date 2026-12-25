"""What an extraction leaves behind for a human: report.txt and examples of the files no rule covers."""
import zipfile
from collections import Counter
from pathlib import Path

SAMPLE_LIMIT = 2_000_000                                     # bytes


def write_report(db: Path, dest: Path, taken: list[str], skipped: "Counter[str]",
                  unjudged: dict[str, list[Path]], missing: list[str]) -> None:
    """Write report.txt: what was taken, skipped, not judged and not found."""
    total = len(taken) + sum(skipped.values()) + sum(map(len, unjudged.values()))
    lines = [f"database: {db}", f"files: {total}", f"taken: {len(taken)}", f"skipped: {sum(skipped.values())}"]
    lines += [f"  {count:6}  {reason}" for reason, count in skipped.most_common()]
    lines += [f"unjudged: {sum(map(len, unjudged.values()))}"]
    for kind, files in sorted(unjudged.items(), key=lambda item: -len(item[1])):
        examples = ", ".join(p.name for p in files[:3])
        lines.append(f"  {len(files):6}  {kind}   e.g. {examples}")
    lines.append(f"not found in this database: {', '.join(missing) or 'nothing'}")
    (dest / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_samples(db: Path, dest: Path, unjudged: dict[str, list[Path]]) -> list[str]:
    """Zip the report and the smallest file of each unjudged kind. Returns the names."""
    with zipfile.ZipFile(dest / "samples.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(dest / "report.txt", "report.txt")
        picked: list[Path] = []
        for files in unjudged.values():
            smallest = min(files, key=lambda p: p.stat().st_size)
            if smallest.stat().st_size <= SAMPLE_LIMIT:
                picked.append(smallest)
        for path in dict.fromkeys(picked):
            z.write(path, path.relative_to(db).as_posix())
        return z.namelist()
