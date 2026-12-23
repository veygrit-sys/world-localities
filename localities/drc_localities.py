"""DRC source-specific civil and health hierarchy; no automatic legal assignment."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import math
import re
import unicodedata
import json
from pathlib import Path
from .locality_enrichment import read_payload, digest, stable_json, distance

REGISTRY=Path(__file__).resolve().parents[1]/'registries/locality-enrichment/countries/CD'
PUBLIC_TYPES={'Village','Avenue','Quaŕtier','Bloc','Îlot','Hameau'}
CIVIL_TYPES={'province','territoire','ville','commune','secteur','chefferie','capital_reference'}
HEALTH_TYPES=['country','province','humanitarian_territory_city','health_zone','health_area']

def world_mercator_inverse(x,y):
    """EPSG:3395 / WGS84 ellipsoidal inverse; reject missing/extreme sentinel."""
    if not math.isfinite(x) or not math.isfinite(y) or abs(x)>5e6 or abs(y)>3e6:
        raise ValueError('invalid projected coordinate')
    a=6378137.;e=0.08181919084262149;t=math.exp(-y/a);phi=math.pi/2-2*math.atan(t)
    for _ in range(15):
        new=math.pi/2-2*math.atan(t*((1-e*math.sin(phi))/(1+e*math.sin(phi)))**(e/2))
        if abs(new-phi)<1e-13:break
        phi=new
    return math.degrees(x/a),math.degrees(phi)

def norm(value):
    return ' '.join(re.findall(r'[^\W_]+', ''.join(c for c in unicodedata.normalize('NFKD',str(value or '').casefold()) if not unicodedata.combining(c)), re.UNICODE))

def area_uid_hash(uid):
    return digest(stable_json(uid))

def area_tuple_hash(r):
    return digest(stable_json([r.get(k) for k in ('as_uid','prov_uid','province','zs_uid','zonesante','airesante')]))

def zone_tuple(r):
    return tuple(r.get(k) for k in ('prov_uid','province','zs_uid','zonesante'))

def index_health(rows):
    by={r['pcode']:r for r in rows}
    def name_at(row,l):
        while row['level']>l:row=by[row['parent_pcode']]
        return norm(row['name'])
    index=defaultdict(list)
    for r in rows:
        level=r['level']
        if level==1:key=(1,norm(r['name']))
        elif level==3:key=(3,name_at(r,1),norm(r['name']))
        elif level==4:key=(4,name_at(r,1),name_at(r,3),norm(r['name']))
        else:continue
        index[key].append(r['pcode'])
    return by,index

def one(index,key):
    ids=index.get(key,[])
    return ids[0] if len(ids)==1 else None

def candidate(r, by, index, zones, area_hashes, ambiguous_area_uids):
    a=r['source']; province=norm(a['province']); zone=norm(a['zonesante']); area=norm(a['airesante'])
    zone_uid_ok=bool(a['zs_uid'] in zones and zone_tuple(zones[a['zs_uid']])==zone_tuple(a))
    uid=a.get('as_uid')
    if not uid:area_status='missing_uid'
    elif area_uid_hash(uid) in ambiguous_area_uids:area_status='ambiguous_uid'
    elif area_tuple_hash(a) in area_hashes:area_status='exact_uid_tuple'
    else:area_status='uid_tuple_not_verified'
    p=one(index,(1,province))
    z=one(index,(3,province,zone)) if zone_uid_ok and p else None
    h=one(index,(4,province,zone,area)) if z and area_status=='exact_uid_tuple' and area else None
    if h and by[h]['parent_pcode']!=z:h=None
    return {'grid3_zone_uid_tuple_verified':zone_uid_ok,'grid3_area_uid_status':area_status,
            'ocha_province_name_candidate':p,'ocha_health_zone_name_candidate':z,
            'ocha_health_area_name_candidate':h,
            'ocha_humanitarian_territory_city_candidate':by[z]['parent_pcode'] if z else None,
            'civil_assignment':None,'method':'unique_normalized_hierarchical_name_candidate; source UID verified against GRID3 v10; not P-code equality or spatial join'}

def verify_civil(rows):
    by=defaultdict(list)
    for r in rows:
        if r['kind'] not in CIVIL_TYPES or not re.fullmatch(r'\d{6}',r['code']) or not r['name'].strip():raise ValueError('invalid budget geography observation')
        if r['type_code_level_conflict'] != (r['kind']=='commune' and r['code'][4:]=='00' or r['kind']=='ville' and r['code'][4:]!='00'):raise ValueError('type/code conflict flag differs')
        by[r['code']].append(r)
    seen=set();status=Counter()
    for r in rows:
        code=r['code']; ident=r['observation_id']
        if ident in seen:raise ValueError('duplicate civil observation identity')
        seen.add(ident)
        if r['kind']=='province':parent=None
        elif r['kind']=='capital_reference' or code[4:]=='00':parent=code[:2]+'0000'
        else:parent=code[:4]+'00'
        expected='root' if parent is None else 'unique_prefix_parent' if len(by.get(parent,[]))==1 else 'missing_prefix_parent' if parent not in by else 'ambiguous_prefix_parent'
        if r['parent_code']!=parent or r['parent_status']!=expected or r['duplicate_source_code']!=(len(by[code])>1):raise ValueError('civil prefix/duplicate evidence differs')
        status[expected]+=1
    return dict(status)

def payload(folder,meta,name):return read_payload(folder/name,meta['files'][name])

def rgc_candidates(folder,meta,rgc,ceni):
    """Name+province+2 km candidates only. Never copy legacy civil affiliation to GRID3."""
    lookup=defaultdict(list)
    for r in rgc:
        if norm(r['province']):
            for label in {norm(r['name']),norm(r['alternate_name'])}-{''}:
                lookup[(norm(r['province']),label)].append(r)
    cnt=Counter();links=[]
    for name in meta['priority_sources']['grid3_settlements']['partitions']:
        for g in payload(folder,meta,name):
            a=g['source'];near=[]
            for r in lookup.get((norm(a['province']),norm(a['localite'])),[]):
                d=distance((g['latitude'],g['longitude']),(r['latitude'],r['longitude']))
                if d<=2000:near.append((r,d))
            if len(near)==1:
                r,d=near[0];links.append({'grid3id':a['grid3id'],'rgc_source_row':r['source_row'],'distance_m':round(d,1)})
                cnt['unique_name_province_near']+=1;cnt['unique_with_legacy_territory']+=bool(r['territory']);cnt['unique_with_legacy_groupement']+=bool(r['groupement'])
            elif near:cnt['ambiguous_near']+=1
            else:cnt['no_near']+=1
    # Verify independent CENI tuples using all four explicit civil names, not coordinates.
    ceni_keys={(norm(r['province']),norm(r['territory']),norm(r['sector_chiefdom_commune']),norm(r['groupement_quartier'])) for r in ceni}
    ceni_matches=sorted(r['source_row'] for r in rgc if (norm(r['province']),norm(r['territory']),norm(r['collectivity']),norm(r['groupement'])) in ceni_keys)
    cnt['rgc_ceni_exact_civil_tuple']=len(ceni_matches)
    return {'grid3_rgc_candidates':links,'rgc_ceni_tuple_candidates':ceni_matches},dict(cnt)

def verify_drc(folder,meta):
    p=meta['priority_sources']; h=payload(folder,meta,'drc-ocha-health-hierarchy.json.gz')
    levels=defaultdict(dict);source_ids=set()
    for r in h:
        l=r['level'];code=r['pcode'];sid=r['source_id']
        if not 0<=l<=4 or r['kind']!=HEALTH_TYPES[l] or code in levels[l] or sid in source_ids or not r['name'] or not re.fullmatch(r'COD(?:\.\d{3}){'+str(l)+'}',code):raise ValueError('invalid OCHA namespace/identity')
        if l and (r['parent_pcode'] not in levels[l-1] or code.rsplit('.',1)[0]!=r['parent_pcode']):raise ValueError('invalid OCHA parent')
        if l and l>1 and not sid.startswith(levels[l-1][r['parent_pcode']]['source_id']):raise ValueError('source ID prefix differs')
        if l and not re.fullmatch(r'CD\d{'+str(l*2)+'}',sid):raise ValueError('invalid raw health ID')
        levels[l][code]=r;source_ids.add(sid)
    if [len(levels[i]) for i in range(5)]!=[1,26,165,519,9566]:raise ValueError('OCHA count mismatch')
    by,index=index_health(h)
    z=payload(folder,meta,'drc-grid3-zone-evidence.json.gz');zones={r['zs_uid']:r for r in z}
    if len(z)!=519 or len(zones)!=519:raise ValueError('GRID3 zone evidence count')
    a=payload(folder,meta,'drc-grid3-area-fingerprints.json.gz')
    ah=set(a['tuple_sha256']);amb=set(a['ambiguous_uid_sha256'])
    if any(not re.fullmatch(r'[0-9a-f]{64}',x) for x in ah|amb) or len(ah)!=len(a['tuple_sha256']) or len(amb)!=len(a['ambiguous_uid_sha256']):raise ValueError('invalid fingerprint evidence')
    count=Counter();ids=set();oids=set();provinces=set()
    for name,part in p['grid3_settlements']['partitions'].items():
        rows=payload(folder,meta,name)
        if len(rows)!=part['count'] or any(r['source']['province']!=part['province'] for r in rows):raise ValueError('GRID3 province partition mismatch')
        for r in rows:
            s=r['source'];oid=s['OBJECTID'];gid=s['grid3id']
            if oid in oids or not gid or gid in ids or s['iso3']!='COD' or s['localitetype'] not in PUBLIC_TYPES or not s['localite'].strip() or not s['source_acronym'] or 'IPIS' in s['source_acronym'].upper() or not (11<=r['longitude']<=32 and -15<=r['latitude']<=6):raise ValueError('invalid settlement observation')
            if r['longitude']!=s['lon'] or r['latitude']!=s['lat']:raise ValueError('settlement geometry/attribute differs')
            result=candidate(r,by,index,zones,ah,amb)
            if result!=r['health_candidate']:raise ValueError('DRC candidate replay differs')
            if result['civil_assignment'] is not None:raise ValueError('health inferred as civil')
            ids.add(gid);oids.add(oid);provinces.add(s['province']);count['accepted']+=1
            for k in ('ocha_province_name_candidate','ocha_health_zone_name_candidate','ocha_health_area_name_candidate'):count[k]+=bool(result[k])
            count['grid3_zone_uid_tuple_verified']+=result['grid3_zone_uid_tuple_verified']
            count[result['grid3_area_uid_status']]+=1
    if len(provinces)!=26 or dict(count)!=p['grid3_settlements']['verified_counts'] or count['accepted']+sum(p['grid3_settlements']['excluded_counts'].values())!=p['grid3_settlements']['source_count']:raise ValueError('GRID3 settlement summary differs')
    civil=payload(folder,meta,'drc-civil-budget2015.json.gz')
    civil_status=verify_civil(civil)
    if len(civil)!=p['civil_budget2015']['count'] or civil_status!=p['civil_budget2015']['parent_status_counts']:raise ValueError('civil code summary differs')
    ceni=payload(folder,meta,'drc-ceni-groupements2024.json.gz')
    if len(ceni)!=p['ceni_groupements2024']['count'] or len({(x['territory'],x['sector_chiefdom_commune'],x['groupement_quartier']) for x in ceni})!=len(ceni) or any(not all(x[k] for k in ('territory','sector_chiefdom_commune','groupement_quartier','province')) or x['current_boundary_verified'] is not False for x in ceni):raise ValueError('invalid CENI evidence')
    result={'ocha_provinces':26,'ocha_humanitarian_territory_cities':165,'ocha_health_zones':519,'ocha_health_areas':9566,'grid3_points':len(ids),'grid3_health_area_candidates':count['ocha_health_area_name_candidate'],'historic_civil_codes':len(civil),'ceni_groupement_observations':len(ceni)}
    if 'rgc_localites' in p:
        r=payload(folder,meta,'drc-rgc-localites2017.json.gz'); s=set();cnt=Counter()
        for x in r:
            if x['source_row'] in s or not x['name'] or not (11<=x['longitude']<=32 and -15<=x['latitude']<=6) or x['current_civil_assignment_verified'] is not False:raise ValueError('invalid RGC locality record')
            lon,lat=world_mercator_inverse(x['source_projected_x'],x['source_projected_y'])
            if round(lon,7)!=x['longitude'] or round(lat,7)!=x['latitude']:raise ValueError('RGC coordinate conversion replay differs')
            s.add(x['source_row']);cnt['accepted']+=1;cnt['territory_present']+=bool(x['territory']);cnt['collectivity_present']+=bool(x['collectivity']);cnt['groupement_present']+=bool(x['groupement']);cnt['province_present']+=bool(x['province'])
        if dict(cnt)!=p['rgc_localites']['verified_counts']:raise ValueError('RGC summary differs')
        pc=Counter(x['legacy_pcode'] for x in r if x['legacy_pcode'] and x['legacy_pcode']!='0')
        code_counts={'nonempty_unique_code_values':len(pc),'duplicate_code_values':sum(v>1 for v in pc.values()),'rows_with_duplicate_codes':sum(v for v in pc.values() if v>1),'missing_or_zero_code_rows':sum(not x['legacy_pcode'] or x['legacy_pcode']=='0' for x in r)}
        if code_counts!=p['rgc_localites']['legacy_code_audit']:raise ValueError('RGC historical code audit differs')
        result['historic_rgc_localities']=len(r)
        if 'rgc_grid3_corroboration' in p:
            links,summary=rgc_candidates(folder,meta,r,ceni)
            if summary!=p['rgc_grid3_corroboration']['counts'] or links!=payload(folder,meta,'drc-rgc-grid3-candidates.json.gz'):
                raise ValueError('RGC/GRID3/CENI candidate replay differs')
            result['rgc_grid3_unique_candidates']=summary['unique_name_province_near']
            result['rgc_ceni_exact_tuple_candidates']=summary['rgc_ceni_exact_civil_tuple']
    return result

def search_grid(folder,meta,name,province,zone=None):
    """Exact label + province, optional explicit health-zone; no implied civil territory."""
    if not norm(name) or not norm(province):raise ValueError('name and province required')
    matches=[]
    for file,part in meta['priority_sources']['grid3_settlements']['partitions'].items():
        if norm(part['province'])!=norm(province):continue
        for r in payload(folder,meta,file):
            a=r['source']
            if norm(a['province'])==norm(province) and norm(name) in {norm(a['localite']),norm(a.get('localite_alt'))} and (not zone or norm(a['zonesante'])==norm(zone)):matches.append(r)
    return {'status':'unique_candidate' if len(matches)==1 else 'ambiguous' if matches else 'not_found','count':len(matches),'matches':matches[:100], 'civil_assignment_verified':False}

def search_rgc(folder,meta,name,province,territory,groupement=None):
    """Require province and territory as civil context; return historical candidates only."""
    if not all(norm(v) for v in (name,province,territory)):raise ValueError('name, province and territory required')
    matches=[]
    for r in payload(folder,meta,'drc-rgc-localites2017.json.gz'):
        if norm(name) not in {norm(r['name']),norm(r['alternate_name'])}:continue
        if norm(r['province'])!=norm(province) or norm(r['territory'])!=norm(territory):continue
        if groupement and norm(r['groupement'])!=norm(groupement):continue
        matches.append(r)
    return {'status':'unique_historical_candidate' if len(matches)==1 else 'ambiguous' if matches else 'not_found','count':len(matches),'matches':matches[:100],'civil_assignment_verified':False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=('verify','search','search-rgc'));p.add_argument('--name');p.add_argument('--province');p.add_argument('--health-zone');p.add_argument('--territory');p.add_argument('--groupement');a=p.parse_args();m=json.loads((REGISTRY/'metadata.json').read_text())
    result=verify_drc(REGISTRY,m) if a.command=='verify' else search_rgc(REGISTRY,m,a.name,a.province,a.territory,a.groupement) if a.command=='search-rgc' else search_grid(REGISTRY,m,a.name,a.province,a.health_zone)
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
