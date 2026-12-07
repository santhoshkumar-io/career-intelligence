from core.read import CANT_READ, read_file
from tests.pdf_maker import make_pdf, make_scanned_pdf

RESUME_LINES = ["Jane Doe", "Experience", "Data Analyst, Acme Ltd, 2019 - 2022"]


def test_pdf_text_is_read():
    result = read_file("resume.pdf", make_pdf(RESUME_LINES))
    assert result.ok
    for line in RESUME_LINES:
        assert line in result.text


def test_blank_pdf_is_cant_read():
    # A scanned page has no text layer: same as a blank page to the reader.
    result = read_file("scan.pdf", make_pdf([]))
    assert not result.ok
    assert result.error.startswith(CANT_READ)
    assert "scanned" in result.error


def test_broken_pdf_is_cant_read_not_a_crash():
    result = read_file("broken.pdf", b"this is not a pdf")
    assert not result.ok
    assert result.error.startswith(CANT_READ)


def test_txt_utf8_and_windows_encodings():
    text = "Café manager, 2019 – 2022, Experience section"
    assert read_file("a.txt", text.encode("utf-8")).text == text
    assert read_file("b.txt", text.encode("cp1252")).text == text


def test_empty_txt_is_cant_read():
    result = read_file("empty.txt", b"   \n\n  ")
    assert result.error == f"{CANT_READ}: no text found"


def test_blank_lines_are_collapsed():
    data = b"Experience   \r\n\r\n\r\n\r\nEducation and more words here"
    assert read_file("a.txt", data).text == "Experience\n\nEducation and more words here"


def test_image_only_pdf_is_cant_read():
    # Same shape as a real scan: one page holding a picture, no text layer.
    result = read_file("scan.pdf", make_scanned_pdf())
    assert result.error == f"{CANT_READ}: no text found. It may be a scanned image"
