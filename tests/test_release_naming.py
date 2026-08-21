import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ReleaseNamingTests(unittest.TestCase):
    def test_release_does_not_keep_full_layer_prefixes(self):
        forbidden_paths = [
            ROOT / "data" / "full",
            ROOT / "js" / "full",
            ROOT / "assets" / "private" / "full",
        ]
        for path in forbidden_paths:
            self.assertFalse(path.exists(), f"{path.relative_to(ROOT)} should not exist in the release repo")

        forbidden_text = [
            "data/full",
            "js/full",
            "assets/private/full",
            "FULL_MAP_PASSWORD",
            "initFullData",
            "initFullAuth",
            "showFullLoading",
            "hideFullLoading",
            "full-map-auth",
        ]
        checked_suffixes = {".html", ".js", ".py", ".md", ".example", ".json", ".yml", ".yaml", ".txt", ".gitignore", "Makefile"}
        for file_path in ROOT.rglob("*"):
            if ".git" in file_path.parts or file_path.is_dir():
                continue
            if file_path.name == "test_release_naming.py":
                continue
            if file_path.name == "records.xlsx" or "__pycache__" in file_path.parts:
                continue
            if file_path.suffix not in checked_suffixes and file_path.name not in checked_suffixes:
                continue
            text = file_path.read_text(encoding="utf-8")
            for needle in forbidden_text:
                self.assertNotIn(needle, text, f"{needle!r} remains in {file_path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
