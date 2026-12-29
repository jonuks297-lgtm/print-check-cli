"""Komandinė eilutė: argumentai, failų paieška ir suvestinės išvedimas."""

from __future__ import annotations

import argparse
import os
import re
import sys
import warnings
from collections import Counter
from pathlib import Path

from PIL import Image

from . import __version__
from .checker import (
    DEFAULT_DPI,
    DEFAULT_MIN_SIDE,
    EXTENSIONS,
    FAIL,
    OK,
    WARN,
    Report,
    Settings,
    check,
)
from .fixer import output_path, prepare

DEFAULT_OUTPUT = "paruosta"
MAX_SIDE = 30_000
COLORS = {OK: "\033[32m", WARN: "\033[33m", FAIL: "\033[31m"}
PIXELS_PER_UNIT = {"in": 1.0, "cm": 1 / 2.54, "mm": 1 / 25.4}


def positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value < 1:
        raise argparse.ArgumentTypeError(f"„{text}“ turi būti teigiamas sveikasis skaičius")
    return value


def parse_size(text: str, dpi: int) -> tuple[int, int]:
    """'4500x5400' -> pikseliai; '30x40cm' -> perskaičiuojama pagal DPI."""
    number = r"(\d+(?:[.,]\d+)?)"
    match = re.fullmatch(rf"{number}\s*[x×]\s*{number}\s*(px|cm|mm|in)?", text.strip().lower())
    if not match:
        raise ValueError("--size pavyzdžiai: 4500x5400, 30x40cm, 300x400mm, 12x16in")
    unit = match[3] or "px"
    factor = 1 if unit == "px" else dpi * PIXELS_PER_UNIT[unit]
    width, height = (
        round(float(value.replace(",", ".")) * factor) for value in match.group(1, 2)
    )
    if not (1 <= width <= MAX_SIDE and 1 <= height <= MAX_SIDE):
        raise ValueError(f"--size: kiekviena kraštinė turi būti 1–{MAX_SIDE} px")
    return width, height


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="podcheck",
        description="Patikrina ir paruošia PNG/JPG paveikslėlius spaudai (print-on-demand).",
    )
    parser.add_argument("path", type=Path, help="paveikslėlis arba aplankas")
    parser.add_argument("-r", "--recursive", action="store_true", help="tikrinti ir poaplankius")
    parser.add_argument(
        "-s", "--size", metavar="PxA",
        help="norimas dydis: 4500x5400 (px), 30x40cm, 300x400mm arba 12x16in",
    )
    parser.add_argument(
        "--dpi", type=positive_int, default=DEFAULT_DPI,
        help=f"reikalaujamas DPI (numatyta {DEFAULT_DPI})",
    )
    parser.add_argument(
        "--min-side", type=positive_int, default=DEFAULT_MIN_SIDE, metavar="PX",
        help=f"mažiausia trumpoji kraštinė, kai nėra --size (numatyta {DEFAULT_MIN_SIDE})",
    )
    parser.add_argument(
        "--require-alpha", action="store_true", help="reikalauti permatomo fono"
    )
    parser.add_argument(
        "--fix", action="store_true",
        help=f"išsaugoti paruoštas kopijas (į aplanką „{DEFAULT_OUTPUT}“)",
    )
    parser.add_argument(
        "-o", "--output", type=Path, metavar="APLANKAS",
        help="kur saugoti kopijas (--fix įsijungia savaime)",
    )
    parser.add_argument(
        "--allow-low-quality", action="store_true",
        help="ruošti ir per mažos raiškos failus (spauda gali būti neryški)",
    )
    parser.add_argument(
        "--overwrite", action="store_true", help="perrašyti jau esančias kopijas"
    )
    parser.add_argument("--version", action="version", version=f"podcheck {__version__}")
    return parser


def is_inside(path: Path, folder: Path) -> bool:
    return folder == path or folder in path.parents


def find_images(root: Path, recursive: bool, skip: Path | None) -> list[Path]:
    if root.is_file():
        return [root]
    found = root.rglob("*") if recursive else root.glob("*")
    return sorted(
        path
        for path in found
        if path.suffix.lower() in EXTENSIONS
        and not path.name.startswith(".")
        and path.is_file()
        # Savo pačių sukurtų kopijų iš naujo netikriname.
        and not (skip and is_inside(path.resolve(), skip))
    )


def colored(text: str, status: str) -> str:
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ:
        return text
    return f"{COLORS[status]}{text}\033[0m"


def print_report(report: Report, name: Path, dpi: int) -> None:
    label = f"[{report.status}]"
    print(f"{colored(label, report.status)}{' ' * (13 - len(label))}{name}")
    if report.width:
        dpi_text = f"{report.dpi} DPI" if report.dpi else "DPI nenurodytas"
        width_cm, height_cm = (side / dpi * 2.54 for side in (report.width, report.height))
        print(
            f"    {report.width}x{report.height} px | {dpi_text} | {report.format} | "
            f"alfa kanalas: {report.alpha}"
        )
        print(f"    Kokybiška spauda ({dpi} DPI): iki {width_cm:.1f} x {height_cm:.1f} cm")
    for _, message in report.problems:
        print(f"    - {message}")
    if not report.problems:
        print("    - Visi reikalavimai atitikti.")


def fix_one(report: Report, folder: Path, settings: Settings, args) -> bool:
    """Paruošia vieną kopiją. Grąžina True, jei failas išsaugotas."""
    if report.status == FAIL and not (args.allow_low_quality and report.only_low_resolution):
        hint = " (vis tiek ruošti: --allow-low-quality)" if report.only_low_resolution else ""
        print(f"    > Kopija nekuriama: failas netinka{hint}")
        return False

    destination = output_path(report.path, folder, report.format)
    if destination.exists() and not args.overwrite:
        print(f"    > Praleista: {destination} jau yra (perrašyti: --overwrite)")
        return False
    try:
        actions = prepare(report, destination, settings)
    except (OSError, ValueError, MemoryError) as error:
        print(f"    > Klaida, nepavyko išsaugoti: {error}")
        return False
    print(f"    > Išsaugota: {destination} ({actions})")
    return True


def main(argv: list[str] | None = None) -> int:
    # Kad lietuviškos raidės veiktų ir senesniame Windows terminale.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    warnings.simplefilter("ignore", Image.DecompressionBombWarning)

    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.path.exists():
        parser.error(f"nerasta: {args.path}")
    if args.path.is_file() and args.path.suffix.lower() not in EXTENSIONS:
        parser.error("palaikomi tik PNG, JPG ir JPEG failai")
    try:
        size = parse_size(args.size, args.dpi) if args.size else None
    except ValueError as error:
        parser.error(str(error))

    settings = Settings(size, args.dpi, args.min_side, args.require_alpha)
    fixing = args.fix or args.output is not None
    output = args.output or Path(DEFAULT_OUTPUT)
    root = args.path if args.path.is_dir() else args.path.parent

    if fixing:
        if output.exists() and not output.is_dir():
            parser.error("--output turi būti aplankas, ne failas")
        if output.suffix.lower() in EXTENSIONS:
            parser.error("--output turi būti aplankas, pvz.: --output paruosta")
        if output.resolve() == root.resolve():
            parser.error("--output negali būti tas pats aplankas kaip originalų")

    # Praleidžiame tik tokį išvesties aplanką, kuris yra tikrinamo aplanko viduje.
    inside = fixing and is_inside(output.resolve(), root.resolve())
    images = find_images(args.path, args.recursive, output.resolve() if inside else None)
    if not images:
        hint = "" if args.recursive else " Poaplankiams tikrinti pridėk -r."
        print(f"PNG ar JPG failų nerasta.{hint}")
        return 2

    totals: Counter[str] = Counter()
    saved = 0
    for path in images:
        report = check(path, settings)
        totals[report.status] += 1
        relative = path.relative_to(root)
        print_report(report, relative, settings.dpi)
        if fixing:
            saved += fix_one(report, output / relative.parent, settings, args)
        print()

    print("-" * 48)
    print(f"Iš viso: {len(images)} | " + " | ".join(f"{s}: {totals[s]}" for s in (OK, WARN, FAIL)))
    if fixing:
        print(f"Paruošta kopijų: {saved}")
    return 1 if totals[FAIL] else 0
