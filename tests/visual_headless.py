"""Settings, fully scaled SVG markers and linked funding comparisons on real Chrome."""
import argparse
from pathlib import Path

from tests.headless import configure
from tests.workspace_headless import run


def setup(app):
    configure(app, "visual-check.js")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--keep",type=Path)
    run(parser.parse_args().keep, (
        ("wide-light",1847,930),("wide-dark",1847,930),
        ("wide-tr-stress-dark",1440,960),("laptop-tr-light",1366,960),
        ("compact-dark",1280,870),("tablet-tr-cross-light",932,890),
        ("phone-tr-dark",390,844),("phone-light",390,844),("narrow-tr-dark",320,735)),setup)