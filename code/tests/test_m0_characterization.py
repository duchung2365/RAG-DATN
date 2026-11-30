"""M0.1 characterization of the reference pipeline (C_original at commit 5b0aa74).

The golden file was generated once from the unmodified implementation with
M0_WRITE_GOLDEN=1. It is a contract: later refactors must reproduce it exactly
for the default call path. Never regenerate it to make a refactor pass.
"""

import json
import os
from pathlib import Path
import tempfile
import unittest

import m0_support as support

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "c_golden.json"


class CharacterizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.store, cls.settings = support.build_store(cls.tmp.name)
        cls.labels = support.chunk_labels(cls.store)
        cls.observed = {
            name: support.observe(cls.store, cls.settings, scenario, cls.labels)
            for name, scenario in support.SCENARIOS.items()
        }
        if os.environ.get("M0_WRITE_GOLDEN") == "1":
            GOLDEN.parent.mkdir(parents=True, exist_ok=True)
            GOLDEN.write_text(
                json.dumps(cls.observed, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                encoding="utf-8",
            )

    @classmethod
    def tearDownClass(cls):
        cls.store.close()
        cls.tmp.cleanup()

    def test_scripts_were_consumed_as_designed(self):
        for name, observed in self.observed.items():
            with self.subTest(name):
                self.assertFalse(any(c.get("exhausted") for c in observed["chat_calls"]))

    def test_default_path_matches_golden(self):
        golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
        self.assertEqual(sorted(golden), sorted(self.observed))
        for name, observed in self.observed.items():
            with self.subTest(name):
                # Round-trip through JSON so tuples/lists compare like the stored file.
                self.assertEqual(json.loads(json.dumps(observed)), golden[name])

    def test_golden_holds_no_secret_or_local_path(self):
        text = GOLDEN.read_text(encoding="utf-8")
        for needle in ("sk-", "OPENAI_API_KEY", "C:\\\\", "/Users/", "AppData", "datamonhoc"):
            self.assertNotIn(needle, text)


if __name__ == "__main__":
    unittest.main()
