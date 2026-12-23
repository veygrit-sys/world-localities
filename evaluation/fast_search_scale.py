"""Synthetic exact-key scale test. No extrapolation presented as measured."""
import sqlite3, tempfile, time, random, json, resource, sys
from pathlib import Path
def bench(n):
    with tempfile.TemporaryDirectory(dir=Path.home()) as tmp:
        p=Path(tmp)/'scale.sqlite'
        db=sqlite3.connect(p)
        db.execute("PRAGMA journal_mode=OFF")
        db.execute("CREATE TABLE aliases(country TEXT,term TEXT,k INTEGER,PRIMARY KEY(country,term,k)) WITHOUT ROWID")
        t=time.perf_counter()
        db.executemany("INSERT INTO aliases VALUES (?,?,?)",(("ZZ",f"place-{i:012}",i) for i in range(n)))
        db.commit();build=time.perf_counter()-t
        rng=random.Random(22);keys=[rng.randrange(n) for _ in range(1000)]
        times=[]
        for k in keys:
            t=time.perf_counter_ns()
            assert db.execute("SELECT k FROM aliases WHERE country=? AND term=?",("ZZ",f"place-{k:012}")).fetchone()==(k,)
            times.append((time.perf_counter_ns()-t)/1e6)
        times.sort()
        result=dict(rows=n,build_s=build,bytes=p.stat().st_size,p50_ms=times[500],p95_ms=times[950],p99_ms=times[990],correct=1000,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        db.close()
        return result
if __name__=="__main__":print(json.dumps(bench(int(sys.argv[1]))))
