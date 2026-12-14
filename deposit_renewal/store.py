"""Ephemeral source snapshots and immutable local decision records."""
from collections import OrderedDict
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
import hmac
import json
import secrets
import sqlite3
import threading
import time

from .audit import BAD_HISTORY, BAD_RECORD, binding, decision_trace, now, verify_record
from .tables import Table, Invalid
from .record import _digest, _canonical, decision_record


@dataclass(frozen=True)
class Snapshot:
    table: Table
    source: dict
    expires: float


class Snapshots:
    """Temporary tables are freed with the last reference, including in-flight reads."""

    def __init__(self, ttl=900, limit=2):
        self.ttl, self.limit = ttl, limit
        self.lock = threading.Lock()
        self.items = OrderedDict()
        self._worksheet_key = secrets.token_bytes(32)

    def worksheet_proof(self, req):
        # Bind the server-issued override to one source/mapping. The independent
        # term and shock controls remain editable and are validated on every run.
        body = [req.dataset, req.mapping.model_dump() if req.mapping else None,
                req.worksheet.model_dump(exclude={"proof"})]
        return hmac.digest(self._worksheet_key, _canonical(body).encode("utf8"), "sha256").hex()

    def _expire(self):
        for key in list(self.items):
            if self.items[key].expires <= time.monotonic():
                del self.items[key]

    def sweep(self, *, shutdown=False):
        with self.lock:
            if shutdown:
                self.items.clear()
            else:
                self._expire()

    def put(self, table, kind, alias=None, as_of=None, delimiter=None):
        source = {"kind": kind, "alias": alias, "as_of": as_of, "delimiter": delimiter,
                  "content_sha256": table.digest, "row_count": table.count,
                  "acquired_utc": now(), "classification": "user_supplied"}
        key = secrets.token_hex(16)
        if hasattr(table, "snapshot_sha256"):
            source["snapshot_sha256"] = table.snapshot_sha256
        with self.lock:
            self._expire()
            if len(self.items) >= self.limit:
                self.items.popitem(last=False)
            self.items[key] = Snapshot(table, source, time.monotonic() + self.ttl)
        return {"dataset": key, "source": source, "columns": list(table.columns)}

    def get(self, key):
        with self.lock:
            self._expire()
            if key not in self.items:
                raise Invalid("Veri oturumu bulunamadı veya süresi doldu. Kaynağı yeniden okuyun.")
            return self.items[key]


def evidence(decision, source, *, started=None, action="preview", role="analyst"):
    if started is None:
        started = time.perf_counter()
    body = {"source": source, "decision": json.loads(decision_record(decision))}
    record = {**body, "id": _digest(body)}
    return {**record, "audit": decision_trace(record, started, action, role)}


class Records:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS decisions (
                id TEXT PRIMARY KEY, saved_utc TEXT NOT NULL, payload TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS recent ON decisions(saved_utc DESC,id)")
            db.execute("""CREATE TABLE IF NOT EXISTS review_events (
                event_id INTEGER PRIMARY KEY, at_utc TEXT NOT NULL,
                record_id TEXT NOT NULL, metadata TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS by_record ON review_events(record_id,event_id DESC)")
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS audit_heads (
                record_id TEXT PRIMARY KEY, decision_seal TEXT, last_id INTEGER, last_hash TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS approval_links (
                proposal_id INTEGER PRIMARY KEY, approval_id INTEGER UNIQUE NOT NULL,
                approval_sha256 TEXT NOT NULL)""")
            db.execute("CREATE TABLE IF NOT EXISTS audit_format (legacy_end INTEGER NOT NULL)")
            if not db.execute("SELECT 1 FROM audit_format").fetchone():
                # Never retroactively attest to old timestamps or historical review events.
                db.execute("INSERT INTO audit_format SELECT COALESCE(MAX(event_id),0) FROM review_events")
                db.execute("INSERT INTO audit_heads(record_id,decision_seal) SELECT id,'legacy' FROM decisions")

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            yield db

    _select = """SELECT d.id,d.saved_utc,d.payload,h.decision_seal FROM decisions d
                 LEFT JOIN audit_heads h ON h.record_id=d.id """

    @staticmethod
    def _decode(row):
        key, saved, raw, seal = row
        try:
            data = json.loads(raw)
            allowed = {"id", "source", "decision"} if seal=="legacy" else {"id", "source", "decision", "audit"}
            if set(data) != allowed or data["id"] != key or raw != _canonical(data):
                raise Invalid(BAD_RECORD)
            verify_record(data)
            if seal != "legacy" and seal != _digest([key, saved, data["audit"]]):
                raise Invalid(BAD_RECORD)
            return {**data, "saved_utc": saved, "audit_seal": seal}
        except (TypeError, KeyError, ValueError, AttributeError, RecursionError):
            raise Invalid(BAD_RECORD) from None

    def _insert(self, db, data, action):
        key = data["id"]
        old = db.execute(self._select+"WHERE d.id=?", (key,)).fetchone()
        if old:
            return self._decode(old)
        verify_record(data)
        stamp = now()
        body = {k:data[k] for k in ("id", "source", "decision")}
        body["audit"] = {**data["audit"], "human_action": action}
        seal = _digest([key, stamp, body["audit"]])
        db.execute("INSERT INTO decisions VALUES(?,?,?)", (key, stamp, _canonical(body)))
        db.execute("INSERT OR IGNORE INTO audit_heads(record_id) VALUES(?)", (key,))
        if db.execute("UPDATE audit_heads SET decision_seal=? WHERE record_id=? AND decision_seal IS NULL",
                      (seal, key)).rowcount != 1:
            raise Invalid(BAD_RECORD)
        return {**body, "saved_utc":stamp, "audit_seal":seal}

    def save(self, data):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            return self._insert(db, data, "save")

    @staticmethod
    def _read_event(row, key, expected):
        try:
            seq, stamp, raw = row
            event = json.loads(raw)
            if (event["record_id"] != key or event["event_id"] != seq or event["at_utc"] != stamp
                    or raw != _canonical(event) or (seq, event["event_sha256"]) != expected
                    or event["event_sha256"] != _digest({k:v for k,v in event.items() if k!="event_sha256"})):
                raise Invalid(BAD_HISTORY)
            return event
        except (TypeError, KeyError, ValueError, AttributeError, RecursionError):
            raise Invalid(BAD_HISTORY) from None

    @staticmethod
    def _head(db, key):
        return db.execute("SELECT last_id,last_hash FROM audit_heads WHERE record_id=?",
                          (key,)).fetchone() or (None, None)

    @staticmethod
    def _rows(db, key):
        return db.execute("""SELECT event_id,at_utc,metadata FROM review_events
            WHERE record_id=? AND event_id>(SELECT legacy_end FROM audit_format)
            ORDER BY event_id DESC""", (key,))

    def _log(self, db, event):
        key, stamp = event["record_id"], now()
        head = self._head(db, key)
        previous = self._rows(db, key).fetchone()
        if previous:
            self._read_event(previous, key, head)
        elif head != (None, None):
            raise Invalid(BAD_HISTORY)
        seq = db.execute("INSERT INTO review_events(at_utc,record_id,metadata) VALUES(?,?,'')",
                         (stamp, key)).lastrowid
        entry = dict(event, event_id=seq, at_utc=stamp, previous_id=head[0], previous_sha256=head[1])
        entry["event_sha256"] = _digest(entry)
        db.execute("UPDATE review_events SET metadata=? WHERE event_id=?", (_canonical(entry), seq))
        db.execute("""INSERT INTO audit_heads(record_id,last_id,last_hash) VALUES(?,?,?)
            ON CONFLICT(record_id) DO UPDATE SET last_id=excluded.last_id,last_hash=excluded.last_hash""",
                   (key, seq, entry["event_sha256"]))
        return entry

    def log_review(self, event):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            return self._log(db, event)

    def _check_proposal(self, db, event):
        key = event["parent_id"]
        row = db.execute("SELECT event_id,at_utc,metadata FROM review_events WHERE record_id=? AND event_id=?",
                         (key, event["proposal_id"])).fetchone()
        draft = self._read_event(row, key, (event["proposal_id"], event["proposal_sha256"]))
        if (draft.get("event") != "explain" or draft.get("intent") != "draft"
                or draft.get("diff_sha256") != event["diff_sha256"]):
            raise Invalid(BAD_HISTORY)

    def save_branch(self, parent, child, event):
        """Commit both immutable snapshots and the explicit approval together."""
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._check_proposal(db, event)
            self._insert(db, parent, "save_with_approval")
            saved = self._insert(db, child, "approve_stress")
            approval = self._log(db, event)
            db.execute("INSERT INTO approval_links VALUES(?,?,?)",
                       (event["proposal_id"], approval["event_id"], approval["event_sha256"]))
            return saved

    def _branch(self, db, draft):
        link = db.execute("SELECT approval_id, approval_sha256 FROM approval_links WHERE proposal_id=?",
                          (draft["event_id"],)).fetchone()
        if not link:
            return None
        row = db.execute("SELECT record_id,event_id,at_utc,metadata FROM review_events WHERE event_id=?",
                         (link[0],)).fetchone()
        if not row:
            raise Invalid(BAD_HISTORY)
        approval = self._read_event(row[1:], row[0], link)
        if (approval.get("event")!="approved" or approval.get("proposal_sha256")!=draft["event_sha256"]
                or approval.get("parent_id")!=draft["record_id"]):
            raise Invalid(BAD_HISTORY)
        return row[0]

    def audit(self, record, limit=10, offset=0):
        """Stream the complete chain under one read snapshot, retain only the requested page."""
        if not 1 <= limit <= 30 or not 0 <= offset <= 10_000_000:
            raise Invalid("Sayfalama sınırları geçersiz.")
        key = record["id"]
        refs = binding(record)
        page, count, branches = [], 0, {}
        with self.connection() as db:
            db.execute("BEGIN")
            head = expected = self._head(db, key)
            for row in self._rows(db, key):
                entry = self._read_event(row, key, expected)
                if any(entry.get(k) != v for k,v in refs.items()):
                    raise Invalid(BAD_HISTORY)
                if entry["event"] == "approved":
                    self._check_proposal(db, entry)
                    link = db.execute("SELECT approval_id,approval_sha256 FROM approval_links WHERE proposal_id=?",
                                      (entry["proposal_id"],)).fetchone()
                    if link != (entry["event_id"], entry["event_sha256"]):
                        raise Invalid(BAD_HISTORY)
                if offset <= count < offset+limit:
                    page.append(entry)
                    if entry.get("intent")=="draft" and (child := self._branch(db, entry)):
                        branches[str(entry["event_id"])] = child
                expected = entry["previous_id"], entry["previous_sha256"]
                count += 1
            if expected != (None, None):
                raise Invalid(BAD_HISTORY)
            legacy = db.execute("""SELECT COUNT(*) FROM review_events WHERE record_id=?
                                    AND event_id<=(SELECT legacy_end FROM audit_format)""", (key,)).fetchone()[0]
        return dict(record_id=key, verified=count, legacy_unverified=legacy, head_sha256=head[1],
                    events=page, approved_children=branches)

    def get(self, key):
        with self.connection() as db:
            row = db.execute(self._select+"WHERE d.id=?", (key,)).fetchone()
            if row is None:
                if db.execute("SELECT 1 FROM audit_heads WHERE record_id=? AND decision_seal IS NOT NULL",
                              (key,)).fetchone():
                    raise Invalid(BAD_RECORD)
                raise KeyError
            return self._decode(row)

    def recent(self, limit=10, offset=0):
        if not (1 <= limit <= 30 and 0 <= offset <= 10_000_000):
            raise Invalid("Sayfalama sınırları geçersiz.")
        items = []
        with self.connection() as db:
            for row in db.execute(self._select+"ORDER BY d.saved_utc DESC,d.id LIMIT ? OFFSET ?", (limit, offset)):
                data = self._decode(row)
                d = data["decision"]
                items.append({"id": data["id"], "saved_utc": data["saved_utc"],
                              "kind": data["source"]["kind"], "profile": d["inputs"]["profile"],
                              "total": d["results"]["base"]["total"]})
        return items
