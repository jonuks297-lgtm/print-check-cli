"""Testai. Paleidimas: python -m pytest"""

import pytest
from PIL import Image

from podcheck.checker import FAIL, OK, WARN, Settings, check
from podcheck.cli import main, parse_size


def make(path, size=(1500, 1800), mode="RGB", color=None, **options):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new(mode, size, color or 0).save(path, **options)
    return path


def test_good_file(tmp_path):
    report = check(make(tmp_path / "a.png", dpi=(300, 300)), Settings())
    assert (report.status, report.dpi) == (OK, 300)


def test_missing_and_low_dpi_warn(tmp_path):
    assert check(make(tmp_path / "a.png"), Settings()).status == WARN
    assert check(make(tmp_path / "b.jpg", dpi=(72, 72)), Settings()).status == WARN


def test_small_and_broken_fail(tmp_path):
    assert check(make(tmp_path / "a.png", (300, 300)), Settings()).status == FAIL
    broken = tmp_path / "b.png"
    broken.write_bytes(b"tai ne paveikslelis")
    assert check(broken, Settings()).status == FAIL


def test_truncated_file_fails(tmp_path):
    path = make(tmp_path / "a.jpg", dpi=(300, 300))
    path.write_bytes(path.read_bytes()[:-2000])
    assert check(path, Settings()).status == FAIL


@pytest.mark.parametrize(
    "mode, color, expected",
    [
        ("RGB", (9, 9, 9), "nėra"),
        ("RGBA", (9, 9, 9, 255), "yra, bet nenaudojamas"),
        ("RGBA", (9, 9, 9, 0), "yra"),
    ],
)
def test_alpha(tmp_path, mode, color, expected):
    path = make(tmp_path / "a.png", mode=mode, color=color, dpi=(300, 300))
    assert check(path, Settings()).alpha == expected
    status = check(path, Settings(require_alpha=True)).status
    assert status == (OK if expected == "yra" else FAIL)


@pytest.mark.parametrize("side, status", [(2000, OK), (1000, WARN), (999, FAIL)])
def test_target_size(tmp_path, side, status):
    path = make(tmp_path / "a.png", (side, side), dpi=(300, 300))
    assert check(path, Settings(size=(2000, 2000))).status == status


def test_parse_size():
    assert parse_size("4500x5400", 300) == (4500, 5400)
    assert parse_size("30x40cm", 300) == (3543, 4724)
    assert parse_size("12x16in", 300) == (3600, 4800)
    for wrong in ("abc", "0x100", "100", "99999x10"):
        with pytest.raises(ValueError):
            parse_size(wrong, 300)


def test_fix_keeps_proportions_and_original(tmp_path):
    source = make(tmp_path / "in" / "a.png", (2000, 1000), color=(255, 0, 0))
    original = source.read_bytes()
    out = tmp_path / "out"
    assert main([str(source), "--size", "2000x2000", "-o", str(out)]) == 0

    with Image.open(out / "a.png") as image:
        assert image.size == (2000, 2000)
        assert round(image.info["dpi"][0]) == 300
        # Raudona dalis liko 2000x1000 ir yra centre, aplink – permatoma.
        assert image.getchannel("A").getbbox() == (0, 500, 2000, 1500)
    assert source.read_bytes() == original


def test_fix_jpeg_gets_white_border(tmp_path):
    source = make(tmp_path / "a.jpg", (2000, 1000))
    main([str(source), "--size", "1000x1000", "-o", str(tmp_path / "out")])
    with Image.open(tmp_path / "out" / "a.jpg") as image:
        assert image.size == (1000, 1000)
        assert image.getpixel((5, 5)) == (255, 255, 255)
        assert image.getpixel((500, 500)) == (0, 0, 0)


@pytest.mark.parametrize(
    "mode, extension",
    [("1", "png"), ("L", "png"), ("LA", "png"), ("P", "png"), ("I;16", "png"),
     ("L", "jpg"), ("CMYK", "jpg")],
)
def test_fix_handles_color_modes(tmp_path, mode, extension):
    source = make(tmp_path / f"a.{extension}", (1200, 1200), mode)
    out = tmp_path / "out"
    assert main([str(source), "-s", "1500x1000", "-o", str(out)]) == 0
    assert check(out / source.name, Settings(size=(1500, 1000))).status == OK


def test_ready_file_is_copied_unchanged(tmp_path):
    source = make(tmp_path / "a.jpg", dpi=(300, 300))
    main([str(source), "-o", str(tmp_path / "out")])
    assert (tmp_path / "out" / "a.jpg").read_bytes() == source.read_bytes()


def test_low_quality_needs_permission(tmp_path):
    source = make(tmp_path / "a.png", (300, 300))
    out = tmp_path / "out"
    command = [str(source), "-s", "2000x2000", "-o", str(out)]
    assert main(command) == 1
    assert not (out / "a.png").exists()
    main(command + ["--allow-low-quality"])
    assert (out / "a.png").exists()


def test_existing_copy_is_not_overwritten(tmp_path):
    source = make(tmp_path / "a.png")
    out = tmp_path / "out"
    out.mkdir()
    (out / "a.png").write_bytes(b"mano failas")
    main([str(source), "-o", str(out)])
    assert (out / "a.png").read_bytes() == b"mano failas"
    main([str(source), "-o", str(out), "--overwrite"])
    assert (out / "a.png").read_bytes() != b"mano failas"


def test_folder_and_subfolders(tmp_path, capsys):
    make(tmp_path / "a.png", dpi=(300, 300))
    make(tmp_path / "sub" / "b.JPG", dpi=(300, 300))
    main([str(tmp_path)])
    assert "Iš viso: 1 " in capsys.readouterr().out
    # Išvesties aplankas viduje antrą kartą netikrinamas.
    out = tmp_path / "paruosta"
    for _ in range(2):
        main([str(tmp_path), "-r", "-o", str(out)])
        assert "Iš viso: 2 " in capsys.readouterr().out
    assert (out / "sub" / "b.JPG").exists()


def test_output_cannot_be_source_folder(tmp_path):
    source = make(tmp_path / "a.png")
    with pytest.raises(SystemExit):
        main([str(source), "-o", str(tmp_path), "--overwrite"])


def test_exif_rotation(tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6  # pasukta 90°
    source = make(tmp_path / "a.jpg", (2000, 1000), exif=exif)
    report = check(source, Settings())
    assert (report.width, report.height) == (1000, 2000)
    main([str(source), "-o", str(tmp_path / "out")])
    with Image.open(tmp_path / "out" / "a.jpg") as image:
        assert image.size == (1000, 2000)
        assert image.getexif().get(0x0112, 1) == 1


def test_wrong_extension(tmp_path):
    source = make(tmp_path / "a.png", format="JPEG", dpi=(300, 300))
    assert check(source, Settings()).status == WARN
    main([str(source), "-o", str(tmp_path / "out")])
    assert (tmp_path / "out" / "a.png.jpg").exists()
