"""Optional local benchmark. The API runs in a separate process with its own RSS."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

from tests.support import Client, COLUMNS, ROOT, mapping, serving

MiB = 1024**2


def worker(folder):
    os.environ["DRL_SQLITE_PATH"] = str(folder / "input.db")
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    with serving(folder / "decisions.db", ROOT / "examples/sources.example.toml") as client:
        print(client.port, flush=True)
        deadline = time.monotonic() + 150
        while not (folder / "stop").exists() and time.monotonic() < deadline:
            time.sleep(.1)


def rows(groups):
    for i in range(groups):
        for offer, rate, retention, stress in (("s1","0.35","0.6","0.5"), ("s2","0.38","0.8","0.7"),
                                                ("s3","0.40","0.9","0.8")):
            yield (f"g{i}", str(100_000_000 // groups), offer, rate, retention, stress, stress)


def generate(path, kind, groups):
    if kind == "csv":
        with path.open("w", encoding="ascii", newline="") as f:
            f.write(",".join(COLUMNS) + "\n")
            f.writelines(",".join(row) + "\n" for row in rows(groups))
    elif kind == "sqlite":
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE renewals(as_of," + ",".join(f'"{x}"' for x in COLUMNS) + ")")
            db.executemany("INSERT INTO renewals VALUES('2026-12-14',?,?,?,?,?,?,?)", rows(groups))
    else:
        from itertools import batched
        import pyarrow as pa
        import pyarrow.parquet as pq
        schema = pa.schema([(k, pa.string()) for k in COLUMNS])
        with pq.ParquetWriter(path, schema) as writer:
            for batch in batched(rows(groups), 3000):
                writer.write_table(pa.Table.from_arrays(list(zip(*batch)), schema=schema))


def measure(folder, kind, groups):
    import psutil
    path = folder / "input.db"
    generate(path, kind, groups)
    signal = folder / "stop"
    signal.unlink(missing_ok=True)
    with subprocess.Popen([sys.executable, "-B", "-m", "tests.scale", "worker", str(folder)],
                          stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, cwd=ROOT,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as child:
        try:
            client = Client(int(child.stdout.readline()))
            demo = client.send("config")["demo"]
            expected = client.send("evaluate", demo)["decision"]["results"]
            market = client.send("market/file?code=TP.TRYTAS.MT02",(ROOT/"examples/market.tr.csv").read_bytes())
            selection = dict(code=market["code"],dataset=market["dataset"],as_of="2026-12-12T10:00+03:00")
            proc = psutil.Process(child.pid)
            start = peak = proc.memory_info().rss
            stop = threading.Event()
            latencies = []

            def sample():
                nonlocal peak
                check = time.perf_counter()
                while not stop.wait(.01):
                    peak = max(peak, proc.memory_info().rss)
                    if time.perf_counter() >= check:
                        t = time.perf_counter()
                        assert client.send("health")["status"] == "ok"
                        latencies.append(time.perf_counter()-t)
                        check = time.perf_counter() + .1

            monitor = threading.Thread(target=sample)
            monitor.start()
            try:
                t = time.perf_counter()
                if kind == "sqlite":
                    meta = client.send("sources/read", {"alias":"treasury", "as_of":demo["start"]})
                else:
                    with path.open("rb") as stream:  # HTTP chunked
                        meta = client.send("sources/file?format=" + kind, stream)
                t1 = time.perf_counter()
                req = demo | {"dataset":meta["dataset"], "mapping":mapping(), "market":selection}
                response, _ = client.send("evaluate", req, raw=True)
                t2 = time.perf_counter()
                preview = json.loads(response)
                assert preview["decision"]["results"] == expected and preview["decision"]["schema"] == 2
                assert preview["source"]["market"]["bp_display"] == "+22,57"
                assert preview["source"]["group_count"] == groups and len(response) < 20000
                assert meta["source"]["row_count"] == groups*3
                assert client.send("evaluate", req)["id"] == preview["id"]
                t3 = time.perf_counter()
                answer, _ = client.send("explain", {"question":"premium","preview_id":preview["id"]},raw=True)
                t4 = time.perf_counter()
                audit = json.loads(answer)["audit"]
                assert audit["calls"] == 0 and audit["mode"] == "local" and len(answer) < 8000
                assert audit["decision_sha256"] == preview["decision"]["decision_sha256"]
                assert "market" in audit["evidence"] and "market_basis" in audit["warnings"]
                saved = client.send("decisions", {"request":req, "preview_id":preview["id"]})
                assert client.send("decisions/"+saved["id"]+"/export") == saved
                # Required vs informational, policy switches and an approved child
                # use the same aggregated portfolio, without loading rows into the UI.
                draft = client.send("explain", dict(question="draft", preview_id=saved["id"], saved=True))
                child_record = client.send("stresses/approve", dict(preview_id=saved["id"],
                    draft_id=draft["draft_id"], diff_sha256=draft["audit"]["diff_sha256"], confirmed=True))
                assert child_record["decision"]["results"]["protected_choice"]["status"] == "no_feasible"
                assert client.send("decisions/"+child_record["id"]+"/audit")["verified"] == 1
                for profile, cap, mandatory, base, protected in (
                        ("A","0",True,"s2",None), ("A","19999999.99",True,"s2",None),
                        ("A","20000000",True,"s2","s3"), ("A","0",False,"s2","s2"),
                        ("B","20000000",True,"s3",None), ("B2","20000000",True,None,None)):
                    stresses = req["stresses"] | {"joint":req["stresses"]["joint"] |
                                                   dict(available=cap,required=mandatory)}
                    run = client.send("evaluate", req | dict(profile=profile,stresses=stresses))
                    outcome = run["decision"]["results"]
                    assert outcome["base_choice"]["selected"] == base
                    assert outcome["protected_choice"]["selected"] == protected
                    if protected:
                        for view in [outcome["base"], *outcome["stresses"]]:
                            if view["id"] == "base" or stresses[view["id"]]["required"]:
                                assert not next(r for r in view["outcomes"] if
                                                r["offer"]["id"] == protected)["violations"]
            finally:
                stop.set()
                monitor.join()
            assert latencies
            print(f"{kind} rows={groups*3} file={path.stat().st_size/MiB:.2f}MiB "
                  f"read={t1-t:.3f}s evaluate={t2-t1:.3f}s cached={(t3-t2)*1000:.1f}ms "
                  f"server_RSS={start/MiB:.1f}->{peak/MiB:.1f}MiB delta={(peak-start)/MiB:.1f}MiB "
                  f"health_max={max(latencies)*1000:.1f}ms n={len(latencies)} response={len(response)}B "
                  f"explain={(t4-t3)*1000:.1f}ms explanation={len(answer)}B provider_calls=0 "
                  "market=+22.57bp results=equal save/export=ok constraints=6/6 branch_audit=ok", flush=True)
        finally:
            signal.touch()
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                raise
        assert child.returncode == 0
    path.unlink()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "worker":
        worker(Path(sys.argv[2]))
    else:
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            for kind, groups in (("csv",4000), ("csv",40000), ("sqlite",40000), ("parquet",40000)):
                measure(Path(tmp), kind, groups)
        print("4 servers stopped, temporary data removed")
