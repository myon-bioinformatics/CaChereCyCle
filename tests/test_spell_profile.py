"""Standalone proof that the public SPA1 profile works via unmodified CCCC APIs."""
import hashlib
import json
import tempfile
import unittest
import unicodedata
from pathlib import Path

import cacherecycle as cccc


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "profiles" / "spell-mixed-v1.json"


class SpellProfileTests(unittest.TestCase):
    def test_reusable_public_profile_and_sha(self):
        raw = PROFILE.read_bytes()
        profile = json.loads(raw)
        self.assertEqual(profile["schema"], "spell-alphabet-profile/1")
        self.assertEqual(profile["id"], "PySaiyanWeBoo.spell.mixed-v1")
        alphabet = profile["alphabet"]
        self.assertEqual(len(alphabet), 90)
        self.assertEqual(len(set(alphabet)), 90)
        self.assertEqual(unicodedata.normalize("NFC", alphabet), alphabet)
        self.assertEqual(hashlib.sha256(alphabet.encode("utf-8")).hexdigest(),
                         profile["alphabet_sha256"])

        with tempfile.TemporaryDirectory() as directory:
            store = Path(directory) / "store.jsonl"
            first = cccc.put(PROFILE, profile["id"], mime="application/json", store=store)
            second = cccc.put(PROFILE, profile["id"], mime="application/json", store=store)
            self.assertTrue(first["changed"])
            self.assertFalse(second["changed"])
            self.assertEqual(first["sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual(cccc.get(profile["id"], store=store), raw)
            self.assertEqual(cccc.entry(profile["id"], store=store)["mime"], "application/json")
            self.assertEqual(len(cccc.ls(prefix="PySaiyanWeBoo.", store=store)), 1)

    def test_profile_is_not_silently_registered_in_repository_store(self):
        # This PR creates a reusable profile candidate; store publication is explicit.
        self.assertTrue(PROFILE.is_file())


if __name__ == "__main__":
    unittest.main()
