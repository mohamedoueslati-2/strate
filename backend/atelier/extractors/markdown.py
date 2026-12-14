import hashlib
import re
from urllib.parse import quote


def escape(value: object) -> str:
    return re.sub(r"([\\\x60*_{}\[\]()#+.!|<>~&=-])", r"\\\1", str(value))


def link(label: str, url: str) -> str:
    return f"[{label}]({quote(url, safe=':/?#[]@!$&*+,;=%')})"


def table(rows: list[list[str]]) -> str:
    if not rows or not (width := max(map(len, rows))):
        return ""

    def format_cell(cell: str) -> str:
        return re.sub(
            r"(?<!\\)(?:\\\\)*\|", lambda match: match[0][:-1] + r"\|", cell.replace("\n", "<br>")
        )

    lines = [
        "| " + " | ".join([format_cell(cell) for cell in row] + [""] * (width - len(row))) + " |"
        for row in rows
    ]
    return "\n".join([lines[0], "| " + " | ".join(["---"] * width) + " |", *lines[1:]])


class Extraction:
    def __init__(self) -> None:
        self.warnings: set[str] = set()
        self.images: dict[str, bytes] = {}
        self.image_names: dict[bytes, str] = {}

    def image(self, blob: bytes, extension: str, caption: str = "") -> str:
        digest = hashlib.sha256(blob).digest()
        if digest not in self.image_names:
            ext = extension.lower().lstrip(".")
            ext = ext if re.fullmatch("[a-z0-9]{1,12}", ext) else "bin"
            path = f"images/image_{len(self.images) + 1:03}.{ext}"
            self.image_names[digest] = path
            self.images[path] = blob
        return "!" + link(escape(" ".join((caption or "Image").split())), self.image_names[digest])
