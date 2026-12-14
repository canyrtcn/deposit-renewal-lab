"""Model Studio checks. No external network. All mutations use a temporary local store."""
import argparse
from pathlib import Path

from tests.headless import configure
from tests.workspace_headless import run


def studio(app):
    configure(app, "studio-check.js")


CASES = (("studio", 1440, 1010), ("calibration-en", 1366, 1030),
         ("mobile-studio", 390, 844), ("analytics", 1280, 920),
         ("mobile-learn", 390, 844), ("chat-model", 1366, 1060),
         ("mobile-review", 390, 844), ("versions", 1240, 980))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", type=Path)
    run(parser.parse_args().keep, CASES, studio)
