"""Source-specific administrative evidence for Costa Rica and Nigeria."""
from collections import Counter
from pathlib import Path
import json
import re
from .locality_enrichment import read_payload

def verify_priority(folder, meta):
    """Check exact namespace, cardinality, parent links and source coverage limits."""
    code=meta['code']
    if code=='CR':
        p=meta['priority_sources']['canton_crosswalk']
        rows=read_payload(folder/'canton-crosswalk.json.gz',meta['files']['canton-crosswalk.json.gz'])
        expected={'20306':{'21601','21602','21603'},'60109':{'61201'},'60702':{'61301'}}
        if p['scope']!='three documented canton creations; not a full historical national crosswalk':
            raise ValueError('invalid crosswalk scope')
        if {r['old_district_code']: {t['district_code'] for t in r['targets']} for r in rows}!=expected or len(rows)!=3:
            raise ValueError('Costa Rica historical crosswalk differs')
        for r in rows:
            if r['automatic_address_reassignment'] is not False or r['old_canton_code']!=r['old_district_code'][:3]:
                raise ValueError('unsafe historical reassignment')
            if any(t['canton_code']!=t['district_code'][:3] for t in r['targets']):
                raise ValueError('district target hierarchy differs')
            if r['relation']!=('split' if len(r['targets'])>1 else 'promoted_district'):
                raise ValueError('historical relation differs')
        return {'canton_changes':len(rows),'district_target_codes':sum(len(r['targets']) for r in rows)}
    if code=='CD':
        from .drc_localities import verify_drc
        return verify_drc(folder,meta)
    if code!='NG': raise ValueError('unsupported priority code')
    p=meta['priority_sources']
    cod=read_payload(folder/'ocha-cod-ab.json.gz',meta['files']['ocha-cod-ab.json.gz'])
    levels={i:{} for i in range(4)}
    for row in cod:
        level=row['level']; key=row['pcode']
        if key in levels[level] or not key.startswith('NGA') or not row['name']:
            raise ValueError('duplicate or invalid COD-AB code')
        levels[level][key]=row
    if [len(levels[i]) for i in range(4)]!=[1,37,774,1423]:
        raise ValueError('COD-AB layer counts differ')
    placeholders=0
    for i in (1,2,3):
        for row in levels[i].values():
            parent=row['parent_pcode']
            if parent not in levels[i-1]:raise ValueError('dangling COD parent')
            if i==3:
                placeholder=(row['pcode']==parent)
                if placeholder!=row['adm2_placeholder']:raise ValueError('invalid placeholder status')
                placeholders+=placeholder
    if placeholders!=709 or len(levels[3])-placeholders!=714:
        raise ValueError('COD actual ward/placeholder count differs')
    wards=read_payload(folder/'grid3-wards.json.gz',meta['files']['grid3-wards.json.gz'])
    if len(wards)!=p['grid3_wards']['count'] or len({r['OBJECTID'] for r in wards})!=len(wards) or any(r['iso3']!='NGA' or not all(r[k] for k in ('state','lga','ward')) for r in wards):
        raise ValueError('invalid GRID3 ward source identities')
    if len({r['state'] for r in wards})!=37 or len({(r['state'],r['lga']) for r in wards})!=774:
        raise ValueError('GRID3 operational hierarchy differs')
    sites=read_payload(folder/'grid3-lagos-settlements.json.gz',meta['files']['grid3-lagos-settlements.json.gz'])
    if len(sites)!=p['grid3_lagos_settlements']['count'] or len({r['attributes']['FID'] for r in sites})!=len(sites):
        raise ValueError('GRID3 source point count differs')
    for row in sites:
        a,g=row['attributes'],row['geometry']
        if a['statename']!='Lagos' or not a['set_name'].strip() or not (-180<=g['x']<=180 and -90<=g['y']<=90):
            raise ValueError('invalid Lagos source point')
    return {'ocha_states':37,'ocha_lgas':774,'ocha_wards':714,'ocha_adm2_placeholders':709,'grid3_operational_ward_rows':len(wards),'grid3_lagos_settlements':len(sites)}
