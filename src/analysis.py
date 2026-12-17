"""Read-only format probes and differential analysis."""

import bz2
from collections import Counter
from dataclasses import dataclass
from itertools import zip_longest
import json
import lzma
from math import log2
import re
import zlib


SIGNATURES = {
    "Relic Chunky": b"Relic Chunky",
    "Relic SGA": b"_ARCHIVE",
    "Lua bytecode": b"\x1bLua",
    "gzip": b"\x1f\x8b\x08",
    "bzip2": b"BZh",
    "XZ": b"\xfd7zXZ\x00",
    "ZIP": b"PK\x03\x04",
    "Zstandard": b"\x28\xb5\x2f\xfd",
    "LZ4 frame": b"\x04\x22\x4d\x18",
}
MAX_PROBE_OUTPUT = 1 << 20
MAX_VALUE = (1 << 64) - 1


def entropy(data):
    if not data:
        return 0.0
    probabilities = (count / len(data) for count in Counter(data).values())
    return -sum(chance * log2(chance) for chance in probabilities)


def blocks(data, width=16):
    for offset in range(0, len(data) - width + 1, width):
        yield data[offset:offset + width]


def text_format(data):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    if not text or any(not (char.isprintable() or char in "\r\n\t") for char in text):
        return None
    head = text.lstrip()
    if head.startswith("LuaDataStore"):
        return "LuaDataStore text"
    if head.startswith(("{", "[")):
        try:
            json.loads(head)
        except (ValueError, RecursionError):
            pass
        else:
            return "JSON"
    if re.match(r"<(?:\?xml(?:\s|\?>)|[A-Za-z_][\w:.-]*(?:\s|/?>))", head):
        return "XML-like text"
    return "UTF-8 text"


def signatures(data):
    known = [(label, data.find(magic)) for label, magic in SIGNATURES.items()]
    if data[13:29] == b"\x0c\x00\x00\x00LuaDataStore":
        known.append(("Length-prefixed LuaDataStore marker", 17))
    return [(label, offset) for label, offset in known if offset >= 0]


@dataclass(frozen=True)
class Stream:
    codec: str
    offset: int
    data: bytes
    trailing: int


def decompressed_streams(data):
    """Look for complete streams in the first 256 bytes of a potential wrapper."""
    codecs = {
        "gzip/zlib": lambda: zlib.decompressobj(47),
        "raw deflate": lambda: zlib.decompressobj(-15),
        "LZMA/XZ": lambda: lzma.LZMADecompressor(memlimit=64 << 20),
        "bzip2": bz2.BZ2Decompressor,
    }
    found = []
    for offset in range(min(len(data), 256)):
        for name, factory in codecs.items():
            try:
                decoder = factory()
                plain = decoder.decompress(data[offset:], MAX_PROBE_OUTPUT)
            except (EOFError, ValueError, zlib.error, lzma.LZMAError, OSError):
                continue
            if not decoder.eof or not plain:
                continue
            trailing = len(decoder.unused_data)
            # Raw deflate may accept short runs of random bytes by chance.
            if name == "raw deflate" and trailing > 32 and len(plain) < 32:
                continue
            found.append(Stream(name, offset, plain, trailing))
    return found


def read_varint(data, offset):
    value = 0
    for index in range(10):
        if offset + index >= len(data):
            raise ValueError("truncated varint")
        byte = data[offset + index]
        value |= (byte & 127) << (7 * index)
        if byte < 128:
            if value > MAX_VALUE:
                raise ValueError("varint exceeds 64 bits")
            return value, offset + index + 1
    raise ValueError("unterminated varint")


def protobuf_probe(data):
    """Quick wire scan for unframed Protobuf using wire types 0, 1, 2 and 5."""
    fields = 0
    offset = 0
    while offset < len(data):
        start = offset
        try:
            key, offset = read_varint(data, offset)
            field, wire = divmod(key, 8)
            if not 1 <= field < (1 << 29):
                raise ValueError(f"field number out of range ({field})")
            if wire == 0:
                _, offset = read_varint(data, offset)
            elif wire == 1:
                offset += 8
            elif wire == 2:
                length, offset = read_varint(data, offset)
                offset += length
            elif wire == 5:
                offset += 4
            else:
                raise ValueError(f"unsupported wire type ({wire})")
            if offset > len(data):
                raise ValueError("field extends beyond end of file")
        except ValueError as error:
            return fields, start, str(error)
        fields += 1
    return fields, offset, None


def checksum_candidates(data):
    candidates = []
    if len(data) < 8:
        return candidates
    for location, field, payload in (
        ("leading", data[:4], data[4:]),
        ("trailing", data[-4:], data[:-4]),
    ):
        for name, calculation in (("CRC32", zlib.crc32), ("Adler-32", zlib.adler32)):
            for order in ("little", "big"):
                if calculation(payload) == int.from_bytes(field, order):
                    candidates.append(f"{location} {name} ({order}-endian)")
    return candidates


def uleb128(value):
    encoded = bytearray()
    while value >= 128:
        encoded.append((value & 127) | 128)
        value >>= 7
    encoded.append(value)
    return bytes(encoded)


def value_encodings(value):
    results = {"uleb128": uleb128(value)}
    if value <= MAX_VALUE // 2:
        results["zigzag-varint"] = uleb128(value * 2)
    for width in (1, 2, 4, 8):
        if value < 1 << (width * 8):
            results[f"u{width * 8}-le"] = value.to_bytes(width, "little")
            if width > 1:
                results[f"u{width * 8}-be"] = value.to_bytes(width, "big")
    return results


def amount_candidates(old, new, old_value, new_value):
    old_values = value_encodings(old_value)
    new_values = value_encodings(new_value)
    matches = set()
    for encoding in old_values.keys() & new_values.keys():
        before = old_values[encoding]
        after = new_values[encoding]
        offset = old.find(before)
        while offset >= 0:
            if new.startswith(after, offset):
                matches.add((encoding, offset))
            offset = old.find(before, offset + 1)
    return matches


def changed_ranges(old, new):
    start = None
    for offset, (a, b) in enumerate(zip_longest(old, new)):
        if a != b and start is None:
            start = offset
        elif a == b and start is not None:
            yield start, offset
            start = None
    if start is not None:
        yield start, max(len(old), len(new))


def compare_bytes(old, new):
    ranges = list(changed_ranges(old, new))
    overlap = min(len(old), len(new))
    return {
        "same_bytes": sum(a == b for a, b in zip(old, new)),
        "overlap": overlap,
        "same_blocks": sum(a == b for a, b in zip(blocks(old), blocks(new))),
        "block_overlap": overlap // 16,
        "ranges": ranges,
    }
