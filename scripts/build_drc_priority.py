"""Rebuild DRC source-qualified priority projections from pinned downloaded inputs."""
import sys,re,json,collections,gzip,struct,math,zipfile,argparse
from pathlib import Path
import openpyxl
from localities.locality_enrichment import write_payload,digest,stable_json
from localities.drc_localities import *
# Keep the pinned source cache outside the repository.
parser=argparse.ArgumentParser(description='Rebuild pinned DRC priority projections from the source cache described in country README. Requires openpyxl for intake only.')
parser.add_argument('--source-dir',required=True,type=Path)
parser.add_argument('--apply',action='store_true',required=True,help='Explicitly authorize rewriting the CD source-separated projections')
args=parser.parse_args()
if not __debug__:raise RuntimeError('intake requires assertions enabled')
D=args.source_dir.resolve();f=REGISTRY;m=f/'metadata.json';meta=json.loads(m.read_text());p={}
def store(n,data):meta['files'][n]=write_payload(f/n,data)
def receipt(path,url):return {'url':url,'bytes':path.stat().st_size,'sha256':digest(path.read_bytes())}
# OCHA tabular source (the package uses COD dot P-codes; CD identifiers are source IDs).
j=json.load(open(D/'cod-ab.json'))['result'];r=next(x for x in j['resources'] if x['format']=='XLSX')
w=openpyxl.load_workbook(D/r['name'],read_only=True);h=[]
for i in range(5):
 vals=w[f'cod_admin{i}'].values;headers=next(vals)
 for x in vals:
  a=dict(zip(headers,x))
  h.append({'level':i,'kind':HEALTH_TYPES[i],'pcode':a[f'adm{i}_pcode'],'name':a[f'adm{i}_name'],'source_id':a[f'adm{i}_srcid'],'parent_pcode':a.get(f'adm{i-1}_pcode'),'raw_type':a[f'adm{i}_type']})
assert len(h)==1+26+165+519+9566
store('drc-ocha-health-hierarchy.json.gz',h);by,index=index_health(h)
p['ocha_health_hierarchy']={'package_url':'https://data.humdata.org/dataset/cod-ab-cod','source':receipt(D/r['name'],r['url']),'publisher':j['dataset_source']+'; OCHA DRC / HDX','license':'CC-BY-3.0-IGO','dataset_date':j['dataset_date'],'level_counts':[1,26,165,519,9566],'metadata_adm2_types':{'Territoire':145,'Ville':20},'xlsx_raw_type_all_null':all(x['raw_type'] is None for x in h),'pcode_note':'XLSX P-code uses COD dot namespace; CD+digits is the original source ID. Scope health/humanitarian, not full civil hierarchy. Source valid from 2026-11-26; XLSX updated 2026-12-18. Geometry not downloaded: source ZIP 333502496 bytes.'}
# GRID3 zone and area membership checks. Area fingerprints retain no separately distributed area names or boundaries, because source includes mixed potentially IPIS-derived records.
zones0=json.load(open(D/'zones-attrs.json'));areas=json.load(open(D/'areas-attrs.json'))
zones={x['zs_uid']:{k:x[k] for k in ('prov_uid','province','zs_uid','zonesante')} for x in zones0}
az=collections.Counter(x['as_uid'] for x in areas if x['as_uid'])
ah={area_tuple_hash(x) for x in areas if x['as_uid'] and az[x['as_uid']]==1}
amb={area_uid_hash(k) for k,v in az.items() if v>1}
store('drc-grid3-zone-evidence.json.gz',list(zones.values()));store('drc-grid3-area-fingerprints.json.gz',{'tuple_sha256':sorted(ah),'ambiguous_uid_sha256':sorted(amb)})
def grid_receipt(k):
 item=json.load(open(D/(k+'-arcgis.json')))['results'][0]
 return {'item_url':'https://www.arcgis.com/home/item.html?id='+item['id'],'service':item['url'],'publisher':'GRID3 / CIESIN, Columbia University / DRC MPSHP','license_info_sha256':digest(item['licenseInfo'].encode()),'source_query':'1=1'}
p['grid3_health_zone_reference']={**grid_receipt('zones'),'license':'CC-BY-4.0','count':len(zones0),'source_projection_sha256':digest((D/'zones-attrs.json').read_bytes())}
p['grid3_health_area_reference']={**grid_receipt('areas'),'license':'CC-BY-4.0 except IPIS-derived records subject to original terms','count':len(areas),'unique_nonempty_uid_fingerprints':len(ah),'ambiguous_uid_count':len(amb),'missing_uid_count':sum(not x['as_uid'] for x in areas),'source_projection_sha256':digest((D/'areas-attrs.json').read_bytes()),'scope':'non-reconstructive SHA-256 membership fingerprints only; no health-area source table or geometry redistributed'}
# Source-qualified public locality rows, exact source roster and license filtering.
spool=D/'province-spool';spool.mkdir(exist_ok=True)
for x in list(spool.glob('*.jsonl'))+list(spool.glob('*.jsonl.gz')):x.unlink()
groups={}; handles={};stat=collections.Counter();raw_types=collections.Counter();sources=collections.Counter();exclude=collections.Counter();allids=set();source_ids=set();pagehashes=[]
for pg in sorted((D/'settlement-pages').glob('*.gz')):
 raw=pg.read_bytes();pagehashes.append(digest(raw))
 for v in json.loads(gzip.decompress(raw)):
  a=v['attributes'];g=v['geometry'];oid=a['OBJECTID'];assert oid not in allids;allids.add(oid);raw_types[a['localitetype']]+=1;sources[a['source_acronym']]+=1
  assert a['grid3id'] not in source_ids;source_ids.add(a['grid3id'])
  if not a['source_acronym'] or 'IPIS' in a['source_acronym'].upper():exclude['license_ipis_or_unknown']+=1;continue
  if a['localitetype'] not in PUBLIC_TYPES:exclude['non_public_or_uncertain_locality_type']+=1;continue
  assert a['iso3']=='COD' and a['localite'].strip() and abs(a['lon']-g['x'])<1e-8 and abs(a['lat']-g['y'])<1e-8
  # Coordinates retained as actual WGS84 geometry; remove editing and unrelated fields, preserve needed IDs/labels.
  s={k:a[k] for k in ('OBJECTID','iso3','province','prov_uid','zonesante','zs_uid','airesante','as_uid','localite','localitetype','localite_alt','source_acronym','date','lat','lon','precision_','grid3id','sourceid')}
  s['lon']=g['x'];s['lat']=g['y']
  row={'source':s,'longitude':g['x'],'latitude':g['y']}
  c=candidate(row,by,index,zones,ah,amb);row['health_candidate']=c
  province=a['province']
  if province not in handles:
   path=spool/(province+'.jsonl.gz');groups[province]=path;handles[province]=gzip.open(path,'wt',encoding='utf-8')
  handles[province].write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n');stat['accepted']+=1
  for k in ('ocha_province_name_candidate','ocha_health_zone_name_candidate','ocha_health_area_name_candidate'):stat[k]+=bool(c[k])
  stat['grid3_zone_uid_tuple_verified']+=c['grid3_zone_uid_tuple_verified'];stat[c['grid3_area_uid_status']]+=1
assert sorted(allids)==json.load(open(D/'settlement-ids.json')) and len(allids)==136755
source_count=len(allids);del allids,source_ids
parts={}
for handle in handles.values():handle.close()
for i,(name,path) in enumerate(sorted(groups.items()),1):
 with gzip.open(path,'rt',encoding='utf-8') as stream:rows=[json.loads(line) for line in stream]
 fn=f'drc-grid3-settlements-{i:02d}.json.gz';store(fn,rows);parts[fn]={'province':name,'count':len(rows)}
 print('GRID3',name,len(rows),flush=True)
 del rows
p['grid3_settlements']={**grid_receipt('settlements'),'license':'CC-BY-4.0 excluding IPIS-derived records','source_count':source_count,'raw_type_counts':dict(raw_types),'raw_source_counts':dict(sources),'excluded_counts':dict(exclude),'verified_counts':dict(stat),'partitions':parts,'source_oid_roster_sha256':digest((D/'settlement-ids.json').read_bytes()),'source_page_sha256':pagehashes,'scope':'26 provinces; public named village, avenue, quartier, bloc, îlot or hameau observations only; skip ambiguous/camp/farm/mine classes. Source UID is not OCHA P-code. All civil assignments remain unverified.'}
# 2015 official budget geographic classification (factual values only, historical references).
rows=[]
for line in (D/'geo-2015.txt').read_text().splitlines():
 ms=list(re.finditer(r'(?:^\s*|[ \t]{2,})(\d{6}|\d{2})[ \t]+(?=\S)',line))
 for i,g in enumerate(ms):
  code=g[1];name=line[g.end():ms[i+1].start() if i+1<len(ms) else len(line)].strip()
  if len(code)==2:code+='0000'
  if code[2:]=='0000':kind='province'
  elif code[2:]=='0001':kind='capital_reference'
  elif code[4:]=='00':kind='territoire' if norm(name).startswith('territoire') else 'commune' if norm(name).startswith('commune') else 'ville'
  else:
   n=norm(name);kind='secteur' if n.startswith(('secteur','sectreur')) else 'commune' if n.startswith('commune') else 'chefferie' if n.startswith(('chefferie','cheffferie')) else 'ville' if n.startswith('ville') else None
   assert kind,(code,name)
  rows.append({'code':code,'name':name,'kind':kind,'type_code_level_conflict':kind=='commune' and code[4:]=='00' or kind=='ville' and code[4:]!='00'})
assert len(rows)==1596
cnt=collections.Counter(x['code'] for x in rows);ordinal=collections.Counter()
for x in rows:
 code=x['code'];ordinal[code]+=1;x['observation_id']=f'CD-budget2015:{code}:{ordinal[code]}';x['duplicate_source_code']=cnt[code]>1
 parent=None if x['kind']=='province' else code[:2]+'0000' if x['kind']=='capital_reference' or code[4:]=='00' else code[:4]+'00'
 x['parent_code']=parent;x['parent_status']='root' if parent is None else 'missing_prefix_parent' if cnt[parent]==0 else 'unique_prefix_parent' if cnt[parent]==1 else 'ambiguous_prefix_parent'
store('drc-civil-budget2015.json.gz',rows)
p['civil_budget2015']={'publisher':'Ministère du Budget, République Démocratique du Congo, Edition octobre 2015','source':receipt(D/'nomenclature.pdf','https://odep-rdc.com/wp-content/uploads/2023/12/nomenclature_budgetaire_rdc.pdf'),'scope':'Historical fiscal-geographic codes, pages 56–74; factual codes/names only, no original publication redistributed. Not present-day legal boundary inventory. Leading zeros kept; duplicate 131300 and missing 131100, and type/code conflicts 060400/060401 preserved; no corrected code invented.','count':len(rows),'kind_counts':dict(collections.Counter(x['kind'] for x in rows)),'parent_status_counts':verify_civil(rows)}
# CENI administrative names only, exclude all individual voting places/codes and personal information.
territory=sector=None;names=set();n=0;blank=0
for line in (D/'ceni-2024.txt').read_text().splitlines():
 a=re.match(r'^\s*TERRITOIRE-VILLE\s*:\s*(.+)',line)
 if a:territory=a[1].strip();sector=None
 a=re.match(r'^\s*Secteur/Chefferie/Com\s*:\s*(.+)',line)
 if a:sector=a[1].strip()
 a=re.match(r'^\s*\d+\s+(.+?)\s+\d\s+\d{3}\s+\d{3}\b',line)
 if a:
  n+=1;name=a[1].strip()
  if name:names.add((territory,sector,name))
  else:blank+=1
ceni=[{'province':{'MASI-MANIMBA':'Kwilu','YAKOMA':'Nord-Ubangi'}[t],'territory':t,'sector_chiefdom_commune':s,'groupement_quartier':g,'current_boundary_verified':False} for t,s,g in sorted(names)]
store('drc-ceni-groupements2024.json.gz',ceni)
p['ceni_groupements2024']={'source':receipt(D/'ceni-2024.pdf','https://www.ceni.cd/sites/default/files/2024-11/CARTOGRAPHIE_BVD_MASI_YAKOMA_CORRIGEE_28_11_24%20%281%29.pdf'),'publisher':'Commission Électorale Nationale Indépendante; 2024 corrected cartography','scope':'Only factual administrative name tuples from two territories. No polling locations, site codes, voting records or individual data included. Province labels cross-checked against 2015 budget geography; not complete national register.','extracted_table_rows':n,'blank_groupement_rows':blank,'count':len(ceni),'territories':2}
# RGC 2017 source shapefile. Ellipsoidal World Mercator inverse, preserve historical civil hierarchy labels and old P-code strings.
from collections import Counter
z=zipfile.ZipFile(D/'rgc-localite.zip');stem='Localite_p';prj=z.read(stem+'.prj').decode();assert 'World_Mercator' in prj and '6378137.0,298.257223563' in prj
cpg=z.read(stem+'.CPG').decode().strip();print('RGC CPG',cpg,flush=True)
encoding='utf-8' if 'UTF' in cpg.upper() else 'cp1252'
rgc=[];rs=Counter();excluded=Counter()
with z.open(stem+'.dbf') as db,z.open(stem+'.shp') as sh:
 header=db.read(32);n,hl,rl=struct.unpack_from('<IHH',header,4);fields=db.read(hl-32);desc=[]
 for i in range(0,len(fields)-1,32):
  part=fields[i:i+32];desc.append((part[:11].split(b'\0')[0].decode('ascii','replace'),part[16]))
 shh=sh.read(100);assert struct.unpack_from('<i',shh,32)[0]==1
 for srcrow in range(1,n+1):
  rec=db.read(rl);rh=sh.read(8);num,length=struct.unpack('>2i',rh);b=sh.read(length*2);assert num==srcrow and len(rec)==rl
  if rec[:1]==b'*':excluded['deleted_dbf']+=1;continue
  off=1;data={}
  for k,l in desc:
   data[k]=rec[off:off+l].strip(b' \x00').decode(encoding,'replace');off+=l
  typ=struct.unpack_from('<i',b)[0]
  if typ!=1:excluded['nonpoint']+=1;continue
  x,y=struct.unpack_from('<2d',b,4)
  if not math.isfinite(x) or not math.isfinite(y) or abs(x)>5e6 or abs(y)>3e6:excluded['invalid_projected_coordinate_sentinel']+=1;continue
  lon,lat=world_mercator_inverse(x,y)
  if not (11<=lon<=32 and -15<=lat<=6):excluded['coordinate_outside_sanity_bbox']+=1;continue
  name=data['NOM1'].strip()
  if not name or '\ufffd' in name:excluded['name_missing_or_decode_error']+=1;continue
  a={'source_projected_x':x,'source_projected_y':y,'source_row':srcrow,'name':name,'alternate_name':data['NOM2'],'legacy_pcode':data['PCODE'],'legacy_groupement_code':data['CODE_GRPT'],'province':data['Province'],'territory':data['TERRITOIRE'],'collectivity':data['COLLECTIV'],'groupement':data['GROUPEMENT'],'longitude':round(lon,7),'latitude':round(lat,7),'source_date':data['MODIF'],'current_civil_assignment_verified':False}
  rgc.append(a);rs['accepted']+=1
  for k in ('province','territory','collectivity','groupement'):rs[k+'_present']+=bool(a[k])
assert len(rgc)+sum(excluded.values())==n==30272
store('drc-rgc-localites2017.json.gz',rgc)
p['rgc_localites']={'source':receipt(D/'rgc-localite.zip','https://data.humdata.org/dataset/609a58ef-f2fa-44e2-87f0-6e46dac4d45a/resource/673bb25c-5979-4d3f-91c2-826e318f457f/download/localite.zip'),'license':'ODbL-1.0','publisher':'Référentiel Géographique Commun (RGC) via HDX','scope':'2017 Localite_p shapefile snapshot; legacy civil labels, codes preserved without current attribution. 2010 Localite layer not combined to avoid overlap. Original World Mercator / WGS84 ellipsoid inverted to geographic degrees; no spatial join. Source rows preserve original record indexes, not canonical IDs.','source_count':n,'excluded_counts':dict(excluded),'verified_counts':dict(rs),'coordinate_method':'EPSG:3395 inverse ellipsoid; shape point coordinates, round to 7 decimals'}
pc=collections.Counter(x['legacy_pcode'] for x in rgc if x['legacy_pcode'] and x['legacy_pcode']!='0')
p['rgc_localites']['legacy_code_audit']={'nonempty_unique_code_values':len(pc),'duplicate_code_values':sum(v>1 for v in pc.values()),'rows_with_duplicate_codes':sum(v for v in pc.values() if v>1),'missing_or_zero_code_rows':sum(not x['legacy_pcode'] or x['legacy_pcode']=='0' for x in rgc)}
p['source_gaps']={'civil_hierarchy_reference':'https://unstats.un.org/unsd/ungegn/sessions/2nd_session_2021/documents/GEGN.2_2021_CRP103_4b_attachment_STRUCTURE_TERRITORIALE.pdf','civil_current_admin4':'No nationally complete licensed civil ADM4 polygon verified. CENI provides sampled factual name tuples, RGC historical source labels. Do not use COD-AB health areas as civil Groupements.','geoBoundaries':'ADM1 2017 OSM ODbL, ADM2 2019 RGC/OCHA CC BY IGO; ADM3-5 endpoints returned 404; no geometry imported.','settlement_extent':'GRID3 v4.0 extents separate CC BY-SA reference; not used for named civil assignment','legal_schema':{'Province':['Territoire','Ville'],'Territoire':['Secteur','Chefferie','Commune rurale'],'Ville':['Commune urbaine'],'Secteur':['Groupement'],'Chefferie':['Groupement'],'Commune rurale':['Quartier','Groupement incorporé'],'Commune urbaine':['Quartier','Groupement incorporé'],'Groupement':['Village'],'Groupement incorporé':['Village'],'Quartier':['Rue']}}
meta['priority_sources']=p
del h, by, index, areas, zones0, rows, a, w
links,comparison=rgc_candidates(f,meta,rgc,ceni)
store('drc-rgc-grid3-candidates.json.gz',links)
p['rgc_grid3_corroboration']={'license':'ODbL-1.0 (RGC) with GRID3 CC-BY-4.0 attribution','counts':comparison,'scope':'Exact normalized main GRID3 name against RGC main/alternate, same explicit province, geodesic distance <= 2000 metres and unique source row. Historical RGC candidates only, never official assignment. CENI comparison uses exact four-part province/territory/collectivity/groupement label tuple.'}
m.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
print('SUMMARY',stat,exclude,rs,'civil',p['civil_budget2015']['count'],p['civil_budget2015']['parent_status_counts'],'CENI',len(ceni),flush=True)
del rgc, links
print(verify_drc(f,meta),flush=True)
