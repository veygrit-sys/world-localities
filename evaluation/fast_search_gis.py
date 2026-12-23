import tempfile,json,sys
from pathlib import Path
from contextlib import closing
import geo_snapshot as gis
from localities.fast_places import build,Engine
root=Path.cwd()
rel='registries/africa/countries/KE/entities.csv.gz'
p=root/rel
m=json.loads((p.parent/'metadata.json').read_text())
sha=m['files'][p.name]['sha256']
with tempfile.TemporaryDirectory(dir=Path.home()) as t:
    t=Path(t)
    manifest=t/'manifest.json'
    entry=dict(path=rel,source_id='world-localities-geonames-ke',source_version=sha,source_url='https://download.geonames.org/export/dump/KE.zip',retrieved_at=m['source_file']['retrieved_on'],retrieved_precision='day',retrieved_timezone='UTC',sha256=sha,byte_size=p.stat().st_size,crs='OGC:CRS84',axis_order='lon,lat',region='KE',layer='localities',license='CC-BY-4.0',quality_status='verified',hash_scope='file')
    manifest.write_text(json.dumps(dict(schema_version=1,release_id='ke-locality-test',files=[entry])))
    gis.publish(manifest,root,t/'store')
    gis.export(t/'store',t/'export','ke-locality-test')
    build(t/'places.sqlite',[t/'export'/rel],t/'export',{rel:sha})
    with closing(Engine(t/'places.sqlite')) as e:
        count=e.db.execute('SELECT count(*) FROM places').fetchone()[0]
        assert count==m['counts']['address_candidates']
        assert e.search('KE','Nairobi',exact=True)
    print(json.dumps(dict(places=count,hash=sha,verified=True)))
