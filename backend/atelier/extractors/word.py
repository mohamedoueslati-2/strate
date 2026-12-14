import re

from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml.ns import qn
from docx.text.hyperlink import Hyperlink
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from .markdown import Extraction, escape, link, table


class WordContent:
    def __init__(self, out: Extraction, document) -> None:
        self.out = out
        numbering = next(
            (
                relation.target_part.element
                for relation in document.part.rels.values()
                if relation.reltype == RELATIONSHIP_TYPE.NUMBERING
            ),
            (),
        )
        self.abstract = {
            el.get(qn("w:abstractNumId")): el for el in numbering if el.tag == qn("w:abstractNum")
        }
        self.nums = {el.get(qn("w:numId")): el for el in numbering if el.tag == qn("w:num")}
        self.counters: dict[tuple[str, int], int] = {}

    def run(self, run: Run) -> str:
        chunks = []
        drawing_tags = {qn("w:drawing"), qn("w:pict"), qn("w:object")}
        for child in run._element:
            name = child.tag.rsplit("}", 1)[-1]
            if name in ("t", "tab", "br", "cr", "noBreakHyphen"):
                chunks.append(
                    escape(child.text or "")
                    if name == "t"
                    else {"tab": " ", "br": "\n", "cr": "\n", "noBreakHyphen": "‑"}[name]
                )
            elif child.tag in drawing_tags:
                images = child.xpath('.//a:blip | .//*[local-name()="imagedata"]')
                alt = next((el.get("descr") for el in child.xpath(".//wp:docPr")), "")
                for image in images:
                    rid = image.get(qn("r:embed")) or image.get(qn("r:id"))
                    external = image.get(qn("r:link"))
                    if rid and rid in run.part.related_parts:
                        part = run.part.related_parts[rid]
                        chunks.append(self.out.image(part.blob, part.partname.ext, alt))
                    elif (external or rid) in run.part.rels:
                        chunks.append(
                            link("Linked image", run.part.rels[external or rid].target_ref)
                        )
                if not images or child.tag == qn("w:object"):
                    self.out.warnings.add(
                        "Some Word drawings or embedded objects could not be represented."
                    )
                for element in child.xpath(".//w:txbxContent//w:p"):
                    chunks.append("\n" + self.paragraph(Paragraph(element, run._parent)) + "\n")
        return "".join(chunks)

    def list_marker(self, paragraph: Paragraph) -> str:
        styles = [paragraph._p]
        style = paragraph.style
        while style is not None:
            styles.append(style._element)
            style = style.base_style
        details = {}
        for element in styles:
            for node in element.xpath("./w:pPr/w:numPr/*"):
                details.setdefault(node.tag, node.get(qn("w:val")))
        num_id = details.get(qn("w:numId"))
        if num_id == "0":
            return ""
        depth = int(details.get(qn("w:ilvl"), "0"))
        if num_id not in self.nums:
            return (
                "- "
                if paragraph.style.name.startswith("List Bullet")
                else ("1. " if paragraph.style.name.startswith("List Number") else "")
            )
        num = self.nums[num_id]
        abstract_id = num.find(qn("w:abstractNumId")).get(qn("w:val"))
        abstract = self.abstract.get(abstract_id)
        level = (
            next(
                (el for el in abstract.findall(qn("w:lvl")) if el.get(qn("w:ilvl")) == str(depth)),
                None,
            )
            if abstract is not None
            else None
        )
        override = next(
            (el for el in num.findall(qn("w:lvlOverride")) if el.get(qn("w:ilvl")) == str(depth)),
            None,
        )
        if override is not None and override.find(qn("w:lvl")) is not None:
            level = override.find(qn("w:lvl"))
        fmt = level.find(qn("w:numFmt")) if level is not None else None
        indent = "    " * depth
        if fmt is None or fmt.get(qn("w:val")) == "bullet":
            return indent + "- "
        if fmt.get(qn("w:val")) == "none":
            return ""
        start = override.find(qn("w:startOverride")) if override is not None else None
        if start is None and level is not None:
            start = level.find(qn("w:start"))
        key = (num_id, depth)
        count = (
            self.counters.get(key, int(start.get(qn("w:val"))) - 1 if start is not None else 0) + 1
        )
        self.counters[key] = count
        for child in list(self.counters):
            if child[0] == num_id and child[1] > depth:
                del self.counters[child]
        return indent + f"{count}. "

    def paragraph(self, paragraph: Paragraph) -> str:
        chunks = []
        for element in paragraph._p.xpath(".//w:r"):
            if next(iter(element.iterancestors(qn("w:p"))), None) is not paragraph._p:
                continue
            if any(node.tag == qn("w:del") for node in element.iterancestors()):
                continue
            value = self.run(Run(element, paragraph))
            parent = element.getparent()
            if value and parent.tag == qn("w:hyperlink"):
                hyperlink = Hyperlink(parent, paragraph)
                if hyperlink.url:
                    value = link(value, hyperlink.url)
            chunks.append(value)
        content = "".join(chunks).strip()
        if not content:
            return ""
        style = paragraph.style.name
        if match := re.fullmatch(r"Heading (\d+)", style):
            return "#" * min(6, int(match[1])) + " " + content
        if style == "Title":
            return "# " + content
        marker = self.list_marker(paragraph)
        return marker + content.replace("\n", "\n" + " " * len(marker)) if marker else content

    def blocks(self, container) -> list[str]:
        blocks = []
        for element in container.iter_inner_content():
            if isinstance(element, Paragraph):
                blocks.append(self.paragraph(element))
            else:
                rows = []
                seen = set()
                for row in element.rows:
                    values = [""] * row.grid_cols_before
                    for cell in row.cells:
                        values.append("\n".join(self.blocks(cell)) if cell._tc not in seen else "")
                        seen.add(cell._tc)
                    rows.append(values + [""] * row.grid_cols_after)
                blocks.append(table(rows))
        return blocks
