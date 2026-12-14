from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn
from pptx.shapes.picture import Picture

from .markdown import Extraction, escape, link, table


def paragraphs(frame, inherited=()) -> list[str]:
    result = []
    for paragraph in frame.paragraphs:
        text = []
        for child in paragraph._p:
            name = child.tag.rsplit("}", 1)[-1]
            if name == "br":
                text.append("\n")
            elif name in ("r", "fld"):
                value = escape(child.findtext(qn("a:t"), ""))
                properties = child.find(qn("a:rPr"))
                target = properties.find(qn("a:hlinkClick")) if properties is not None else None
                rid = target.get(qn("r:id")) if target is not None else None
                if rid in frame.part.rels:
                    relation = frame.part.rels[rid]
                    url = relation.target_ref
                    value = link(value, url)
                text.append(value)
        value = "".join(text).strip()
        if not value:
            continue
        level = paragraph.level
        style = qn(f"a:lvl{level + 1}pPr")
        props = [paragraph._p.find(qn("a:pPr")), *(el.find(style) for el in inherited)]
        bullet = next(
            (
                child
                for prop in props
                if prop is not None
                for child in prop
                if child.tag
                in {qn(f"a:{key}") for key in ("buNone", "buChar", "buAutoNum", "buBlip")}
            ),
            None,
        )
        if bullet is not None and bullet.tag != qn("a:buNone"):
            marker = bullet.get("startAt", "1") + ". " if bullet.tag == qn("a:buAutoNum") else "- "
            value = "    " * level + marker + value.replace("\n", " ")
        result.append(value)
    return result


def numeric_cache(series, name: str) -> dict[int, str]:
    points = series._element.xpath(f"./c:{name}//c:pt[c:v]")
    return {int(point.get("idx")): point.findtext(qn("c:v")) for point in points}


def chart_content(chart) -> list[str]:
    blocks = ["### Chart"]
    if chart.has_title and chart.chart_title.has_text_frame:
        blocks.extend(paragraphs(chart.chart_title.text_frame))
    for plot in chart.plots:
        categories = [category.label for category in getattr(plot, "categories", ())]
        for series in plot.series:
            values = series.values
            x_values = numeric_cache(series, "xVal")
            bubble_sizes = numeric_cache(series, "bubbleSize")
            headings = ["X" if x_values else "Category", "Value"]
            if bubble_sizes:
                headings.append("Bubble size")
            rows = [headings]
            for index, value in enumerate(values):
                label = categories[index] if index < len(categories) else index + 1
                row = [x_values.get(index) if x_values else label, value]
                if bubble_sizes:
                    row.append(bubble_sizes.get(index))
                rows.append(["" if cell is None else escape(cell) for cell in row])
            if series.name:
                blocks.append(f"**{escape(series.name)}**")
            blocks.append(table(rows))
    return blocks


def shape_content(shape, out: Extraction, title_id: int | None) -> list[str]:
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        return [block for child in shape.shapes for block in shape_content(child, out, None)]
    if isinstance(shape, Picture):
        alt = next((element.get("descr") for element in shape._element.xpath(".//p:cNvPr")), "")
        try:
            image = shape.image
            content = [out.image(image.blob, image.ext, alt)]
        except ValueError:
            out.warnings.add("A linked or unavailable PowerPoint picture was not embedded.")
            content = []
    elif shape.has_table:
        content = [
            table(
                [
                    [
                        "" if cell.is_spanned else "\n".join(paragraphs(cell.text_frame))
                        for cell in row.cells
                    ]
                    for row in shape.table.rows
                ]
            )
        ]
    elif shape.has_chart:
        try:
            content = chart_content(shape.chart)
        except (ValueError, TypeError, AttributeError, NotImplementedError, KeyError):
            out.warnings.add("Some native PowerPoint chart data could not be read.")
            content = ["### Chart"]
    elif shape.has_text_frame:
        inherited = list(shape._element.xpath("./p:txBody/a:lstStyle"))
        if shape.is_placeholder:
            layout = shape.part.slide.slide_layout
            placeholder = layout.placeholders.get(idx=shape.placeholder_format.idx)
            if placeholder is not None:
                inherited.extend(placeholder._element.xpath("./p:txBody/a:lstStyle"))
            master = layout.slide_master
            kind = "titleStyle" if shape.shape_id == title_id else "bodyStyle"
            style = master._element.find(f"{qn('p:txStyles')}/{qn(f'p:{kind}')}")
            if (
                style is not None
                and shape.shape_id != title_id
                and shape.placeholder_format.type.name
                in {"BODY", "OBJECT", "VERTICAL_BODY", "VERTICAL_OBJECT"}
            ):
                inherited.append(style)
        lines = paragraphs(shape.text_frame, inherited)
        if lines and shape.shape_id == title_id:
            lines[0] = "### " + lines[0]
            content = lines
        else:
            content = ["\n".join(lines)] if lines else []
    else:
        out.warnings.add(
            f"Some PowerPoint elements of type {shape.shape_type} could not be represented."
        )
        content = []
    click = getattr(shape, "click_action", None)
    if click and click.hyperlink.address:
        content.append(link(escape(shape.name), click.hyperlink.address))
    return content
