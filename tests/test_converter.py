from __future__ import annotations

import zipfile
from pathlib import Path

import pikepdf
import pytest

from pdg2pdf.converter import _repair_legacy_chinese_text, _zip_member_name, convert_book

ROOT = Path(__file__).parent
SAMPLES = ROOT / "test_data"


def test_real_sample_directory_converts_all_page_types(tmp_path):
    result = convert_book(SAMPLES, tmp_path / "book.pdf")
    assert result.page_count == 16
    with pikepdf.open(result.output) as pdf:
        assert len(pdf.pages) == 16
        assert str(pdf.docinfo.Title).startswith("华北地方")
        with pdf.open_outline() as outline:
            assert outline.root
            assert outline.root[0].title.startswith("第一章")


def test_cp437_garbled_chinese_text_is_recovered():
    assert _repair_legacy_chinese_text("╓╨╬──┐┬╝") == "中文目录"


def test_progress_text_repairs_garbled_chinese_filename(tmp_path):
    from PIL import Image

    source = tmp_path / "source"
    source.mkdir()
    Image.new("RGB", (80, 100), "white").save(source / "╓╨╬──┐┬╝.png")
    events = []
    result = convert_book(
        source,
        tmp_path / "output.pdf",
        progress=lambda done, total, name: events.append((done, total, name)),
    )
    assert result.page_count == 1
    assert any(name == "正在扫描：中文目录.png" for _, _, name in events)
    assert any(name == "准备：中文目录.png" for _, _, name in events)


def test_legacy_chinese_zip_member_name_is_recovered():
    raw_name = "中文目录/000001.pdg".encode("gb18030")
    info = zipfile.ZipInfo(raw_name.decode("cp437"))
    info.flag_bits = 0
    assert _zip_member_name(info) == "中文目录/000001.pdg"


def test_zip_input_converts(tmp_path):
    archive = tmp_path / "book.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for path in SAMPLES.iterdir():
            if path.is_file():
                zf.write(path, path.name)
    result = convert_book(archive, tmp_path / "from-zip.pdf")
    assert result.page_count == 16


def test_uvz_input_converts(tmp_path):
    archive = tmp_path / "book.uvz"
    with zipfile.ZipFile(archive, "w") as zf:
        for path in SAMPLES.iterdir():
            if path.is_file():
                zf.write(path, path.name)
    result = convert_book(archive, tmp_path / "from-uvz.pdf")
    assert result.page_count == 16


def test_invalid_uvz_reports_archive_error(tmp_path):
    archive = tmp_path / "broken.uvz"
    archive.write_bytes(b"not a zip archive")
    with pytest.raises(ValueError, match="not a valid ZIP/UVZ"):
        convert_book(archive, tmp_path / "broken.pdf")


def test_zip_traversal_is_rejected(tmp_path):
    archive = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("../escape.pdg", b"not an image")
    with pytest.raises(RuntimeError, match="unsafe path"):
        convert_book(archive, tmp_path / "unsafe.pdf")
    assert not (tmp_path / "escape.pdg").exists()


def test_single_image_input_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="directory, ZIP or UVZ"):
        convert_book(SAMPLES / "cov001.jpg", tmp_path / "single.pdf")


def test_pages_share_maximum_width_by_default(tmp_path):
    from PIL import Image

    source = tmp_path / "original-size"
    source.mkdir()
    Image.new("RGB", (600, 900), "white").save(source / "000001.png")
    Image.new("RGB", (900, 600), "gray").save(source / "000002.png")
    result = convert_book(source, tmp_path / "original-size.pdf")
    with pikepdf.open(result.output) as pdf:
        dimensions = [
            (float(page.mediabox[2]) - float(page.mediabox[0]), float(page.mediabox[3]) - float(page.mediabox[1]))
            for page in pdf.pages
        ]
    assert dimensions[0] == pytest.approx((648.0, 972.0))
    assert dimensions[1] == pytest.approx((648.0, 432.0))


def test_progress_reports_directory_scan_and_page_preparation(tmp_path):
    from PIL import Image

    source = tmp_path / "progress"
    source.mkdir()
    Image.new("RGB", (100, 120), "white").save(source / "000001.png")
    events = []
    result = convert_book(
        source,
        tmp_path / "progress.pdf",
        progress=lambda done, total, name: events.append((done, total, name)),
    )
    assert result.page_count == 1
    assert any(total == 0 and name == "正在扫描目录" for done, total, name in events)
    assert any(total == 1 and name == "准备：000001.png" for done, total, name in events)
    assert events[-1] == (1, 1, "000001.png")


def test_page_with_white_margins_is_not_cropped(tmp_path):
    from PIL import Image

    source = tmp_path / "white-margins"
    source.mkdir()
    image = Image.new("RGB", (100, 120), "white")
    image.putpixel((10, 10), (0, 0, 0))
    image.save(source / "000001.png")
    result = convert_book(source, tmp_path / "white-margins.pdf")
    with pikepdf.open(result.output) as pdf:
        page = pdf.pages[0]
        width = float(page.mediabox[2]) - float(page.mediabox[0])
        height = float(page.mediabox[3]) - float(page.mediabox[1])
        image_object = next(iter(page.images.values()))
        embedded = pikepdf.PdfImage(image_object).as_pil_image()
    assert (width, height) == pytest.approx((72.0, 86.4))
    assert embedded.size == (100, 120)
    assert embedded.getpixel((99, 119)) == (255, 255, 255)


def test_pages_share_the_maximum_width(tmp_path):
    from PIL import Image

    source = tmp_path / "mixed"
    source.mkdir()
    Image.new("RGB", (600, 900), "white").save(source / "000001.jpg")
    Image.new("RGB", (900, 600), "gray").save(source / "000002.jpg")
    result = convert_book(source, tmp_path / "mixed.pdf", fixed_width=1200, dpi=300)
    with pikepdf.open(result.output) as pdf:
        widths = [float(page.mediabox[2]) - float(page.mediabox[0]) for page in pdf.pages]
        assert widths == pytest.approx([288.0, 288.0])


def test_pdf_named_pdg_is_preserved_and_scaled(tmp_path):
    from PIL import Image

    source = tmp_path / "text"
    source.mkdir()
    pdf_path = source / "000001.pdf"
    Image.new("RGB", (500, 700), "white").save(pdf_path, format="PDF", resolution=150)
    (source / "000002.pdg").write_bytes(pdf_path.read_bytes())
    result = convert_book(source, tmp_path / "text-out.pdf", fixed_width=1000, dpi=200)
    assert result.page_count == 2
    with pikepdf.open(result.output) as pdf:
        widths = [float(page.mediabox[2]) - float(page.mediabox[0]) for page in pdf.pages]
        assert widths == pytest.approx([360.0, 360.0])


def test_bookmark_json_override_and_export(tmp_path):
    import json
    from pdg2pdf.converter import export_bookmarks

    bookmarks = tmp_path / "bookmarks.json"
    export_bookmarks(SAMPLES, bookmarks)
    data = json.loads(bookmarks.read_text(encoding="utf-8"))
    assert data[0]["title"].startswith("第一章")
    data[0]["title"] = "Edited"
    bookmarks.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    convert_book(SAMPLES, tmp_path / "edited.pdf", bookmarks_file=bookmarks)
    with pikepdf.open(tmp_path / "edited.pdf") as pdf:
        with pdf.open_outline() as outline:
            assert outline.root[0].title == "Edited"


def test_broken_page_is_skipped_and_recorded(tmp_path):
    import io

    from PIL import Image

    source = tmp_path / "broken"
    source.mkdir()
    Image.new("RGB", (100, 120), "white").save(source / "000001.jpg")
    buffer = io.BytesIO()
    Image.new("RGB", (100, 120), "gray").save(buffer, format="JPEG")
    data = buffer.getvalue()
    (source / "000002.pdg").write_bytes(data[: len(data) // 2])
    Image.new("RGB", (100, 120), "black").save(source / "000003.jpg")
    result = convert_book(source, tmp_path / "broken.pdf", no_bookmarks=True)
    assert result.page_count == 2
    assert any("000002.pdg" in warning for warning in result.warnings)


def test_all_pages_broken_reports_details(tmp_path):
    source = tmp_path / "all-broken"
    source.mkdir()
    (source / "000001.pdg").write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 32)
    with pytest.raises(RuntimeError, match="000001.pdg"):
        convert_book(source, tmp_path / "all-broken.pdf", no_bookmarks=True)


def test_bookmarks_are_remapped_after_skipped_page(tmp_path):
    import io
    import zlib

    from PIL import Image

    source = tmp_path / "bookmarks-skip"
    source.mkdir()
    Image.new("RGB", (100, 120), "white").save(source / "000001.jpg")
    buffer = io.BytesIO()
    Image.new("RGB", (100, 120), "gray").save(buffer, format="JPEG")
    data = buffer.getvalue()
    (source / "000002.pdg").write_bytes(data[: len(data) // 2])
    Image.new("RGB", (100, 120), "black").save(source / "000003.jpg")
    (source / "BookContents.dat").write_bytes(zlib.compress("第三章|0|2|0|0\n".encode("gb18030")))
    result = convert_book(source, tmp_path / "bookmarks-skip.pdf")
    assert result.page_count == 2
    with pikepdf.open(result.output) as pdf:
        with pdf.open_outline() as outline:
            page = outline.root[0].resolved_destination(pdf).page
            assert pdf.pages.index(page) == 1
