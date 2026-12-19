"""The Rust port hashes with udfkit's SHA-256, in 1 MB pieces (DECISIONS §427)."""

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "rust", "src")


def read(*parts):
    with open(os.path.join(SRC, *parts), encoding="utf-8") as f:
        return f.read()


class RustSha256(unittest.TestCase):
    def test_the_hash_is_udfkits(self):
        text = read("sha256.rs")
        self.assertIn("udfkit::sha256::Sha256", text)
        self.assertNotIn("0x428a2f98", text)           # (no second copy of the rounds)

    def test_files_are_hashed_in_pieces(self):
        text = read("sha256.rs")
        self.assertRegex(text, r"pub const PIECE: usize = 1 << 20;")
        self.assertIn("pub fn file_hex", text)
        self.assertIn("pub fn file_size_hex", text)

    def test_no_whole_file_is_read_to_be_hashed(self):
        # a file read whole and then hashed: `fs::read(...)` handed straight
        # to `update`, or a file_digest / sha256_file that reads it whole
        found = []
        for dirpath, _, names in os.walk(SRC):
            for n in names:
                if not n.endswith(".rs"):
                    continue
                path = os.path.join(dirpath, n)
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                rel = os.path.relpath(path, SRC)
                if re.search(r"\.update\(&(?:std::)?fs::read\(", text):
                    found.append(f"{rel}: update(&fs::read(..))")
                for m in re.finditer(r"fn (?:file_digest|sha256_file)\b[^{]*\{(.*?)\n\}", text, re.S):
                    if "fs::read(" in m.group(1):
                        found.append(f"{rel}: {m.group(0).split('(')[0]} reads the file whole")
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
