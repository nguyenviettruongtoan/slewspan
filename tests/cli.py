import csv
import subprocess
import tempfile
from pathlib import Path
import unittest


def run(mode, *rest):
    return subprocess.run(["build/slewspan", mode, "22050", "16000", "12", "2048", *rest],
                          capture_output=True, text=True)


class CliTests(unittest.TestCase):
    def test_witness(self):
        example = "examples/burst.txt"
        result = run("bounds", example)
        self.assertEqual(result.returncode, 0)
        rows = list(csv.DictReader(result.stdout.splitlines()))
        witness = run("witness", example, "17")
        self.assertEqual(witness.returncode, 0)
        track = list(csv.DictReader(witness.stdout.splitlines()))
        for column, key in [("minimum_path", "exact_lo"), ("maximum_path", "exact_hi")]:
            self.assertEqual(sum(int(r[column]) * int(r["weight"]) for r in track), int(rows[17][key]))

    def test_malformed(self):
        for body in ["", "1.2", "1?2", "2147483648", "0 8000", "32768", "1x"]:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "bad"
                path.write_text(body)
                result = run("bounds", path)
                self.assertEqual(result.returncode, 2)
                self.assertFalse(result.stdout)
        self.assertEqual(run("witness", "examples/burst.txt", "-1").returncode, 2)
        self.assertEqual(run("bounds", "absent").returncode, 2)


if __name__ == "__main__":
    unittest.main()
