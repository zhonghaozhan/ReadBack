"""Render a simulated sentence below its exhibit. No extra prompt or margin label."""

from html import escape


def _render(raw, sentence):
    import pymupdf as fitz

    original = fitz.Pixmap(raw)
    width = max(300, original.width)
    # Match the extractor's normal 3x PDF scale, using ordinary caption typography.
    scale = min(3, max(1, width / 220))
    with fitz.open() as doc:
        page = doc.new_page(width=width / scale, height=2300)
        rect = fitz.Rect(2, 0, page.rect.width - 2, page.rect.height)
        spare, ratio = page.insert_htmlbox(
            rect,
            "<div>" + escape(sentence) + "</div>",
            css="* { font-family: serif; font-size: 9pt; line-height: 1.17; margin: 0; padding: 0; }",
            scale_low=1,
        )
        if spare < 0 or ratio < 1:
            raise ValueError("Caption does not fit. Use a shorter sentence.")
        lines = page.get_pixmap(
            matrix=fitz.Matrix(scale, scale),
            clip=fitz.Rect(0, 0, width / scale, rect.height - spare + 2),
        )
    # Preserve the original rows; no resizing, emphasis, or model-visible marker.
    if original.colorspace is None:
        raise ValueError("Missing color space in exhibit")
    if original.colorspace.n != 3:
        original = fitz.Pixmap(fitz.csRGB, original)
    if original.alpha:
        original = fitz.Pixmap(original, 0)
    dest = fitz.Pixmap(
        fitz.csRGB, fitz.IRect(0, 0, width, original.height + lines.height), 0
    )
    dest.clear_with(255)
    dest.copy(original, original.irect)
    lines.set_origin(0, original.height)
    dest.copy(lines, lines.irect)
    return dest.tobytes("png")


def simulate(doc, images, additions):
    return [
        _render(b, additions[x["id"]]) if x["id"] in additions else b
        for x, b in zip(doc["exhibits"], images, strict=True)
    ]
