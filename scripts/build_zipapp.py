#!/usr/bin/env python3
"""Build the single-file DepthProof zipapp artifact."""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from depthproof import __version__


def build(output):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        staging = Path(tmp) / "app"
        staging.mkdir()
        shutil.copytree(
            ROOT / "depthproof",
            staging / "depthproof",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        (staging / "__main__.py").write_text(
            "from depthproof.cli import main\n\nraise SystemExit(main())\n",
            encoding="ascii",
        )
        zipapp.create_archive(
            staging,
            target=output,
            interpreter="/usr/bin/env python3",
            compressed=True,
        )
    output.chmod(0o755)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        default=str(ROOT / "dist" / f"depthproof-{__version__}.pyz"),
        help="output .pyz path",
    )
    args = parser.parse_args(argv)
    output = build(args.output)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
