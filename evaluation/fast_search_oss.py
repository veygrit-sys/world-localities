"""Compare optional candidates on identical synthetic keys, independent of full engine."""
import json,sqlite3,time,random,tempfile
from pathlib import Path
import marisa_trie,rapidfuzz,zstandard
from rapidfuzz.distance import Levenshtein
from localities.fast_places import edit_one
def run():
    keys=[f"place-{i:08}" for i in range(100000)]
    rng=random.Random(1);queries=rng.sample(keys,1000)
    with tempfile.TemporaryDirectory(dir=Path.home()) as t:
        p=Path(t)
        def measure(fn):
            start=time.perf_counter()
            assert all(fn(q) for q in queries)
            return (time.perf_counter()-start)*1000/len(queries)
        db=sqlite3.connect(p/'b.sqlite')
        db.execute("CREATE TABLE terms(term TEXT PRIMARY KEY) WITHOUT ROWID")
        db.executemany("INSERT INTO terms VALUES (?)",((k,) for k in keys));db.commit()
        fts=sqlite3.connect(p/'f.sqlite')
        fts.execute("CREATE VIRTUAL TABLE terms USING fts5(term,tokenize='trigram')")
        fts.executemany("INSERT INTO terms VALUES (?)",((k,) for k in keys));fts.commit()
        trie=marisa_trie.Trie(keys);trie.save(str(p/'m.trie'))
        results={"btree":{"bytes":(p/'b.sqlite').stat().st_size,"ms":measure(lambda q:db.execute("SELECT 1 FROM terms WHERE term=?",(q,)).fetchone())},"fts5":{"bytes":(p/'f.sqlite').stat().st_size,"ms":measure(lambda q:fts.execute("SELECT 1 FROM terms WHERE terms MATCH ? AND term=?",(f'"{q}"',q)).fetchone())},"marisa":{"bytes":(p/'m.trie').stat().st_size,"ms":measure(lambda q:q in trie)}}
        pairs=[(k,k[:-1]+'x') for k in keys[:10000]]+[(k,k[1:-1]+'xx') for k in keys[:10000]]
        start=time.perf_counter();a=[edit_one(x,y) for x,y in pairs];dt=time.perf_counter()-start
        start=time.perf_counter();b=[Levenshtein.distance(x,y)<=1 for x,y in pairs];dr=time.perf_counter()-start
        assert a==b
        results['edit_one']={'pairs':len(a),'equal':len(a),'python_ms':dt*1000,'rapidfuzz_ms':dr*1000}
        raw='\n'.join(keys).encode()
        results['zstd']={'input_bytes':len(raw),'compressed_bytes':len(zstandard.ZstdCompressor(level=3).compress(raw))}
        db.close();fts.close()
        return results
if __name__=='__main__':print(json.dumps(run(),indent=2))
