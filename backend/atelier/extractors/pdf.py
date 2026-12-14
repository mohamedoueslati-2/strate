import re
from statistics import median
from threading import Lock

import pymupdf as pdf

from .markdown import Extraction, escape, link, table

PDF_LOCK = Lock()


def page_content(page: pdf.Page, out: Extraction) -> list[str]:
    items = []
    tables = []
    try:
        for found in page.find_tables().tables:
            content = table([[escape(cell or "") for cell in row] for row in found.extract()])
            if content:
                box = pdf.Rect(found.bbox)
                tables.append(box)
                items.append((box.y0, box.x0, content))
    except (ValueError, RuntimeError, TypeError, IndexError, AttributeError):
        out.warnings.add(f"Table detection was incomplete on page {page.number + 1}.")

    targets = []
    for annotation in page.get_links():
        kind = annotation.get("kind")
        url = annotation.get("uri") or annotation.get("file")
        if kind == pdf.LINK_GOTO and annotation.get("page", -1) >= 0:
            url = f"#page-{annotation['page'] + 1}"
        if url:
            targets.append((pdf.Rect(annotation["from"]), url))
        else:
            out.warnings.add("Some PDF link actions could not be represented as URLs.")

    blocks = page.get_text("dict", clip=pdf.INFINITE_RECT())["blocks"]
    sizes = [
        span["size"]
        for block in blocks
        if block["type"] == 0
        for line in block["lines"]
        for span in line["spans"]
        if span["text"].strip()
    ]
    normal = median(sizes) if sizes else 0
    used_links = set()
    for block in blocks:
        if block["type"] == 1:
            content = out.image(block["image"], block["ext"])
            if block.get("mask"):
                out.warnings.add("Some PDF images have a separate transparency mask.")
        elif block["type"] == 0:
            rendered = []
            for line in block["lines"]:
                spans = []
                raw = "".join(span["text"] for span in line["spans"])
                for span in line["spans"]:
                    rect = pdf.Rect(span["bbox"])
                    if any(rect.tl + (rect.br - rect.tl) * 0.5 in box for box in tables):
                        continue
                    value = escape(span["text"])
                    for index, (box, url) in enumerate(targets):
                        if (
                            rect.intersects(box)
                            and (rect & box).get_area() >= rect.get_area() * 0.35
                        ):
                            value = link(value, url)
                            used_links.add(index)
                            break
                    spans.append(value)
                text = "".join(spans).strip()
                if not text:
                    continue
                size = max(span["size"] for span in line["spans"])
                bullet = re.match(r"^\s*[•◦▪]\s*", raw)
                number = re.match(r"^\s*(\d+)[.)]\s+", raw)
                if bullet and re.match(r"^[•◦▪]", text):
                    text = "- " + re.sub(r"^[•◦▪]\s*", "", text)
                elif number:
                    text = re.sub(r"^\d+\\[.)]\s+", number[1] + ". ", text)
                elif size >= normal * 1.24 and len(raw) < 130 and not text.startswith("["):
                    if rendered:
                        rendered.append("")
                    text = "### " + text + "\n"
                rendered.append(text)
            content = "\n".join(rendered).strip()
        else:
            continue
        if content:
            x, y, *_ = block["bbox"]
            items.append((y, x, content))

    for index, (box, url) in enumerate(targets):
        if index not in used_links:
            items.append((box.y0, box.x0, link(escape(url), url)))
    return [content for _, _, content in sorted(items, key=lambda item: item[:2])]
