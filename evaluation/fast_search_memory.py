"""Independent process RSS on identical real alias queries, build excluded."""
import sys,sqlite3,tempfile,json,resource,random,subprocess
from pathlib import Path
from contextlib import closing
from localities.fast_places import build,Engine
def child(mode,db,queryfile):
    queries=json.loads(Path(queryfile).read_text())
    if mode=="linear":
        with closing(sqlite3.connect(db)) as c:
            rows=c.execute("SELECT aliases.country,term,identity,source FROM aliases JOIN places USING(k)").fetchall()
        out=[sorted({(i,s) for c,t,i,s in rows if [c,t]==q}) for q in queries]
    else:
        with closing(Engine(db)) as e:
            out=[sorted((r['identity'],r['source']) for r in e.search(*q,exact=True,limit=100)) for q in queries]
    return dict(rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,results=out)
def main():
    with tempfile.TemporaryDirectory(dir=Path.home()) as t:
        t=Path(t);db=t/'db.sqlite';q=t/'queries.json'
        root=Path.cwd();inputs=[root/'registries/africa/countries'/c/'entities.csv.gz' for c in ['KE','EG','ZA','TZ']]
        build(db,inputs,root)
        with closing(sqlite3.connect(db)) as c:
            keys=c.execute("SELECT country,term FROM aliases ORDER BY country,term,k").fetchall()
        q.write_text(json.dumps(random.Random(42).sample(keys,300)))
        # Executed as modules from the real checkout. In this overlay only use the
        # runner to import the same module in each fresh child.
        args=[sys.executable,'-m',__spec__.name] if __spec__ else [sys.executable,__file__]
        values=[json.loads(subprocess.check_output([*args,mode,str(db),str(q)])) for mode in ['linear','index']]
        assert values[0]['results']==values[1]['results']
        print(json.dumps(dict(linear_peak_rss_kib=values[0]['rss_kib'],indexed_peak_rss_kib=values[1]['rss_kib'],equal_queries=300)))
if __name__=='__main__':
    if len(sys.argv)>1:
        print(json.dumps(child(*sys.argv[1:])))
    else:main()
