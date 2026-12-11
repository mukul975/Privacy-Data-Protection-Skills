"""
Redaction Verification
Checks redacted files before they are released: are the removed values really
gone, and is anything hidden still in the file? Reads .docx, .xlsx, .pdf, .txt,
.md, .csv, .tsv and .json.

Usage:
    python process.py --removed removed.txt response.docx export.xlsx letter.pdf
    python process.py                    (builds sample files and checks them)

removed.txt holds one removed value per line. Values are masked in the report.
PDF text needs the pdftotext command (poppler-utils). Without it a PDF is
reported as NOT CHECKED, never as clean.

Exit code: 0 every file passed, 1 at least one file needs a person, 2 bad input.
"""

import argparse
import io
import json
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
import zlib
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from xml.etree import ElementTree

BLOCK = "BLOCK"              # a removed value, or text under a cover, is still readable
NOT_CHECKED = "NOT CHECKED"  # the tool could not read it, so nobody may call it clean
REVIEW = "REVIEW"            # hidden content a person has to look at
LEVELS = [BLOCK, NOT_CHECKED, REVIEW]

MAX_UNPACKED = 300 * 1024 * 1024
MAX_EMBED_DEPTH = 3
MAX_PDF_VERSIONS = 20
MAX_LINES = 40  # report lines per file
TEXT_TYPES = {".txt", ".md", ".csv", ".tsv", ".json"}
OFFICE_TYPES = {".docx", ".docm", ".xlsx", ".xlsm"}
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".emf", ".wmf", ".svg", ".webp", ".wdp"}
WHITE = {"FFFFFF", "FFFFFFFF"}


class NotCheckable(Exception):
    """The file, or one part of it, cannot be read here."""


@dataclass
class Finding:
    level: str
    where: str
    what: str


@dataclass
class FileReport:
    name: str
    findings: list[Finding] = field(default_factory=list)

    def add(self, level: str, where: str, what: str) -> None:
        finding = Finding(level, where, what)
        if finding not in self.findings:
            self.findings.append(finding)

    @property
    def decision(self) -> str:
        levels = {f.level for f in self.findings}
        if BLOCK in levels or NOT_CHECKED in levels:
            return "HOLD"
        return "REVIEW" if REVIEW in levels else "PASS"


# --- Removed values ---------------------------------------------------------

def fold(text: str) -> str:
    """Lower case, no accents, no invisible characters, single spaces."""
    text = re.sub(r"-[ \t]*\r?\n\s*", "-", text)  # word hyphenated at a line end
    if not text.isascii():
        text = unicodedata.normalize("NFKD", text)
        text = "".join(c for c in text if unicodedata.category(c) not in ("Mn", "Cf"))
    return re.sub(r"\s+", " ", text.casefold())


def possible_dates(value: str) -> list[date]:
    """Read 1987-03-14, 14/03/1987 or 03/14/1987. Ambiguous dates give both readings."""
    match = re.fullmatch(r"(\d{1,4})[-/.](\d{1,2})[-/.](\d{1,4})", value.strip())
    if not match:
        return []
    a, b, c = (int(g) for g in match.groups())
    found = []
    for year, month, day in ((a, b, c), (c, b, a), (c, a, b)):
        if year >= 1000:
            try:
                found.append(date(year, month, day))
            except ValueError:
                pass
    return list(dict.fromkeys(found))


class RemovedValue:
    """One value that must not be in the released file, in the forms it may take."""

    MONTHS = ("january february march april may june july august september "
              "october november december").split()

    def __init__(self, number: int, raw: str):
        raw = raw.strip()
        self.label = f"value {number} ({raw[0]}***)"
        self.serials: set[int] = set()
        self.words: list[re.Pattern] = []    # names, addresses, e-mails
        self.numbers: list[re.Pattern] = []  # phone, account and ID numbers, dates

        tokens = re.findall(r"[^\W_]+", fold(raw))
        if not tokens:
            raise ValueError(f"line {number} of the removed values has no letters or digits")
        chars = "".join(tokens)
        if sum(c.isdigit() for c in chars) >= 5:
            body = chars.lstrip("0") if chars.isdigit() else chars
            self.numbers.append(self._pattern([body or chars], r"[\W_]{0,3}", "0*"))
        else:
            self.words.append(self._pattern(tokens, "-?"))
            if len(tokens) > 1 and not any(c.isdigit() for c in chars):
                # "Jane Doe" is often stored as "Doe, Jane"
                self.words.append(self._pattern([tokens[-1]] + tokens[:-1], "-?"))
        for day in possible_dates(raw):
            self._add_date(day)

    @staticmethod
    def _pattern(tokens: list[str], inside: str, prefix: str = "") -> re.Pattern:
        body = r"[\W_]{0,3}".join(inside.join(re.escape(c) for c in t) for t in tokens)
        if sum(len(t) for t in tokens) < 7:  # short values only count as whole words
            return re.compile(rf"(?<![^\W_]){prefix}{body}(?![^\W_])")
        return re.compile(prefix + body)

    def _add_date(self, day: date) -> None:
        name = self.MONTHS[day.month - 1]
        d, m, y, gap = day.day, day.month, day.year, r"[\W_]{1,3}"
        month, nth = rf"{name[:3]}(?:{name[3:]})?", rf"0?{d}(?:st|nd|rd|th)?"
        for body in (rf"{y}{gap}0?{m}{gap}0?{d}", rf"0?{d}{gap}0?{m}{gap}{y}", rf"0?{m}{gap}0?{d}{gap}{y}",
                     rf"{nth}{gap}{month}{gap}{y}", rf"{month}{gap}{nth}{gap}{y}"):
            self.numbers.append(re.compile(rf"(?<!\d){body}(?!\d)"))
        serial = (day - date(1899, 12, 30)).days
        self.serials |= {serial, serial - 1462}  # 1900 and 1904 date systems

    def is_in(self, folded: str, words_only: bool = False) -> bool:
        patterns = self.words if words_only else self.words + self.numbers
        return any(p.search(folded) for p in patterns)


def hide_values(text: str, values: list[RemovedValue]) -> str:
    """Keep removed values out of the report itself (sheet names, file names)."""
    folded = fold(text)
    hits = [v for v in values if v.is_in(folded)]
    for value in hits:
        for pattern in value.words + value.numbers:
            folded = pattern.sub("***", folded)
    return folded if hits else text


def search(text: str, values: list[RemovedValue], report: FileReport, where: str,
           words_only: bool = False) -> bool:
    folded = fold(text)
    hits = [v for v in values if v.is_in(folded, words_only)]
    for value in hits:
        report.add(BLOCK, where, f"{value.label} is still readable")
    return bool(hits)


# --- Office files (zip + XML) -----------------------------------------------

def local(name: str) -> str:
    return name.rsplit("}", 1)[-1]


def attr(element, name: str, default: str = "") -> str:
    return next((value for key, value in element.attrib.items() if local(key) == name), default)


def child(element, name: str):
    return next((c for c in element if local(c.tag) == name), None) if element is not None else None


def children(element, name: str) -> list:
    found = child(element, name)
    return list(found) if found is not None else []


def joined(element, *names: str) -> str:
    """Join text that Office splits over several runs."""
    out = []
    for e in element.iter():
        name = local(e.tag)
        if name in names:
            out.append(e.text or "")
        elif name in ("tab", "br", "cr", "p", "tc"):
            out.append(" ")
    return "".join(out)


def parse_xml(data: bytes):
    if b"<!DOCTYPE" in data[:4096]:
        raise NotCheckable("contains a DTD, which Office files never have")
    try:
        return ElementTree.fromstring(data)
    except ElementTree.ParseError as exc:
        raise NotCheckable("is not valid XML") from exc


def unzip(data: bytes) -> dict[str, bytes]:
    if data[:4] == b"\xd0\xcf\x11\xe0":
        raise NotCheckable("password protected or old binary Office format, save an open .docx or .xlsx copy")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > MAX_UNPACKED:
                raise NotCheckable("too large when unpacked")
            return {i.filename: archive.read(i) for i in archive.infolist() if not i.is_dir()}
    except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, EOFError) as exc:
        raise NotCheckable("damaged or encrypted file") from exc


PART_LABELS = [
    (r"word/document\d*\.xml", "document text"),
    (r"word/(header|footer)", "header or footer"),
    (r"word/(footnotes|endnotes)", "footnotes or endnotes"),
    (r"(word|xl)/(comments|threadedComments|persons|people)", "comments"),
    (r"docProps/", "document properties"),
    (r"xl/(pivotCache|pivotTables)", "pivot table cache"),
    (r"xl/externalLinks", "cached copy of a linked workbook"),
    (r".*/charts/", "chart data"),
    (r".*\.rels", "link target"),
]


def part_label(name: str) -> str:
    return next((label for pattern, label in PART_LABELS if re.match(pattern, name)), f"file part {name}")


def search_xml(root, name: str, values: list[RemovedValue], report: FileReport, where: str) -> None:
    """Search every string in an XML part: text, deleted text, field codes and attributes."""
    every_number = "pivotCache" in name
    for e in root.iter():
        tag = local(e.tag)
        if tag in ("p", "si", "is", "text"):
            for names in (("t",), ("t", "delText"), ("instrText",)):
                search(joined(e, *names), values, report, where)
        elif tag == "tr":  # first name and surname in neighbouring table cells
            search(joined(e, "t", "delText"), values, report, where, words_only=True)
        if e.text and e.text.strip():
            search(e.text, values, report, where)
        for value in e.attrib.values():
            if every_number or not value.isdigit():
                search(value, values, report, where)


def check_properties(roots: dict, report: FileReport, prefix: str) -> None:
    labels = {"creator": "author", "lastModifiedBy": "last saved by", "title": "title", "subject": "subject",
              "keywords": "tags", "description": "comments", "category": "category",
              "Company": "company", "Manager": "manager", "property": "custom properties"}
    filled = [labels[local(e.tag)] for name, root in roots.items() if name.startswith("docProps/")
              for e in root if local(e.tag) in labels and "".join(e.itertext()).strip()]
    if filled:
        report.add(REVIEW, prefix + "document properties", "filled in: " + ", ".join(dict.fromkeys(filled)))


def check_word(roots: dict, report: FileReport, prefix: str) -> None:
    counts = Counter()
    for name, root in roots.items():
        if not name.startswith("word/"):
            continue
        for e in root.iter():
            tag = local(e.tag)
            if tag in ("ins", "del", "moveFrom", "moveTo", "comment"):
                counts[tag] += 1
            elif tag == "r" and joined(e, "t").strip():
                style = {local(c.tag): c for c in children(e, "rPr")}
                color = attr(style["color"], "val").upper() if "color" in style else ""
                black = (("highlight" in style and attr(style["highlight"], "val") == "black")
                         or ("shd" in style and attr(style["shd"], "fill") == "000000"))
                if "vanish" in style and attr(style["vanish"], "val", "1") not in ("0", "false", "off"):
                    counts["hidden"] += 1
                if black and color not in WHITE:
                    counts["covered"] += 1
                elif color in WHITE and not black:
                    counts["white"] += 1
    where = prefix + "document text"
    if counts["covered"]:
        report.add(BLOCK, where, f"{counts['covered']} piece(s) of text only covered with black, still in the file")
    changes = sum(counts[t] for t in ("ins", "del", "moveFrom", "moveTo"))
    if changes:
        report.add(REVIEW, where, f"{changes} tracked change(s), deleted text stays in the file until accepted")
    if counts["comment"]:
        report.add(REVIEW, prefix + "comments", f"{counts['comment']} comment(s)")
    if counts["hidden"]:
        report.add(REVIEW, where, f"{counts['hidden']} piece(s) of hidden text")
    if counts["white"]:
        report.add(REVIEW, where, f"{counts['white']} piece(s) of white text")


def column_number(ref: str) -> int:
    number = 0
    for c in ref:
        if c.isalpha():
            number = number * 26 + ord(c.upper()) - 64
    return number


def white_cell_styles(styles) -> set[int]:
    """Cell styles with a white font and no fill."""
    white = set()
    for i, font in enumerate(children(styles, "fonts")):
        color = child(font, "color")
        if color is not None and (attr(color, "rgb").upper() in WHITE or attr(color, "theme") == "0"):
            white.add(i)
    return {i for i, xf in enumerate(children(styles, "cellXfs"))
            if int(attr(xf, "fontId", "0")) in white and attr(xf, "fillId", "0") == "0"}


def cell_text(cell, strings: list[str], used: set[int]) -> str:
    raw, kind = child(cell, "v"), attr(cell, "t")
    text = (raw.text or "") if raw is not None else ""
    if kind == "s" and text.isdigit() and int(text) < len(strings):
        used.add(int(text))
        return strings[int(text)]
    if kind == "inlineStr":
        return joined(cell, "t")
    if kind in ("", "n") and "e" in text.lower() and float(text).is_integer():
        return str(int(float(text)))  # 7.700900123E9
    return text


def check_sheet(root, where: str, strings: list[str], used: set[int], white_styles: set[int],
                values: list[RemovedValue], report: FileReport) -> int:
    """Check one sheet cell by cell. Returns the number of filled cells."""
    hidden_cols = [(int(attr(c, "min")), int(attr(c, "max"))) for c in root.iter()
                   if local(c.tag) == "col" and attr(c, "hidden") in ("1", "true")]
    filled, white, rows_hit, cols_hit = 0, 0, set(), set()
    for row in (e for e in root.iter() if local(e.tag) == "row"):
        texts = []
        for cell in (c for c in row if local(c.tag) == "c"):
            place, formula = f"{where} cell {attr(cell, 'r')}", child(cell, "f")
            text = cell_text(cell, strings, used)
            if formula is not None and formula.text:
                search(formula.text, values, report, place)
            if not text.strip():
                continue
            filled += 1
            if attr(cell, "t") in ("", "n"):
                for value in values:
                    if int(float(text)) in value.serials:
                        report.add(BLOCK, place, f"{value.label} is still there as an Excel date")
            if not search(text, values, report, place):
                texts.append(text)
            if attr(row, "hidden") in ("1", "true"):
                rows_hit.add(attr(row, "r"))
            column = column_number(attr(cell, "r"))
            if any(low <= column <= high for low, high in hidden_cols):
                cols_hit.add(column)
            white += int(attr(cell, "s", "0")) in white_styles
        search(" ".join(texts), values, report, f"{where} row {attr(row, 'r')}", words_only=True)
    for count, what in ((len(rows_hit), "hidden row(s) with data"), (len(cols_hit), "hidden column(s) with data"),
                        (white, "cell(s) with white text")):
        if count:
            report.add(REVIEW, where, f"{count} {what}")
    return filled


def check_pivot_rows(roots: dict, values: list[RemovedValue], report: FileReport, where: str) -> None:
    """Rebuild the source rows a pivot table keeps, to find names split over two columns."""
    for name, records in roots.items():
        number = re.fullmatch(r"xl/pivotCache/pivotCacheRecords(\d+)\.xml", name)
        definition = roots.get(f"xl/pivotCache/pivotCacheDefinition{number.group(1)}.xml") if number else None
        if definition is None:
            continue
        shared = [[attr(v, "v") for v in children(f, "sharedItems")] for f in children(definition, "cacheFields")]
        for record in records:
            row = []
            for items, e in zip(shared, record):
                text = attr(e, "v")
                if local(e.tag) == "x" and text.isdigit() and int(text) < len(items):
                    text = items[int(text)]
                row.append(text)
            search(" ".join(row), values, report, where, words_only=True)


def check_excel(roots: dict, values: list[RemovedValue], report: FileReport, prefix: str) -> set[str]:
    """Returns the names of the parts handled here."""
    workbook = roots.get("xl/workbook.xml")
    if workbook is None:
        raise NotCheckable("no readable workbook inside, save it as .xlsx")
    strings = [joined(si, "t") for si in roots.get("xl/sharedStrings.xml", []) if local(si.tag) == "si"]
    white_styles = white_cell_styles(roots.get("xl/styles.xml"))
    targets = {attr(r, "Id"): attr(r, "Target") for r in roots.get("xl/_rels/workbook.xml.rels", [])}
    used, handled = set(), {"xl/sharedStrings.xml"}

    for sheet in children(workbook, "sheets"):
        path = posixpath.normpath(posixpath.join("/xl", targets.get(attr(sheet, "id"), ""))).lstrip("/")
        root, title, state = roots.get(path), attr(sheet, "name"), attr(sheet, "state", "visible")
        where = f"{prefix}{'hidden ' if state != 'visible' else ''}sheet '{title}'"
        if root is None:
            report.add(NOT_CHECKED, where, "could not be read")
            continue
        handled.add(path)
        filled = check_sheet(root, where, strings, used, white_styles, values, report)
        if state != "visible":
            how = "not listed in Excel's Unhide menu" if state == "veryHidden" else "one click unhides it"
            report.add(REVIEW, where, f"{filled} filled cell(s), {how}")
        # The rest of the sheet: page headers, validation lists, links. The cells are done.
        for e in [e for e in root if local(e.tag) == "sheetData"]:
            root.remove(e)
        search_xml(root, path, values, report, f"{where} (outside the cells)")

    for i, text in enumerate(strings):
        if i not in used:
            search(text, values, report, prefix + "leftover text no cell uses")
    check_pivot_rows(roots, values, report, prefix + "pivot table cache")
    for pattern, what in ((r"xl/comments|xl/threadedComments/", "cell comments"),
                          (r"xl/pivotCache/pivotCacheRecords", "a pivot table carries a copy of its source rows"),
                          (r"xl/externalLinks/externalLink", "cached data from a linked workbook")):
        if any(re.match(pattern, name) for name in roots):
            report.add(REVIEW, prefix + "workbook", what)
    return handled


def check_office(data: bytes, values: list[RemovedValue], report: FileReport, prefix: str = "", depth: int = 0) -> None:
    parts = unzip(data)
    roots, pictures = {}, 0
    for name, content in parts.items():
        kind, base = posixpath.splitext(name)[1].lower(), posixpath.basename(name)
        where = prefix + part_label(name)
        if name.endswith((".xml", ".rels")):
            try:
                roots[name] = parse_xml(content)
            except NotCheckable as exc:
                report.add(NOT_CHECKED, where, str(exc))
        elif kind == ".vml":  # old drawing format, often not valid XML
            search(re.sub(r"<[^>]+>", " ", content.decode("utf-8", "replace")), values, report, where)
        elif name.startswith("docProps/thumbnail"):
            report.add(REVIEW, prefix + "preview picture", "may show the page before it was redacted")
        elif kind in IMAGE_TYPES:
            pictures += 1
        elif kind in OFFICE_TYPES and depth < MAX_EMBED_DEPTH:
            report.add(REVIEW, prefix + "embedded file", f"{hide_values(base, values)} travels with the document")
            try:
                check_office(content, values, report, f"{prefix}{base} > ", depth + 1)
            except NotCheckable as exc:
                report.add(NOT_CHECKED, where, str(exc))
        elif not re.search(r"printerSettings|\.odttf$", name):
            report.add(NOT_CHECKED, where, "this kind of content cannot be read here, open it or remove it")
    if pictures:
        report.add(REVIEW, prefix + "pictures", f"{pictures}, read them by eye (cropped parts stay in the file)")

    check_properties(roots, report, prefix)
    handled = set()
    if any(name.startswith("word/") for name in roots):
        check_word(roots, report, prefix)
    elif any(name.startswith("xl/") for name in roots):
        handled = check_excel(roots, values, report, prefix)
    else:
        raise NotCheckable("neither a Word nor an Excel file")
    for name, root in roots.items():
        if name not in handled and not re.search(r"/theme/|fontTable|\[Content_Types\]", name):
            search_xml(root, name, values, report, prefix + part_label(name))


# --- PDF --------------------------------------------------------------------

def pdf_pages(path: Path, *options: str) -> list[str]:
    tool = shutil.which("pdftotext")
    if not tool:
        raise NotCheckable("pdftotext is not installed (package poppler-utils)")
    try:
        run = subprocess.run([tool, *options, "-enc", "UTF-8", str(path.resolve()), "-"],
                             capture_output=True, timeout=180)
    except subprocess.TimeoutExpired as exc:
        raise NotCheckable("pdftotext took too long") from exc
    if run.returncode != 0:
        raise NotCheckable("pdftotext could not open it (damaged or password protected)")
    return run.stdout.decode("utf-8", "replace").split("\f")[:-1]


def split_pdf(data: bytes) -> tuple[bytes, bytes, list[bytes]]:
    """Unpack a PDF into its objects, its page drawing code and its attachments."""
    objects, drawing, attached, position, budget = [], [], [], 0, MAX_UNPACKED
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        header = data[max(position, match.start() - 1000):match.start()]
        header = header[header.rfind(b" obj") + 1:]
        objects.append(data[position:match.start()])
        position = match.end()
        if re.search(rb"/Subtype\s*/Image|/Length1|/Type1C|/CIDFontType0C|/OpenType", header):
            continue
        content = match.group(1)
        if b"/FlateDecode" in header:
            try:
                content = zlib.decompressobj().decompress(content, budget)
            except zlib.error:
                continue
        budget -= len(content)
        if budget <= 0:
            raise NotCheckable("too large when unpacked")
        if re.search(rb"/Type\s*/EmbeddedFile\b", header):
            attached.append(content)
        elif re.search(rb"/Type\s*/(?:ObjStm|Metadata)\b", header):
            objects.append(content)
        else:
            drawing.append(content)
    objects.append(data[position:])
    return b"\n".join(objects), b"\n".join(drawing), attached


def pdf_strings(source: bytes) -> list[str]:
    raw, source = [], re.sub(rb"\)\s*-?[\d.]+\s*\(", b"", source)  # letters spaced one by one
    for match in re.finditer(rb"\(((?:\\.|[^\\()])*)\)", source, re.S):
        text = re.sub(rb"\\([0-7]{1,3})", lambda m: bytes([int(m.group(1), 8) & 255]), match.group(1))
        raw.append(re.sub(rb"\\(.)", rb"\1", text, flags=re.S))
    for match in re.finditer(rb"<([0-9A-Fa-f\s]{6,})>", source):
        digits = re.sub(rb"\s", b"", match.group(1)).decode()
        raw.append(bytes.fromhex(digits + "0" * (len(digits) % 2)))
    texts = [r.decode("utf-16", "replace") if r[:2] in (b"\xfe\xff", b"\xff\xfe") else r.decode("latin-1") for r in raw]
    for match in re.finditer(rb"<x:xmpmeta.*?</x:xmpmeta>", source, re.S):
        texts.append(re.sub(r"<[^>]+>", " ", match.group(0).decode("utf-8", "replace")))
    return texts


def check_pdf(path: Path, data: bytes, values: list[RemovedValue], report: FileReport) -> None:
    if b"%PDF-" not in data[:1024]:
        raise NotCheckable("not a PDF file")
    pages = pdf_pages(path, "-layout")
    for layout in (pages, pdf_pages(path)):  # as laid out, then in reading order
        for number, text in enumerate(layout, 1):
            search(text, values, report, f"page {number} text")
    empty = [str(n) for n, text in enumerate(pages, 1) if not text.strip()]
    if len(empty) == len(pages):
        report.add(NOT_CHECKED, "all pages", "no text layer (scan or picture), run OCR and read the pages by eye")
    elif empty:
        report.add(REVIEW, "page " + ", ".join(empty), "no text layer (blank, scan or picture), read by eye")

    # pdftotext leaves out notes, form fields, bookmarks, properties and text outside the page.
    objects, drawing, attached = split_pdf(data)
    if re.search(rb"/Encrypt\b", objects):
        report.add(NOT_CHECKED, "notes and properties", "the PDF is encrypted, check a copy saved without encryption")
    for text in pdf_strings(objects):
        search(text, values, report, "notes, form fields, bookmarks or properties")
    visible = fold(" ".join(pages))
    unseen = [v for v in values if not v.is_in(visible)]
    for text in pdf_strings(drawing):
        search(text, unseen, report, "text in the file that no page shows")
    for content in attached:
        search(read_text(content), values, report, "attachments")
    marks = len(re.findall(rb"/Subtype\s*/Redact\b", objects))
    if marks:
        report.add(BLOCK, "pages", f"{marks} redaction mark(s), text under a mark stays until the redaction is applied")
    for pattern, where, what in (
            (rb"/Subtype\s*/(?:Square|Circle|Polygon|Ink|Stamp|FreeText|Text|Highlight|StrikeOut|Line)\b", "pages",
             "note(s) or drawn shape(s) on top of the page, they do not remove what is under them"),
            (rb"/Type\s*/EmbeddedFile\b|/Subtype\s*/FileAttachment\b", "attachments", "attached file(s), check each one"),
            (rb"/(?:Author|Subject|Keywords)\s*(?:\((?!\))|<(?![<>]))", "document properties", "filled in field(s)")):
        count = len(re.findall(pattern, objects))
        if count:
            report.add(REVIEW, where, f"{count} {what}")
    check_pdf_versions(data, values, report)


def check_pdf_versions(data: bytes, values: list[RemovedValue], report: FileReport) -> None:
    """Saving a PDF can append to it, so the version before redaction may still be inside."""
    where, ends = "earlier versions", [m.end() for m in re.finditer(rb"%%EOF", data)]
    if re.search(rb"/Linearized\b", data[:2048]):
        ends = ends[1:]
    if len(ends) < 2:
        return
    report.add(REVIEW, where, f"{len(ends) - 1} earlier saved version(s) still in the file")
    if len(ends) > MAX_PDF_VERSIONS + 1:
        report.add(NOT_CHECKED, where, f"only the last {MAX_PDF_VERSIONS} were searched")
    with tempfile.TemporaryDirectory() as folder:
        older = Path(folder) / "older.pdf"
        for end in ends[-MAX_PDF_VERSIONS - 1:-1]:
            older.write_bytes(data[:end])
            try:
                search(" ".join(pdf_pages(older)), values, report, where)
            except NotCheckable:
                report.add(NOT_CHECKED, where, "one could not be opened")


# --- Running the checks -----------------------------------------------------

def read_text(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def check_file(path: Path, values: list[RemovedValue]) -> FileReport:
    report = FileReport(hide_values(path.name, values))
    search(path.name, values, report, "file name")
    kind = path.suffix.lower()
    try:
        data = path.read_bytes()
        if kind in OFFICE_TYPES:
            check_office(data, values, report)
        elif kind == ".pdf":
            check_pdf(path, data, values, report)
        elif kind in TEXT_TYPES:
            text = read_text(data)
            if kind == ".json":
                text = json.dumps(json.loads(text), ensure_ascii=False, indent=1)
            lines = enumerate(text.splitlines(), 1)
            if not any([search(line, values, report, f"line {number}") for number, line in lines]):
                search(text, values, report, "text")  # a value that runs over two lines
        else:
            raise NotCheckable(f"{kind or 'these'} files are not supported")
    except NotCheckable as exc:
        report.add(NOT_CHECKED, "file", str(exc))
    except (OSError, ValueError, KeyError, RecursionError) as exc:
        report.add(NOT_CHECKED, "file", f"could not be read ({type(exc).__name__})")
    for finding in report.findings:
        finding.where = hide_values(finding.where, values)
    report.findings.sort(key=lambda f: LEVELS.index(f.level))
    return report


def load_values(lines: list[str]) -> list[RemovedValue]:
    values = [RemovedValue(n, line) for n, line in enumerate(lines, 1) if line.strip()]
    if not values:
        raise ValueError("the list of removed values is empty")
    return values


def print_report(reports: list[FileReport], values: list[RemovedValue]) -> int:
    print("=" * 78)
    print(f"REDACTION CHECK  {date.today().isoformat()}  files: {len(reports)}  removed values: {len(values)}")
    print("=" * 78)
    for report in reports:
        print(f"\n[{report.decision}] {report.name}")
        for f in report.findings[:MAX_LINES]:
            print(f"    {f.level:<12}{f.where}: {f.what}")
        if len(report.findings) > MAX_LINES:
            print(f"    and {len(report.findings) - MAX_LINES} more")
        if not report.findings:
            print("    nothing found")
    totals = Counter(r.decision for r in reports)
    print("\n" + "-" * 78)
    print("  ".join(f"{name}: {totals[name]}" for name in ("HOLD", "REVIEW", "PASS")))
    print("HOLD: fix the file and run again. REVIEW: a person clears each line first.")
    print("PASS covers what this tool can read. Still look at every page before release.")
    return 0 if set(totals) == {"PASS"} else 1


# --- Sample data ------------------------------------------------------------

def write_zip(path: Path, parts: dict[str, str]) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    return path


def sample_docx(path: Path, body: str, author: str = "") -> Path:
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    core = ('<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            f'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>{author}</dc:creator></cp:coreProperties>')
    return write_zip(path, {"word/document.xml": f"<w:document {w}><w:body>{body}</w:body></w:document>",
                            "docProps/core.xml": core})


def sample_xlsx(path: Path) -> Path:
    s = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    def sheet(*rows: list) -> str:
        xml = ""
        for y, row in enumerate(rows, 1):
            cells = "".join(
                f'<c r="{chr(65 + x)}{y}"><v>{v}</v></c>' if isinstance(v, int)
                else f'<c r="{chr(65 + x)}{y}" t="inlineStr"><is><t>{v}</t></is></c>' for x, v in enumerate(row))
            xml += f'<row r="{y}">{cells}</row>'
        return f"<worksheet {s}><sheetData>{xml}</sheetData></worksheet>"

    return write_zip(path, {
        "xl/workbook.xml": f'<workbook {s} xmlns:r="{r}"><sheets><sheet name="Summary" sheetId="1" r:id="rId1"/>'
                           '<sheet name="HR download" sheetId="2" state="hidden" r:id="rId2"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                                      'relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
                                      '<Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": sheet(["Team", "Tickets"], ["Support", 4]),
        "xl/worksheets/sheet2.xml": sheet(["Surname", "First name", "Born", "Phone"],
                                          ["Okafor", "Daniel", 31850, 7700900123]),
    })


def sample_pdf(path: Path) -> Path:
    """A black box drawn over a name that is still in the page."""
    page = b"BT /F1 12 Tf 72 720 Td (Call 2290 was taken by Daniel Okafor.) Tj ET 0 g 186 715 90 16 re f"
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
               b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
               b"<</Length %d>>\nstream\n%s\nendstream" % (len(page), page),
               b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, offsets = b"%PDF-1.4\n", []
    for number, content in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, content)
    table = b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += (b"xref\n0 6\n0000000000 65535 f \n%strailer\n<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n"
            % (table, len(out)))
    path.write_bytes(out)
    return path


def run_sample() -> None:
    """Meridian Analytics Ltd, access request DSAR-2026-0214: a colleague's details were meant to be removed."""
    values = load_values(["Daniel Okafor", "07700 900123", "1987-03-14", "QQ 12 34 56 C"])
    black = '<w:rPr><w:highlight w:val="black"/></w:rPr>'
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        files = [
            sample_docx(folder / "support-tickets.docx",
                        "<w:p><w:r><w:t>Ticket 4471, handled by </w:t></w:r>"
                        f"<w:r>{black}<w:t>Daniel Oka</w:t></w:r><w:r>{black}<w:t>for</w:t></w:r></w:p>"
                        '<w:p><w:del w:id="1" w:author="Reviewer"><w:r><w:delText>NI number QQ123456C</w:delText>'
                        "</w:r></w:del></w:p>", "Sarah Lindqvist"),
            sample_xlsx(folder / "data-extract.xlsx"),
            sample_pdf(folder / "call-note.pdf"),
            sample_docx(folder / "cover-letter.docx",
                        "<w:p><w:r><w:t>Ticket 4471, handled by [third party, Art. 15(4)]</w:t></w:r></w:p>"),
        ]
        print_report([check_file(f, values) for f in files], values)


def main() -> int:
    if len(sys.argv) == 1:
        run_sample()
        return 0
    parser = argparse.ArgumentParser(description="Check redacted files before release.")
    parser.add_argument("--removed", required=True, type=Path, help="text file with one removed value per line")
    parser.add_argument("files", nargs="+", type=Path, help="the final files, exactly as they will be sent")
    args = parser.parse_args()
    try:
        values = load_values(read_text(args.removed.read_bytes()).splitlines())
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return print_report([check_file(f, values) for f in args.files], values)


if __name__ == "__main__":
    sys.exit(main())
