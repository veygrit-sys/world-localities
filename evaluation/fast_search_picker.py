import  json, random, pathlib, tempfile, time, resource, sqlite3
from localities import postal_picker as prior
from unittest.mock import patch
def alternative(db,params,rows,entered_code):
    if not rows:return []
    terms=",".join("(?,?)" for _ in rows)
    grouped={}
    for label,kind,source in db.execute(f"""WITH wanted(label,kind) AS (VALUES {terms})
        SELECT e.label,e.kind,s.name FROM wanted w JOIN edges e ON e.label=w.label AND e.kind=w.kind
        JOIN sources s ON e.source=s.id WHERE e.country=? AND e.postcode=? AND e.parent=?
        ORDER BY e.label,e.kind,s.name""",(*(v for label,kind,_ in rows for v in (label,kind)),*params)):
        grouped.setdefault((label,kind),[]).append(source)
    return [dict(id=prior._option_id(params[0],entered_code,params[2],kind,label),
        kind=kind,label=label,has_children=bool(children),supporting_sources=grouped[label,kind],
        source_id=grouped[label,kind][0],country_code=params[0],postcode=entered_code) for label,kind,children in rows]
def stats(picker,queries):
    times=[];results=[]
    for args in queries:
        t=time.perf_counter_ns();results.append(picker.lookup(**args));times.append((time.perf_counter_ns()-t)/1e6)
    times.sort()
    return dict(p50=times[len(times)//2],p95=times[int(len(times)*.95)],p99=times[int(len(times)*.99)]),results
def main():
    with tempfile.TemporaryDirectory(dir=pathlib.Path.home()) as tmp:
        p=pathlib.Path(tmp)/'index.sqlite'
        summary=prior.build_index(p,['LU','FR'])
        old=prior.PostalPicker(p);new=prior.PostalPicker(p)
        with sqlite3.connect(p) as db:codes=db.execute('SELECT country,postcode FROM edges WHERE parent=? GROUP BY country,postcode ORDER BY count(*) DESC LIMIT 100',(b'',)).fetchall()
        queries=[]
        for c,z in codes:
            args=dict(country=c,postcode=z,limit=50)
            queries.append(args)
            options=old.lookup(**args)['options']
            for o in options[:2]:
                queries.append(dict(args,path=[o['id']]))
        a,ra=stats(old,queries)
        with patch.object(prior,"_option_rows",alternative):b,rb=stats(new,queries)
        assert ra==rb
        print(json.dumps(dict(summary=summary,queries=len(queries),equal=len(ra),before=a,after=b,bytes=p.stat().st_size,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))
if __name__=='__main__':main()
