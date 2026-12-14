import json
import math
import re
import shutil
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import numpy as np
import pymupdf
from docx import Document
from PIL import Image, ImageOps
from pptx import Presentation

from . import config
from .extractors.markdown import Extraction
from .extractors.pdf import PDF_LOCK, page_content
from .extractors.powerpoint import paragraphs, shape_content
from .extractors.word import WordContent


@dataclass
class Passage:
    locator: str
    raw: str
    visual: str | None = None
    clip: str | None = None
    page: int | None = None
    start: float | None = None
    end: float | None = None


def clean(text):
    text = re.sub(r"!\[(.*?)\]\(images/[^)]+\)", r"\1", text)
    text = re.sub(r"\\([^\w\s])", r"\1", text)
    return re.sub(r"(?m)^#{1,6} +", "", text).strip()


def split_text(text, limit=4200):
    while len(text) > limit:
        end = text.rfind("\n", limit // 2, limit)
        if end < 0:
            end = text.rfind(" ", limit // 2, limit)
        end = end if end > 0 else limit
        yield text[:end].strip()
        text = text[end:].lstrip()
    yield text


def contact_sheet(extraction, blocks, folder, filename):
    refs = dict.fromkeys(re.findall(r"\]\((images/[^)]+)\)", "\n".join(blocks)))
    slides = []
    for ref in refs:
        try:
            with Image.open(BytesIO(extraction.images[ref])) as img:
                tile = ImageOps.contain(img.convert("RGB"), (600, 450))
                slides.append(tile)
        except (KeyError, OSError, ValueError):
            continue
    if not slides:
        return None
    cols = min(3, len(slides))
    cell = min(540, max(100, 1600 // max(cols, math.ceil(len(slides) / cols))))
    sheet = Image.new("RGB", (cols * cell, math.ceil(len(slides) / cols) * cell), "white")
    for index, tile in enumerate(slides):
        tile.thumbnail((cell, cell))
        sheet.paste(
            tile,
            (
                index % cols * cell + (cell - tile.width) // 2,
                index // cols * cell + (cell - tile.height) // 2,
            ),
        )
    sheet.thumbnail((1600, 1600))
    sheet.save(folder / filename, quality=87)
    return filename


def pdf_passages(path):
    result = []
    with PDF_LOCK, pymupdf.open(path) as doc:
        if not doc.is_pdf:
            raise ValueError("Ce fichier ne contient pas un document PDF.")
        if doc.needs_pass:
            raise ValueError("Ce PDF est protégé par un mot de passe.")
        for page in doc:
            number = page.number + 1
            name = f"page-{number}.jpg"
            scale = min(1.65, 1400 / max(page.rect.width, page.rect.height, 1))
            page.get_pixmap(
                matrix=pymupdf.Matrix(scale, scale), alpha=False, colorspace=pymupdf.csRGB
            ).save(path.parent / name)
            raw = clean("\n".join(page_content(page, Extraction())))
            result.extend(
                Passage(f"Page {number}", part, name, page=number) for part in split_text(raw)
            )
    return result


def validate_office(path, main_part):
    try:
        with ZipFile(path) as archive:
            members = archive.infolist()
            if len(members) > 10000 or sum(m.file_size for m in members) > 250 * 1024**2:
                raise ValueError("Le document Office décompressé est trop volumineux.")
            if main_part not in archive.namelist() or any(m.flag_bits & 1 for m in members):
                raise ValueError("Format Office incorrect ou document protégé.")
    except BadZipFile as exc:
        raise ValueError("Ce fichier n’est pas un document Office valide.") from exc


def word_passages(path):
    validate_office(path, "word/document.xml")
    doc = Document(path)
    out = Extraction()
    content = WordContent(out, doc)
    blocks = list(filter(None, content.blocks(doc)))
    groups, group = [], []
    for block in blocks:
        if group and (block.startswith("#") or sum(map(len, group)) + len(block) > 4200):
            groups.append(group)
            group = []
        group.append(block)
    if group:
        groups.append(group)
    sections = []
    for index, group in enumerate(groups, 1):
        visual = contact_sheet(out, group, path.parent, f"section-{index}.jpg")
        sections.extend(
            Passage(f"Section {index}", part, visual)
            for part in split_text(clean("\n\n".join(group)))
        )
    return sections


def slide_passages(path):
    validate_office(path, "ppt/presentation.xml")
    result = []
    for index, slide in enumerate(Presentation(path).slides, 1):
        out, blocks = Extraction(), []
        title = slide.shapes.title
        for shape in slide.shapes:
            blocks.extend(shape_content(shape, out, title.shape_id if title is not None else None))
        if slide.has_notes_slide and (frame := slide.notes_slide.notes_text_frame) is not None:
            blocks.extend(paragraphs(frame))
        visual = contact_sheet(out, blocks, path.parent, f"slide-{index}.jpg")
        text = clean("\n\n".join(blocks))
        result.extend(
            Passage(f"Diapositive {index}", part, visual, page=index) for part in split_text(text)
        )
    return result


def media_command(program, *args):
    executable = shutil.which(program)
    if not executable:
        raise ValueError(f"{program} est requis pour traiter les vidéos. Installez FFmpeg.")
    process = subprocess.run(
        [executable, "-v", "error", *map(str, args)],
        capture_output=True,
        timeout=1800,
        stdin=subprocess.DEVNULL,
    )
    if process.returncode:
        raise ValueError(f"{program} ne peut pas lire cette vidéo.")
    return process.stdout


@lru_cache(maxsize=1)
def whisper():
    from faster_whisper import WhisperModel

    try:
        return WhisperModel(
            config.WHISPER_MODEL, device="cpu", compute_type="int8", local_files_only=True
        )
    except (OSError, RuntimeError, ValueError):
        return WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")


def timestamp(seconds):
    return f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"


def video_passages(path):
    meta = json.loads(
        media_command("ffprobe", "-show_format", "-show_streams", "-of", "json", path)
    )
    if not any(s["codec_type"] == "video" for s in meta["streams"]):
        raise ValueError("Aucune piste vidéo détectée.")
    duration = float(meta["format"]["duration"])
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Durée de vidéo invalide.")
    audio = any(s["codec_type"] == "audio" for s in meta["streams"])
    speech = []
    if audio:
        pcm = media_command(
            "ffmpeg", "-i", path, "-vn", "-ac", 1, "-ar", 16000, "-f", "f32le", "pipe:1"
        )
        segments, _ = whisper().transcribe(
            np.frombuffer(pcm, dtype="<f4"), vad_filter=True, beam_size=3, word_timestamps=True
        )
        for segment in segments:
            speech.extend((word.start, word.word) for word in segment.words or [])
            if not segment.words:
                speech.append((segment.start, segment.text))
    passages = []
    for i, start in enumerate(range(0, math.ceil(duration), 16)):
        end = min(start + 16, duration)
        clip = f"clip-{i}.mp4"
        frame = f"frame-{i}.jpg"
        media_command(
            "ffmpeg",
            "-y",
            "-ss",
            start,
            "-i",
            path,
            "-t",
            end - start,
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-vf",
            "fps=2:round=up,scale=480:480:force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-ac",
            1,
            "-ar",
            16000,
            path.parent / clip,
        )
        media_command(
            "ffmpeg",
            "-y",
            "-ss",
            start,
            "-i",
            path,
            "-frames:v",
            1,
            "-vf",
            "scale=760:-2",
            "-q:v",
            3,
            path.parent / frame,
        )
        if not (path.parent / frame).is_file():
            raise ValueError("Impossible de décoder une image de cette séquence.")
        raw = "".join(word for t, word in speech if start <= t < end).strip()
        passages.append(
            Passage(
                f"{timestamp(start)} – {timestamp(end)}", raw, frame, clip, start=start, end=end
            )
        )
    return passages, duration


def extract(path: Path, kind: str):
    if kind == "video":
        return video_passages(path)
    handlers = {"pdf": pdf_passages, "word": word_passages, "slides": slide_passages}
    return handlers[kind](path), None
