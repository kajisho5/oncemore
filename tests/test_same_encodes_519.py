"""1.6.34 and 1.6.35 changed how the menus of a Blu-ray are made, which are made anew at each build, and nothing of what the
cache keeps: what 1.6.33 encoded is used again after the update (DECISIONS §519, §532)."""
import unittest
from unittest import mock

from oncemore import build


class TestSameEncodes(unittest.TestCase):
    def test_what_1_6_33_encoded_is_used_again(self):
        """(When what is encoded changes: take this test and the entry of SAME_ENCODES away.)"""
        signature = getattr(build._code_signature, "__wrapped__", build._code_signature)
        self.assertEqual(signature(), "902373393aaf704a")
        with mock.patch.dict(build.SAME_ENCODES, clear=True):
            self.assertNotEqual(signature(), "902373393aaf704a")


if __name__ == "__main__":
    unittest.main()
