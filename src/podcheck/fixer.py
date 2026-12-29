"""Paruošimas: išsaugo pataisytą kopiją. Originalas niekada nekeičiamas."""

from __future__ import annotations

import shutil
from pathlib import Path

from PIL import Image

from .checker import Report, Settings, fit_scale, open_image


def output_path(source: Path, folder: Path, real_format: str) -> Path:
    """Paliekame tą patį vardą; jei plėtinys klaidingas, pridedame teisingą."""
    is_png = source.suffix.lower() == ".png"
    if is_png == (real_format == "PNG"):
        return folder / source.name
    return folder / (source.name + (".png" if real_format == "PNG" else ".jpg"))


def prepare(report: Report, destination: Path, settings: Settings) -> str:
    """Išsaugo paruoštą kopiją ir grąžina trumpą atliktų veiksmų aprašymą."""
    destination.parent.mkdir(parents=True, exist_ok=True)

    if _already_ready(report, settings):
        shutil.copy2(report.path, destination)
        return "nukopijuota be pakeitimų"

    image = open_image(report.path)
    actions = []

    if settings.size and image.size != settings.size:
        scale = fit_scale(image.size, settings.size)
        image = _fit_to_canvas(image, settings.size)
        if scale > 1:
            actions.append(f"padidinta {scale:.2f}x")
        elif scale < 1:
            actions.append("sumažinta")
        actions.append(f"drobė {settings.size[0]}x{settings.size[1]} px")

    keep_dpi = not settings.size and report.dpi and report.dpi >= settings.dpi
    dpi = report.dpi if keep_dpi else settings.dpi
    actions.append(f"{dpi} DPI")

    _save(image, destination, report.format, dpi)
    return ", ".join(actions)


def _already_ready(report: Report, settings: Settings) -> bool:
    if report.problems:
        return False
    return settings.size is None or (
        settings.size == (report.width, report.height) and report.dpi == settings.dpi
    )


def _fit_to_canvas(image: Image.Image, target: tuple[int, int]) -> Image.Image:
    """Įtelpa visas vaizdas: nekarpoma ir neiškraipoma, likę kraštai – tušti."""
    icc_profile = image.info.get("icc_profile")
    is_jpeg = image.format == "JPEG"

    if image.mode.startswith("I"):  # 16 bitų pilki PNG -> 8 bitai
        image = image.convert("I").point(lambda value: value * (1 / 257)).convert("L")

    if is_jpeg:
        background = {"CMYK": (0, 0, 0, 0), "L": 255}.get(image.mode, (255, 255, 255))
    else:
        if image.mode == "L":
            icc_profile = None  # pilkas profilis netiktų RGB vaizdui
        image = image.convert("RGBA")
        background = (0, 0, 0, 0)

    scale = fit_scale(image.size, target)
    new_size = tuple(
        min(limit, max(1, round(side * scale)))
        for side, limit in zip(image.size, target)
    )
    if new_size != image.size:
        image = image.resize(new_size, Image.Resampling.LANCZOS)

    canvas = Image.new(image.mode, target, background)
    canvas.paste(
        image, ((target[0] - new_size[0]) // 2, (target[1] - new_size[1]) // 2)
    )
    if icc_profile:
        canvas.info["icc_profile"] = icc_profile
    return canvas


def _save(image: Image.Image, destination: Path, file_format: str, dpi: int) -> None:
    options = {"dpi": (dpi, dpi)}
    if image.info.get("icc_profile"):
        options["icc_profile"] = image.info["icc_profile"]  # išlaikome spalvas
    if file_format == "JPEG":
        options.update(quality=95, subsampling=0)

    # Pirma rašome į laikiną failą, kad nutrūkus darbui neliktų pusės paveikslėlio.
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        image.save(temporary, format=file_format, **options)
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
