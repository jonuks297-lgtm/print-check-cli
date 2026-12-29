"""Patikra: perskaito paveikslėlį ir nusprendžia, ar jis tinka spaudai.

Šis modulis failų niekada nekeičia.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps

OK = "TINKA"
WARN = "ĮSPĖJIMAS"
FAIL = "NETINKA"

EXTENSIONS = {".png", ".jpg", ".jpeg"}
FORMATS = ("PNG", "JPEG", "MPO")  # MPO – kai kurių telefonų JPG atmaina

DEFAULT_DPI = 300
DEFAULT_MIN_SIDE = 1000  # px; taikoma tik tada, kai nenurodytas --size
MAX_UPSCALE = 2.0  # didinant daugiau kartų, spauda bus aiškiai neryški
RATIO_TOLERANCE = 0.01  # 1 % proporcijų skirtumo nelaikome problema

# Spaudos failai būna dideli, todėl pakeliame Pillow saugiklį (klaida virš 500 MP).
Image.MAX_IMAGE_PIXELS = 250_000_000


@dataclass
class Settings:
    size: tuple[int, int] | None = None  # norimi matmenys pikseliais
    dpi: int = DEFAULT_DPI
    min_side: int = DEFAULT_MIN_SIDE
    require_alpha: bool = False


@dataclass
class Report:
    path: Path
    width: int = 0
    height: int = 0
    dpi: int | None = None  # None – failas DPI nenurodo
    format: str = ""
    alpha: str = ""
    problems: list[tuple[str, str]] = field(default_factory=list)
    low_resolution: bool = False

    def add(self, level: str, message: str) -> None:
        self.problems.append((level, message))

    @property
    def status(self) -> str:
        levels = {level for level, _ in self.problems}
        if FAIL in levels:
            return FAIL
        return WARN if WARN in levels else OK

    @property
    def only_low_resolution(self) -> bool:
        """Ar vienintelė NETINKA priežastis yra per maža raiška?"""
        failures = [level for level, _ in self.problems if level == FAIL]
        return self.low_resolution and len(failures) == 1


def open_image(path: Path) -> Image.Image:
    """Atidaro ir visiškai perskaito failą, kad išryškėtų sugadinti duomenys."""
    with Image.open(path, formats=FORMATS) as image:
        image.load()
        real_format = "PNG" if image.format == "PNG" else "JPEG"
        # Telefonų nuotraukos dažnai pasuktos tik metaduomenyse (EXIF).
        upright = ImageOps.exif_transpose(image)
    upright.format = real_format
    return upright


def read_dpi(image: Image.Image) -> int | None:
    value = image.info.get("dpi")
    if not value:
        return None
    try:
        dpi = round(float(min(value)))  # PNG 300 DPI saugo kaip 299,9994
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None
    return dpi if dpi > 1 else None


def describe_alpha(image: Image.Image) -> str:
    """Grąžina: 'nėra', 'yra' arba 'yra, bet nenaudojamas'."""
    if not image.has_transparency_data:
        return "nėra"
    lowest, _ = image.convert("RGBA").getchannel("A").getextrema()
    return "yra" if lowest < 255 else "yra, bet nenaudojamas"


def fit_scale(size: tuple[int, int], target: tuple[int, int]) -> float:
    """Kiek kartų keisti dydį, kad visas vaizdas tilptų ir neišsikraipytų."""
    return min(target[0] / size[0], target[1] / size[1])


def check(path: Path, settings: Settings) -> Report:
    report = Report(path)
    try:
        image = open_image(path)
    except Image.DecompressionBombError:
        report.add(FAIL, "Failas per didelis (virš 500 megapikselių).")
        return report
    except Exception as error:  # sugadintas failas gali sukelti įvairių klaidų
        report.add(FAIL, f"Nepavyko perskaityti failo ({type(error).__name__}).")
        return report

    report.width, report.height = image.size
    report.dpi = read_dpi(image)
    report.format = image.format
    report.alpha = describe_alpha(image)

    _check_dimensions(report, settings)
    _check_dpi(report, settings)
    _check_alpha(report, settings)

    expected = "PNG" if path.suffix.lower() == ".png" else "JPEG"
    if report.format != expected:
        report.add(WARN, f"Plėtinys {path.suffix}, bet viduje – {report.format}.")
    return report


def _check_dimensions(report: Report, settings: Settings) -> None:
    size = (report.width, report.height)

    if settings.size is None:
        if min(size) < settings.min_side:
            report.low_resolution = True
            report.add(
                FAIL,
                f"Per mažas: trumpoji kraštinė {min(size)} px, "
                f"reikia bent {settings.min_side} px.",
            )
        return

    target = settings.size
    wanted = f"{target[0]}x{target[1]} px"
    scale = fit_scale(size, target)
    real_dpi = int(settings.dpi / scale)

    if scale > MAX_UPSCALE:
        report.low_resolution = True
        report.add(FAIL, f"Per mažas {wanted} spaudai: realiai tik ~{real_dpi} DPI.")
    elif scale > 1:
        report.add(WARN, f"Mažesnis už {wanted}: realiai ~{real_dpi} DPI.")

    ratio_difference = abs((size[0] / size[1]) / (target[0] / target[1]) - 1)
    if ratio_difference > RATIO_TOLERANCE:
        report.add(WARN, f"Proporcijos nesutampa su {wanted}: liks tušti kraštai.")


def _check_dpi(report: Report, settings: Settings) -> None:
    if report.dpi is None:
        report.add(WARN, f"Faile nenurodytas DPI (reikia {settings.dpi}).")
    elif report.dpi < settings.dpi:
        report.add(WARN, f"DPI per mažas: {report.dpi}, reikia bent {settings.dpi}.")


def _check_alpha(report: Report, settings: Settings) -> None:
    if settings.require_alpha and report.alpha != "yra":
        report.add(FAIL, "Reikalaujama permatomo fono, bet jo nėra.")
