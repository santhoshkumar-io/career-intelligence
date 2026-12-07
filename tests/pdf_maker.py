"""Build tiny PDFs in memory for tests, so no sample files are needed."""


def make_pdf(lines: list[str]) -> bytes:
    """One-page PDF with the given lines as real text. No lines → a blank page."""
    ops = ["BT", "/F1 12 Tf", "14 TL", "72 720 Td"]
    for line in lines:
        safe = line.replace("\\", "\\\\").replace("(", r"\(").replace(")", r"\)")
        ops.append(f"({safe}) Tj T*")
    ops.append("ET")
    stream = "\n".join(ops).encode() if lines else b""
    return _build(stream, resources=b"/Font << /F1 5 0 R >>", extra=_FONT)


def make_scanned_pdf(width: int = 200, height: int = 60) -> bytes:
    """One-page PDF that is only a picture (dark stripes, like lines of print), no text layer.

    This is what a scanner or a phone "scan to PDF" app produces.
    """
    pixels = bytes(
        (0 if (y // 6) % 2 and (x // 3) % 4 else 255) for y in range(height) for x in range(width)
    )
    image = (
        b"<< /Type /XObject /Subtype /Image /Width %d /Height %d "
        b"/ColorSpace /DeviceGray /BitsPerComponent 8 /Length %d >>\nstream\n"
        % (width, height, len(pixels))
        + pixels
        + b"\nendstream"
    )
    stream = b"q 468 0 0 140 72 600 cm /Im1 Do Q"
    return _build(stream, resources=b"/XObject << /Im1 5 0 R >>", extra=image)


_FONT = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"


def _build(stream: bytes, resources: bytes, extra: bytes) -> bytes:
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << " + resources + b" >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        extra,
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    return bytes(out)
