"""Bounded text preview for a file the reader explicitly selected. No archive extraction."""
from __future__ import annotations

import hashlib
from html.parser import HTMLParser
from io import BytesIO
import posixpath
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

MAX_FILE = 16 * 1024 * 1024
_MAX_TEXT = 4 * 1024 * 1024
_PAGE = 1600
PAGES = 12


def _xml(raw):
    if b"\x00" in raw or b"<!ENTITY" in raw.upper() or b"<!DOCTYPE" in raw.upper():
        raise ValueError("Unsupported XML declaration.")
    return ET.fromstring(raw)


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"head", "script", "style", "svg", "noscript"}:
            self.skip += 1
        if tag in {"p", "br", "li", "div", "h1", "h2", "h3"}:
            self.lines.append("\n")

    def handle_endtag(self, tag):
        if tag in {"head", "script", "style", "svg", "noscript"} and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.lines.append(data)


def _html(text):
    reader = _Text()
    reader.feed(text)
    reader.close()
    return "".join(reader.lines)


def _package(raw, extension):
    with ZipFile(BytesIO(raw)) as archive:
        if len(archive.infolist()) > 4096:
            raise ValueError("Too many archive members.")
        remaining = _MAX_TEXT
        seen = set()

        def read(name):
            nonlocal remaining
            info = archive.getinfo(name)
            if (info.compress_type not in (ZIP_DEFLATED, ZIP_STORED)
                    or info.flag_bits & 1 or info.file_size > remaining
                    or name in seen):
                raise ValueError("Unsupported archive member.")
            seen.add(name)
            remaining -= info.file_size
            return archive.read(info)

        if extension == "docx":
            document = _xml(read("word/document.xml"))
            paragraphs = ("".join(node.text or "" for node in p.iterfind(".//{*}t"))
                          for p in document.iterfind(".//{*}p"))
            return "", "", "\n".join(paragraphs)
        if "META-INF/encryption.xml" in archive.namelist():
            raise ValueError("Encrypted or obfuscated EPUB.")
        root = _xml(read("META-INF/container.xml")).find(".//{*}rootfile")
        if root is None:
            raise ValueError("Missing package.")
        path = root.attrib["full-path"]
        package = _xml(read(path))
        names = {node.attrib["id"]: node.attrib["href"]
                 for node in package.findall("./{*}manifest/{*}item")
                 if node.get("media-type") in {"application/xhtml+xml", "text/html"}}
        chapters = []
        for ref in package.findall("./{*}spine/{*}itemref"):
            if ref.get("linear") == "no":
                continue
            href = unquote(names[ref.attrib["idref"]].split("#")[0])
            name = posixpath.normpath(posixpath.join(posixpath.dirname(path), href))
            chapters.append(_html(read(name).decode("utf-8-sig")))
        return (package.findtext("./{*}metadata/{*}title", ""),
                package.findtext("./{*}metadata/{*}creator", ""), "\n".join(chapters))


def _palm_record(data):
    out = bytearray()
    cursor = 0
    while cursor < len(data):
        code = data[cursor]
        cursor += 1
        if 1 <= code <= 8:
            if cursor + code > len(data):
                raise ValueError("Incomplete literal.")
            out.extend(data[cursor:cursor + code])
            cursor += code
        elif code <= 127:
            out.append(code)
        elif code >= 192:
            out.extend((32, code ^ 128))
        else:
            pair = ((code & 63) << 8) | data[cursor]
            cursor += 1
            distance = pair >> 3
            if not 0 < distance <= len(out):
                raise ValueError("Invalid text offset.")
            for _ in range((pair & 7) + 3):
                out.append(out[-distance])
        if len(out) > 65536:
            raise ValueError("Excessive record length.")
    return out


def _mobi(raw):
    """Legacy unencrypted MOBI with raw or PalmDOC records. No KF8 or HUFF/CDIC."""
    def number(data, offset, length=4):
        if offset + length > len(data):
            raise ValueError("Truncated header.")
        return int.from_bytes(data[offset:offset + length], "big")

    count = number(raw, 76, 2)
    if raw[60:68] != b"BOOKMOBI" or not 2 <= count <= 4096:
        raise ValueError("Missing MOBI header.")
    offsets = [number(raw, 78 + i * 8) for i in range(count)] + [len(raw)]
    if offsets[0] < 78 + count * 8 or any(
            a >= b for a, b in zip(offsets, offsets[1:], strict=False)):
        raise ValueError("Invalid record table.")
    header = raw[offsets[0]:offsets[1]]
    compression = number(header, 0, 2)
    size = number(header, 4)
    records = number(header, 8, 2)
    if (header[16:20] != b"MOBI" or compression not in (1, 2) or number(header, 12, 2)
            or number(header, 36) >= 8 or not 0 < records < count or not 0 < size <= _MAX_TEXT
            or (number(header, 20) >= 228 and number(header, 242, 2))):
        raise ValueError("Unsupported MOBI variant.")
    codec = {65001: "utf-8", 1252: "cp1252"}[number(header, 28)]
    start, length = number(header, 84), number(header, 88)
    title = header[start:start + length].decode(codec) if start and 0 < length <= 512 else ""
    text = bytearray()
    for i in range(1, records + 1):
        block = raw[offsets[i]:offsets[i + 1]]
        text.extend(_palm_record(block) if compression == 2 else block)
        if len(text) > _MAX_TEXT:
            raise ValueError("Text limit.")
    if len(text) < size:
        raise ValueError("Incomplete text.")
    return title, "", _html(text[:size].decode(codec))


def extract_book(raw, extension):
    if not raw or len(raw) > MAX_FILE or extension not in {"epub", "mobi", "docx", "txt"}:
        raise ValueError("Unsupported file.")
    if extension == "txt":
        title, author, text = "", "", raw.decode("utf-8-sig")
    elif extension == "mobi":
        title, author, text = _mobi(raw)
    else:
        title, author, text = _package(raw, extension)
    if len(text) > _MAX_TEXT or "\x00" in text:
        raise ValueError("Invalid text.")
    text = "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip())
    pages = []
    pos = 0
    while pos < len(text):
        end = min(len(text), pos + _PAGE)
        if end < len(text):
            split = max(text.rfind(sep, pos + _PAGE // 2, end) for sep in (" ", "\n"))
            if split >= 0:
                end = split + 1
        pages.append(text[pos:end].strip())
        pos = end
    if not pages:
        raise ValueError("No readable passage.")
    return {"title": " ".join(title.split())[:120], "author": " ".join(author.split())[:100],
            "edition": hashlib.sha256(raw).hexdigest(), "total": len(pages), "passages": pages}


def preview(raw, extension, offset=0):
    book = extract_book(raw, extension)
    if not 0 <= offset < book["total"]:
        raise ValueError("No readable passage.")
    return {**book, "offset": offset, "passages": book["passages"][offset:offset + PAGES]}
