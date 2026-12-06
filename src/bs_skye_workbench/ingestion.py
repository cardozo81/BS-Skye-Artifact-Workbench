"""Ingestão estática ZIP/XML, sem extração no filesystem ou execução de conteúdo."""
from dataclasses import dataclass
import hashlib
import ntpath
from pathlib import PurePosixPath
import stat
import struct
from typing import BinaryIO, Callable
import unicodedata
from xml.parsers import expat
import zipfile
import zlib

from .config import IngestLimits


class IngestError(ValueError):
    """Código sanitizado; não carregar nomes ou conteúdo de arquivos."""


@dataclass(frozen=True, slots=True)
class XmlEvent:
    member: str
    kind: str
    name: str = ""
    attributes: tuple[tuple[str, str], ...] = ()
    text: str = ""


@dataclass(frozen=True, slots=True)
class ArchiveResult:
    sha256: str
    size_bytes: int
    expanded_bytes: int
    xml_members: int


class BatchBudget:
    def __init__(self, limits: IngestLimits):
        self.limits = limits
        self.files = self.input_bytes = self.expanded_bytes = 0

    def claim(self, size: int):
        self.files += 1
        self.input_bytes += size
        if self.files > self.limits.max_files or self.input_bytes > self.limits.max_batch_bytes:
            raise IngestError("BATCH_LIMIT")

    def expand(self, size: int):
        self.expanded_bytes += size
        if self.expanded_bytes > self.limits.max_batch_expanded_bytes:
            raise IngestError("BATCH_EXPANSION_LIMIT")


def _directory_preflight(stream: BinaryIO, size: int, limits: IngestLimits):
    # Standard EOCD; reject ZIP64, split archives, trailing payload and oversized central directory.
    tail_size = min(size, 65557)
    stream.seek(size - tail_size)
    tail = stream.read(tail_size)
    pos = tail.rfind(b"PK\x05\x06")
    if pos < 0 or pos + 22 > len(tail):
        raise IngestError("ZIP_DIRECTORY")
    _, disk, directory_disk, entries_disk, entries, length, offset, comment = struct.unpack_from("<4s4H2LH", tail, pos)
    if (disk or directory_disk or entries_disk != entries or entries == 65535
            or length == 0xffffffff or offset == 0xffffffff or pos + 22 + comment != len(tail)
            or offset + length != size - tail_size + pos):
        raise IngestError("ZIP_UNSUPPORTED")
    if not 1 <= entries <= limits.max_members or length > limits.max_directory_bytes:
        raise IngestError("ZIP_MEMBER_LIMIT")
    stream.seek(0)
    if stream.read(4) != b"PK\x03\x04":
        raise IngestError("ZIP_SIGNATURE")
    return entries, offset


def _member_key(info: zipfile.ZipInfo):
    name = info.orig_filename
    # isreserved() removes a drive prefix before testing components.
    # ZIP member names must not contain any drive/ADS colon or backslash.
    if (not name or "\x00" in name or "\\" in name or ":" in name or name.startswith("/")
            or any(ord(c) < 32 for c in name)):
        raise IngestError("ZIP_PATH")
    # Alternate Unicode path fields can override the effective filename after
    # ZipInfo preserves orig_filename. Use exactly one authoritative name.
    if info.filename != name:
        raise IngestError("ZIP_PATH_ALIAS")
    extra = info.extra
    while extra:
        if len(extra) < 4:
            raise IngestError("ZIP_EXTRA_FIELD")
        field, length = struct.unpack_from("<HH", extra)
        if length > len(extra) - 4:
            raise IngestError("ZIP_EXTRA_FIELD")
        if field in (0x0001, 0x7075):
            raise IngestError("ZIP_PATH_ALIAS" if field == 0x7075 else "ZIP_UNSUPPORTED")
        extra = extra[4 + length:]
    parts = name.removesuffix("/").split("/")
    if any(not p or p in (".", "..") or ntpath.isreserved(p) for p in parts):
        raise IngestError("ZIP_PATH")
    mode = (info.external_attr >> 16) & 0xffff
    if stat.S_IFMT(mode) not in (0, stat.S_IFDIR if info.is_dir() else stat.S_IFREG):
        raise IngestError("ZIP_LINK_OR_SPECIAL")
    if info.external_attr & 0x400:  # DOS reparse attribute
        raise IngestError("ZIP_LINK_OR_SPECIAL")
    return "/".join(unicodedata.normalize("NFC", p).casefold() for p in parts)


def _xml_parser(member: str, emit, limits: IngestLimits):
    parser = expat.ParserCreate(namespace_separator="}")
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    depth = nodes = 0
    history_document = False
    observed_index = 0

    def observe():
        # Expat can report -1 while a partial token is deferred. Never treat
        # that sentinel as a return to byte zero of the entire document.
        nonlocal observed_index
        index=parser.CurrentByteIndex
        if index > observed_index:
            observed_index = index

    def token_limit():
        return limits.max_history_token_bytes if history_document else limits.max_token_bytes

    def check_pending(count):
        observe()
        # History exports contain large attributes. Reparse deferral can wait
        # for additional input after the last observed parser position.
        # Keep a distinct bounded pending window, not an unlimited exception.
        pending_limit=(2*token_limit() if history_document else token_limit())+limits.chunk_bytes
        if count-observed_index>pending_limit:
            raise IngestError("XML_PENDING_TOKEN_LIMIT")

    def reject(*_):
        raise IngestError("XML_DTD_OR_ENTITY")

    def declaration(version, encoding, standalone):
        observe()
        if encoding and encoding.lower().replace("_", "-") not in ("utf-8", "utf8", "utf-16", "utf-16le", "utf-16be"):
            raise IngestError("XML_ENCODING")

    def start(name, attrs):
        nonlocal depth, nodes, history_document
        observe()
        if depth == 0:
            # Only an unqualified History document, never Product/Definition
            # or a nested History element, gets the historical token budget.
            history_document=name=="History"
        depth += 1
        nodes += 1
        if depth > limits.max_depth or nodes > limits.max_nodes or len(attrs) > limits.max_attributes:
            raise IngestError("XML_STRUCTURE_LIMIT")
        size = len(name)
        if attrs:
            size += sum(len(k) + len(v) for k, v in attrs.items())
        if size > token_limit():
            raise IngestError("XML_TOKEN_LIMIT")
        emit(member, "start", name, attrs, "", size)

    def end(name):
        nonlocal depth
        observe()
        emit(member, "end", name)
        depth -= 1

    def chars(value):
        observe()
        if len(value) > token_limit():
            raise IngestError("XML_TOKEN_LIMIT")
        emit(member, "text", text=value)

    def namespace(prefix, uri):
        observe()
        if len(prefix or "") + len(uri or "") > token_limit():
            raise IngestError("XML_TOKEN_LIMIT")
        emit(member, "namespace", prefix or "", text=uri or "")

    def ignored(*parts):
        observe()
        if sum(map(len,parts))>token_limit():
            raise IngestError("XML_TOKEN_LIMIT")

    parser.CommentHandler=ignored
    parser.ProcessingInstructionHandler=ignored
    parser.StartCdataSectionHandler=ignored
    parser.EndCdataSectionHandler=ignored
    parser.EndNamespaceDeclHandler=lambda prefix:observe()
    parser.XmlDeclHandler = declaration
    parser.StartDoctypeDeclHandler = reject
    parser.EntityDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    parser.SkippedEntityHandler = reject
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = chars
    parser.StartNamespaceDeclHandler = namespace
    return parser,check_pending


def _member_chunks(stream, archive, info, boundary, limits, check_cancel):
    # Independently decode the raw stream: ZipExtFile may stop at a forged declared size.
    with archive.open(info, "r"):
        pass
    stream.seek(info.header_offset)
    raw = stream.read(30)
    if len(raw) != 30:
        raise IngestError("ZIP_LOCAL_HEADER")
    sig, version, flags, method, _, _, crc, packed, unpacked, name_len, extra_len = struct.unpack("<4s5H3L2H",raw)
    if (sig != b"PK\x03\x04" or flags != info.flag_bits or method != info.compress_type
            or flags & ~0x080e or packed == 0xffffffff or unpacked == 0xffffffff):
        raise IngestError("ZIP_LOCAL_HEADER")
    start = info.header_offset + 30 + name_len + extra_len
    end = start + info.compress_size
    if end > boundary:
        raise IngestError("ZIP_OVERLAP")
    if flags & 8:
        stream.seek(end)
        descriptor = stream.read(boundary-end) if boundary-end in (12,16) else b""
        if len(descriptor)==16 and descriptor[:4]==b"PK\x07\x08":
            descriptor=descriptor[4:]
        if len(descriptor)!=12 or struct.unpack("<3L",descriptor)!=(info.CRC,info.compress_size,info.file_size):
            raise IngestError("ZIP_DESCRIPTOR")
    elif end!=boundary or (crc,packed,unpacked)!=(info.CRC,info.compress_size,info.file_size):
        raise IngestError("ZIP_LOCAL_HEADER")
    stream.seek(start)
    remaining=info.compress_size
    decoder=zlib.decompressobj(-15) if method==zipfile.ZIP_DEFLATED else None
    while remaining:
        check_cancel()
        data=stream.read(min(remaining,limits.chunk_bytes))
        if not data:
            raise IngestError("ZIP_MEMBER_SIZE")
        remaining-=len(data)
        if decoder is None:
            yield data
        else:
            while data:
                check_cancel()
                out=decoder.decompress(data,limits.chunk_bytes)
                if decoder.unused_data:
                    raise IngestError("ZIP_DEFLATE_TRAILING")
                data=decoder.unconsumed_tail
                if out:
                    yield out
    if decoder is not None:
        while True:
            check_cancel()
            out=decoder.decompress(b"",limits.chunk_bytes)
            if not out:
                break
            yield out
        if not decoder.eof or decoder.unused_data:
            raise IngestError("ZIP_DEFLATE_INVALID")


def inspect_archive(stream: BinaryIO, emit: Callable[[XmlEvent], None], *, budget: BatchBudget, check_cancel=lambda: None) -> ArchiveResult:
    """A posse do stream permanece no transporte; o consumidor deve tratar eventos como provisórios até o retorno."""
    def event(member, kind, name="", attrs=None, text="", size=0):
        emit(XmlEvent(member, kind, name, tuple(attrs.items()) if attrs else (), text))
    return stream_archive(stream, event, budget=budget, check_cancel=check_cancel)


def stream_archive(stream: BinaryIO, emit, *, budget: BatchBudget, check_cancel) -> ArchiveResult:
    """Emit validated fields synchronously. Attribute mappings are borrowed only during start."""
    limits = budget.limits
    stream.seek(0, 2)
    size = stream.tell()
    budget.claim(size)
    if not 0 < size <= limits.max_archive_bytes:
        raise IngestError("ARCHIVE_SIZE")
    expected, directory_offset = _directory_preflight(stream, size, limits)
    stream.seek(0)
    digest = hashlib.sha256()
    read = 0
    while chunk := stream.read(limits.chunk_bytes):
        check_cancel()
        read += len(chunk)
        if read > size:
            raise IngestError("SOURCE_CHANGED")
        digest.update(chunk)
    if read != size:
        raise IngestError("SOURCE_CHANGED")
    stream.seek(0)
    total = xml_count = 0
    try:
        with zipfile.ZipFile(stream) as archive:
            infos = archive.infolist()
            if len(infos) != expected:
                raise IngestError("ZIP_DIRECTORY")
            keys = {}
            declared = 0
            for info in infos:
                key = _member_key(info)
                if key in keys or info.flag_bits & 1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise IngestError("ZIP_MEMBER_UNSUPPORTED")
                keys[key] = info.is_dir()
                if info.is_dir() and info.file_size:
                    raise IngestError("ZIP_DIRECTORY")
                if info.file_size > limits.max_member_bytes or info.file_size > max(1, info.compress_size) * limits.max_ratio:
                    raise IngestError("ZIP_EXPANSION_LIMIT")
                declared += info.file_size
                if declared > limits.max_expanded_bytes:
                    raise IngestError("ZIP_EXPANSION_LIMIT")
            for key in keys:
                parts = key.split("/")
                if any(keys.get("/".join(parts[:n])) is False for n in range(1, len(parts))):
                    raise IngestError("ZIP_PATH_COLLISION")
            offsets=sorted(info.header_offset for info in infos)
            if offsets[0]!=0 or len(set(offsets))!=len(offsets) or offsets[-1]>=directory_offset:
                raise IngestError("ZIP_OVERLAP")
            boundaries=dict(zip(offsets,offsets[1:]+[directory_offset]))
            for info in infos:
                is_xml = not info.is_dir() and PurePosixPath(info.filename).suffix.lower() in (".xml",".log")
                parser,check_pending = _xml_parser(info.filename, emit, limits) if is_xml else (None,None)
                count = checksum = 0
                for chunk in _member_chunks(stream,archive,info,boundaries[info.header_offset],limits,check_cancel):
                    check_cancel()
                    count += len(chunk)
                    total += len(chunk)
                    budget.expand(len(chunk))
                    if count > limits.max_member_bytes or total > limits.max_expanded_bytes or count > info.file_size:
                        raise IngestError("ZIP_EXPANSION_LIMIT")
                    checksum=zlib.crc32(chunk,checksum)
                    if parser:
                        parser.Parse(chunk,False)
                        check_pending(count)
                if count != info.file_size or checksum != info.CRC:
                    raise IngestError("ZIP_MEMBER_INTEGRITY")
                if parser:
                    parser.Parse(b"",True)
                    xml_count += 1
                    emit(info.filename, "document_end")
    except (zipfile.BadZipFile, EOFError, NotImplementedError, expat.ExpatError, zlib.error, UnicodeError, LookupError) as exc:
        raise IngestError("ZIP_OR_XML_INVALID") from None
    if not xml_count:
        raise IngestError("XML_MISSING")
    return ArchiveResult(digest.hexdigest(), size, total, xml_count)
