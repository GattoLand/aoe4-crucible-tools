import gzip
import unittest
import zlib

from src.analysis import (
    amount_candidates,
    checksum_candidates,
    compare_bytes,
    decompressed_streams,
    protobuf_probe,
    read_varint,
    text_format,
    uleb128,
)


class AnalysisTests(unittest.TestCase):
    def test_value_matches_require_both_states(self):
        old = b"tag" + (20000).to_bytes(4, "little") + b"---" + uleb128(20000)
        new = b"tag" + (19800).to_bytes(4, "little") + b"---" + uleb128(19800)
        third = b"tag" + (21000).to_bytes(4, "little") + b"-------"
        first = amount_candidates(old, new, 20000, 19800)
        second = amount_candidates(new, third, 19800, 21000)
        self.assertIn(("u32-le", 3), first & second)
        self.assertIn(("uleb128", 10), first)
        self.assertNotIn(("uleb128", 10), first & second)
        self.assertNotIn(("u32-be", 3), first)

    def test_big_endian_and_varint_width_change(self):
        old = (300).to_bytes(2, "big") + b"_" + uleb128(130)
        new = (900).to_bytes(2, "big") + b"_" + uleb128(127)
        self.assertIn(("u16-be", 0), amount_candidates(old, new, 300, 900))
        self.assertIn(("uleb128", 3), amount_candidates(old, new, 130, 127))

    def test_wire_probe_and_invalid_varint(self):
        self.assertEqual(protobuf_probe(b"\x08\xac\x02\x12\x02ok"), (2, 7, None))
        self.assertEqual(protobuf_probe(b"\x12\x03a")[:2], (0, 0))
        self.assertIsNotNone(protobuf_probe(b"\x12\x03a")[2])
        self.assertEqual(read_varint(uleb128(2**64 - 1), 0), (2**64 - 1, 10))
        with self.assertRaises(ValueError):
            read_varint(b"\xff" * 9 + b"\x02", 0)

    def test_diff_tracks_length_and_equal_blocks(self):
        a = b"x" * 16 + b"abcd"
        b = b"x" * 16 + b"abXdmore"
        diff = compare_bytes(a, b)
        self.assertEqual(diff["ranges"], [(18, 19), (20, 24)])
        self.assertEqual(diff["same_bytes"], 19)
        self.assertEqual(diff["same_blocks"], 1)

    def test_stream_probe_at_offset_and_truncated_stream(self):
        plain = b"sample structure\n" * 20
        encoded = gzip.compress(plain)
        found = decompressed_streams(b"prefix" + encoded)
        self.assertTrue(any(s.codec == "gzip/zlib" and s.offset == 6 and s.data == plain for s in found))
        self.assertFalse(any(s.codec == "gzip/zlib" for s in decompressed_streams(encoded[:-1])))

    def test_known_crc_and_text(self):
        data = b'{"balance": 195}'
        crc = zlib.crc32(data).to_bytes(4, "little")
        self.assertIn("trailing CRC32 (little-endian)", checksum_candidates(data + crc))
        self.assertEqual(text_format(data), "JSON")
        self.assertIsNone(text_format(b"\xff\x00\xff"))
