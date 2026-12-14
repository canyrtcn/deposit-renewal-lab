"""Opt-in public TCMB table cross-check. No credentials, browser or local downloads."""
from datetime import datetime
from decimal import Decimal
from html import unescape
from hashlib import sha256
import re
from urllib.request import urlopen
from pathlib import Path

from deposit_renewal.market import REPO_URL, parse_csv

if __name__ == "__main__":
    local = parse_csv((Path(__file__).resolve().parents[1]/"examples/policy.tr.csv").read_bytes(),
                      "TCMB.REPO.1W")
    with urlopen(REPO_URL,timeout=10) as response:
        raw = response.read(800001)
    if len(raw)>800000:
        raise ValueError("TCMB table size")
    source = {}
    for tr in re.findall("(?is)<tr.*?</tr>",raw.decode("utf-8")):
        cells = unescape(re.sub("<[^>]+>"," ",tr)).split()
        if len(cells)==3 and cells[1]=="-" and re.fullmatch(r"[0-9]{2}\.[0-9]{2}\.[0-9]{4}",cells[0]):
            source[datetime.strptime(cells[0],"%d.%m.%Y").date()] = Decimal(cells[2].replace(",","."))
    if len(local.points)!=2:
        raise ValueError("Unexpected test size")
    for point in local.points:
        if source[point.day]!=point.value:
            raise ValueError("Official rate mismatch")
        print(f"TCMB {point.day} {point.value}% MATCH")
    print("official_repo=2/2 release_time=unknown comparison=disabled sha256="+sha256(raw).hexdigest())
