import subprocess
import sys
import unittest
from pathlib import Path


class PositionsExampleTests(unittest.TestCase):
    def run_example(self):
        example = Path(__file__).resolve().parents[1] / "examples" / "positions.py"
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(example)],
            capture_output=True,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_example_prints_polygon_rpc(self):
        rpc_line = next(
            (line.strip() for line in self.run_example().splitlines() if "Web3.HTTPProvider(" in line),
            "",
        )
        self.assertEqual(rpc_line, 'w3 = Web3(Web3.HTTPProvider("https://1rpc.io/matic"))')

    def test_printed_sample_requires_web3_7_and_its_imports_run(self):
        output = self.run_example()
        import_lines = [
            line.strip()
            for line in output.splitlines()
            if line.strip().startswith(("from ", "import "))
        ]
        self.assertTrue(import_lines)
        result = subprocess.run(
            [sys.executable, "-B", "-c", "\n".join(import_lines)],
            capture_output=True,
            encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("To send real transactions with web3.py (v7+):", output.splitlines())
