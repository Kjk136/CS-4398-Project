"""Fetch the immutable historical consumers exercised by the analyzer contract tests."""
import ast
from pathlib import Path
import re
import subprocess

SOURCE = "https://github.com/VinnyBitties/CS-4398-Project.git"
TEST = Path(__file__).resolve().parents[1] / "malware_detection/tests/test_consumers.py"


def main():
    # Read just constant declarations. Importing this unittest would require its test dependencies.
    refs = []
    for node in ast.parse(TEST.read_bytes()).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id.endswith("_REV") for t in node.targets):
            value = ast.literal_eval(node.value)
            if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{40}", value):
                raise ValueError("Historical consumer revision must be a full commit ID")
            refs.append(value)
    if not refs:
        raise ValueError("No historical consumer revisions found")
    # The tests use small source files. Keep checkout HEAD, branches and working tree untouched.
    subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "--filter=blob:limit=128k", SOURCE, *refs], check=True)
    for ref in refs:
        subprocess.run(["git", "cat-file", "-e", ref + "^{commit}"], check=True)


if __name__ == "__main__":
    main()
