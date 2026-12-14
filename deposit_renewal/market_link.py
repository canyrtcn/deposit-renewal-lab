"""One fixed public TCMB page or the reviewed EVDS adapter. No user or model URLs."""
from datetime import datetime,timedelta,timezone
from hashlib import sha256
from html import unescape
from pathlib import Path
import http.client
import re
import ssl
from urllib.parse import urlsplit

from . import evds
from .mapping import MarketSelection, iso_date
from .market import Archive, Point, MAX_FILE, TR, parse_csv, percent
from .providers import Failure
from .tables import Invalid


# The public page uses a canonical www host. Never follow a redirect.
REPO_URL = ("https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB%2BTR/Main%2BMenu/Temel%2BFaaliyetler/"
            "Para%2BPolitikasi/Merkez%2BBankasi%2BFaiz%2BOranlari/1%2BHafta%2BRepo")


def repo():
    url=urlsplit(REPO_URL)
    con=http.client.HTTPSConnection(url.hostname,timeout=8,context=ssl.create_default_context())
    try:
        con.request("GET",url.path,headers={"Accept":"text/html","Accept-Encoding":"identity"})
        with con.getresponse() as res:
            if res.status!=200 or res.headers.get_content_type()!="text/html":
                raise Failure("market_fetch")
            raw=res.read(MAX_FILE+1)
            if len(raw)>MAX_FILE or res.length:
                raise Failure("market_fetch")
    finally:
        con.close()
    points={}
    for row in re.findall(r"(?is)<tr\b.*?</tr>",raw.decode("utf-8")):
        # Preserve empty cells. The published lending rate is in column three.
        cells=[unescape(re.sub("<[^>]+>", "",cell)).strip()
               for cell in re.findall(r"(?is)<td\b[^>]*>(.*?)</td\s*>",row)]
        if cells and re.match(r"\d",cells[0]):
            if len(cells)!=3 or not re.fullmatch(r"\d\d\.\d\d\.\d{4}",cells[0]):
                raise Failure("market_fetch")
            if cells[1] not in ("","-","–","—"):
                percent(cells[1])
            day=datetime.strptime(cells[0],"%d.%m.%Y").date()
            if day in points:
                raise Failure("market_fetch")
            points[day]=Point(day,"",None,None,percent(cells[2]),sha256(row.encode()).hexdigest())
    if not points:
        raise Failure("market_fetch")
    return Archive("TCMB.REPO.1W","tcmb","latest_only",sha256(raw).hexdigest(),
                   datetime.now(timezone.utc).isoformat(),tuple(points[k] for k in sorted(points)))


def connect(markets,code,req):
    start=iso_date(req.start)
    end=min(start,datetime.now(TR).date())
    if not 2017 <= end.year < 9999:
        raise Failure("invalid_input")
    try:
        if code=="sample":
            code="TP.TRYTAS.MT02"
            raw=(Path(__file__).resolve().parents[1]/"examples"/"market.tr.csv").read_bytes()
            arc=parse_csv(raw,code)
        elif code=="TCMB.REPO.1W":
            arc=repo()
        else:
            arc=evds.fetch(code,end-timedelta(days=93),end)
    except Invalid as exc:
        if isinstance(exc, evds.AuthorizationError):
            raise Failure("evds_auth") from None
        raise Failure("evds_key" if "EVDS_API_KEY" in str(exc) else "market_fetch") from None
    except (OSError, ValueError, http.client.HTTPException, OverflowError):
        raise Failure("market_fetch") from None
    cutoff=min(datetime.now(TR),datetime.combine(start,datetime.max.time(),TR))
    entry=markets.put(arc)
    return MarketSelection(dataset=entry["dataset"],code=code,as_of=cutoff.isoformat())
