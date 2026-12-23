"""Run in repository root: python -m evaluation.fast_search_benchmark"""
import gzip,csv,json,random,sqlite3,tempfile,time,resource,sys
from pathlib import Path
from contextlib import closing
from localities import fast_places as f
ROOT=Path.cwd()
def timing(fn,queries):
    elapsed=[]; results=[]
    for q in queries:
        t=time.perf_counter_ns();results.append(fn(q));elapsed.append((time.perf_counter_ns()-t)/1e6)
    elapsed.sort()
    return dict(p50=elapsed[len(elapsed)//2],p95=elapsed[int(len(elapsed)*.95)],p99=elapsed[int(len(elapsed)*.99)]),results
def run():
    inputs=[ROOT/'registries/africa/countries'/c/'entities.csv.gz' for c in ['KE','EG','ZA','TZ']]
    assert all(p.exists() for p in inputs)
    with tempfile.TemporaryDirectory(dir=Path.home()) as t:
        db=Path(t)/'places.sqlite'
        t0=time.perf_counter();f.build(db,inputs,ROOT);build_s=time.perf_counter()-t0
        with closing(f.Engine(db)) as engine:
            all_rows=list(engine.db.execute('SELECT country,term,identity,source FROM aliases JOIN places USING(k)'.replace('SELECT country','SELECT aliases.country')))
            rng=random.Random(42)
            queries=[(x[0],x[1]) for x in rng.sample(all_rows,min(300,len(all_rows)))]
            queries += [(queries[0][0],'__missing__')]*20
            def linear(q):
                return {(x[2],x[3]) for x in all_rows if (x[0],x[1])==q}
            def indexed(q):
                return {(x['identity'],x['source']) for x in engine.search(*q,limit=100,exact=True)}
            before,b=timing(linear,queries);after,a=timing(indexed,queries)
            assert all(x==y for x,y in zip(b,a))
            # Exact spatial box agrees with direct scan.
            expected=engine.db.execute('SELECT identity,source FROM places WHERE country=? AND lon BETWEEN ? AND ? AND lat BETWEEN ? AND ? ORDER BY identity,source LIMIT 100',('KE',36.,37.,-2.,-1.)).fetchall()
            assert [(x['identity'],x['source']) for x in engine.reverse_box('KE',36,-2,37,-1)]==[tuple(x) for x in expected]
            return dict(countries=len(inputs),places=engine.db.execute('SELECT count(*) FROM places').fetchone()[0],aliases=len(all_rows),queries=len(queries),exact_equal=sum(x==y for x,y in zip(b,a)),linear_ms=before,indexed_ms=after,index_bytes=db.stat().st_size,input_bytes=sum(p.stat().st_size for p in inputs),build_s=build_s,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
if __name__=='__main__':print(json.dumps(run(),indent=2))
