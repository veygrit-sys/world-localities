"""Offline, country-scoped index of existing source-qualified locality projections.
Candidate search only: a GeoNames place is not a verified delivery address.
"""
import argparse
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unicodedata
from contextlib import closing

def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

def bounds(prefix):
    # Unicode scalar successor, or open upper bound for an all-max prefix.
    for i in range(len(prefix)-1,-1,-1):
        cp=ord(prefix[i])
        if cp<0x10ffff:
            return prefix[:i]+chr(0xe000 if cp==0xd7ff else cp+1)
    return None

def edit_one(a,b):
    if abs(len(a)-len(b))>1:return False
    if len(a)==len(b):return sum(x!=y for x,y in zip(a,b))<=1
    if len(a)>len(b):a,b=b,a
    i=0
    while i<len(a) and a[i]==b[i]:i+=1
    return a[i:]==b[i+1:]

def rows(path):
    with gzip.open(path,"rt",encoding="utf8",newline="") as f:
        for r in csv.DictReader(f):
            if r.get("address_candidate")!="1":continue
            yield r

def build(path, inputs, root, expected=None):
    path=Path(path).resolve()
    root=Path(root).resolve()
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(tmp)) as db:
            db.executescript("""
            PRAGMA journal_mode=OFF;
            PRAGMA cache_size=-8192;
            CREATE TABLE meta(source TEXT PRIMARY KEY, sha TEXT NOT NULL);
            CREATE TABLE places(k INTEGER PRIMARY KEY, identity TEXT NOT NULL,
                country TEXT NOT NULL, name TEXT NOT NULL, parent TEXT, lat REAL, lon REAL,
                source TEXT NOT NULL, UNIQUE(source,identity));
            CREATE TABLE aliases(country TEXT, term TEXT, k INTEGER,
                PRIMARY KEY(country,term,k)) WITHOUT ROWID;
            CREATE VIRTUAL TABLE spatial USING rtree(k,minlon,maxlon,minlat,maxlat);
            PRAGMA user_version=1;
            """)
            for input_path in sorted(map(Path,inputs)):
                source=input_path.resolve().relative_to(root).as_posix()
                with input_path.open("rb") as f:
                    digest=hashlib.file_digest(f,"sha256").hexdigest()
                if expected is not None and expected.get(source)!=digest:
                    raise ValueError("snapshot hash mismatch")
                db.execute("INSERT INTO meta VALUES (?,?)",(source,digest))
                for r in rows(input_path):
                    country=r["country_code"]
                    if len(country)!=2 or not country.isascii() or not country.isalpha():raise ValueError("country")
                    lat,lon=float(r["latitude"]),float(r["longitude"])
                    if not (-90<=lat<=90 and -180<=lon<=180):raise ValueError("coordinates")
                    k=db.execute("INSERT INTO places(identity,country,name,parent,lat,lon,source) VALUES (?,?,?,?,?,?,?)",
                        (r["id"],country,r["name"],r["parent_id"],lat,lon,source)).lastrowid
                    terms={normalize(t) for t in [r["name"],r["asciiname"],*r["alternatenames"].split(",")] if t.strip()}
                    db.executemany("INSERT INTO aliases VALUES (?,?,?)",((country,t,k) for t in sorted(terms)))
                    db.execute("INSERT INTO spatial VALUES (?,?,?,?,?)",(k,lon,lon,lat,lat))
                with input_path.open("rb") as f:
                    if hashlib.file_digest(f,"sha256").hexdigest()!=digest:raise ValueError("source changed")
            db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("index")
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)

class Engine:
    def __init__(self,path):
        self.db=sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)
        self.db.row_factory=sqlite3.Row
        if self.db.execute("PRAGMA user_version").fetchone()[0]!=1:
            self.db.close()
            raise ValueError("index version")
        self.db.execute("PRAGMA mmap_size=33554432")
    def close(self):self.db.close()
    def search(self,country,query,limit=20,exact=False):
        if not (type(limit) is int and 1<=limit<=100 and isinstance(query,str) and len(query)<=128):
            raise ValueError("query limit")
        q=normalize(query)
        if not q or not q.isprintable():raise ValueError("empty or invalid query")
        country=country.upper()
        if len(country)!=2 or not country.isascii() or not country.isalpha():raise ValueError("country")
        if exact:
            cond,args="term=?",(q,)
        else:
            end=bounds(q)
            cond,args=("term>=? AND term<?",(q,end)) if end else ("term>=?",(q,))
        sql=f"""SELECT k,MIN(term) term FROM aliases WHERE country=? AND {cond}
             GROUP BY k ORDER BY term,k LIMIT ?"""
        keys=self.db.execute(sql,(country,*args,limit)).fetchall()
        out=[]
        for k,term in keys:
            p=dict(self.db.execute("SELECT * FROM places WHERE k=?",(k,)).fetchone())
            p.pop("k")
            p.update(matched_term=term,verified_address=False)
            out.append(p)
        return out
    def reverse_box(self,country,west,south,east,north,limit=100):
        # Bounding box only; callers split boxes intersecting antimeridian.
        if not (-180<=west<=east<=180 and -90<=south<=north<=90 and type(limit) is int and 1<=limit<=100):
            raise ValueError("box")
        sql="""SELECT p.* FROM spatial s JOIN places p ON p.k=s.k
        WHERE s.maxlon>=? AND s.minlon<=? AND s.maxlat>=? AND s.minlat<=?
        AND p.country=? AND p.lon BETWEEN ? AND ? AND p.lat BETWEEN ? AND ?
        ORDER BY p.identity,p.source LIMIT ?"""
        return [dict(r,verified_address=False) for r in self.db.execute(sql,(west,east,south,north,country.upper(),west,east,south,north,limit))]
    def search_countries(self,countries,query,limit=20):
        # Explicit finite scope. Return per-country candidates to avoid hiding ties.
        if not 1<=len(countries)<=250 or len(set(countries))!=len(countries):
            raise ValueError("country scope")
        return {c:self.search(c,query,limit) for c in countries}
    def fuzzy(self,country,query,budget=10000,limit=20):
        q=normalize(query)
        if not 3<=len(q)<=128 or not 1<=budget<=100000 or not 1<=limit<=100:
            raise ValueError("fuzzy limits")
        # Exhaustive within bounded alias pool; never certify a typo.
        rows=self.db.execute("SELECT term,k FROM aliases WHERE country=? AND length(term) BETWEEN ? AND ? LIMIT ?",
          (country.upper(),len(q)-1,len(q)+1,budget+1)).fetchall()
        if len(rows)>budget:return {"status":"scope_too_large","candidates":[]}
        hits=sorted({(term!=q,k,term) for term,k in rows if edit_one(term,q)})
        candidates=[]
        seen=set()
        for _,k,term in hits:
            if k in seen:continue
            seen.add(k)
            p=dict(self.db.execute("SELECT * FROM places WHERE k=?",(k,)).fetchone())
            p.pop("k")
            candidates.append(dict(p,matched_term=term,verified_address=False))
            if len(candidates)==limit:break
        return {"status":"candidates_only","candidates":candidates}
    def batch(self,country,queries):
        if len(queries)>1000:raise ValueError("batch limit")
        return [self.search(country,q) for q in queries]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("index")
    p.add_argument("--root",default=".")
    p.add_argument("--build",nargs="+")
    p.add_argument("--manifest",help="GIS exported manifest.json")
    p.add_argument("--country")
    p.add_argument("--query")
    a=p.parse_args()
    if a.build:
        expected=None
        if a.manifest:
            m=json.loads(Path(a.manifest).read_text())
            if m["schema_version"]!=1:raise ValueError("manifest version")
            expected={e["path"]:e["sha256"] for e in m["files"] if e["quality_status"]=="verified" and e["hash_scope"]=="file"}
        build(a.index,a.build,a.root,expected)
    else:
        with closing(Engine(a.index)) as e:print(json.dumps(e.search(a.country,a.query),ensure_ascii=False))
if __name__=="__main__":main()
