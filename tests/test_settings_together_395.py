"""Two settings saved at the same moment both stay (DECISIONS §395).

The app's Preferences send each change as its own request, and the server
answers requests on threads: two changes close together used to read the
file, each change its own key and write it back, so one was lost."""

import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from oncemore import settings


class TestTogether(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-settings-together-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        p = mock.patch.dict(os.environ, {"ONCEMORE_CONFIG": self.dir})
        p.start()
        self.addCleanup(p.stop)
        self.assertEqual(settings.config_dir(), self.dir)

    def slow(self, real):
        def load(*a, **k):
            data = real(*a, **k)
            time.sleep(0.2)          # (the other change reads the file now)
            return data
        return load

    def test_two_settings_at_once(self):
        with mock.patch.object(settings, "load", self.slow(settings.load)):
            ts = [threading.Thread(target=settings.set_encoder_threads, args=(2,)),
                  threading.Thread(target=settings.set_low_priority, args=(True,))]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
        self.assertEqual(settings.encoder_threads(), 2)
        self.assertTrue(settings.low_priority())

    def test_two_preferences_at_once(self):
        with mock.patch.object(settings, "load_prefs", self.slow(settings.load_prefs)):
            ts = [threading.Thread(target=settings.update_prefs, args=({"a": 1},)),
                  threading.Thread(target=settings.update_prefs, args=({"b": 2},))]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
        self.assertEqual(settings.load_prefs(), {"a": 1, "b": 2})


if __name__ == "__main__":
    unittest.main()
