import json
from pathlib import Path
import unittest
from localities import country
from localities.locality_enrichment import REGISTRY, verify_overlay, read_payload

class EnrichmentTests(unittest.TestCase):
    def test_quality_queue_complete(self):
        q=json.loads((REGISTRY/'quality-queue.json').read_text())
        self.assertEqual(q['country_count'],88)
        self.assertEqual(len({r['code'] for r in q['countries']}),88)
        self.assertEqual({p.name for p in (REGISTRY/'countries').iterdir()},{r['code'] for r in q['countries']})
        self.assertEqual(q['hot_status_counts'],{'passed':81,'deferred_size':6,'failed':1})
        self.assertEqual(q['hot_totals']['named_public_points'],722961)
        for row in q['countries']:
            code=row['code'];f=REGISTRY/'countries'/code;m=json.loads((f/'metadata.json').read_text())
            self.assertEqual(row['geonames'],m['geonames'])
            self.assertEqual(row['hot_status'],m['hotosm']['status'])
            self.assertFalse(m['deliverability_verified'])
            self.assertFalse(m['national_completeness_verified'])
            for filename,info in m['files'].items():
                if filename.endswith('.gz'):
                    read_payload(f/filename,info)
    def test_eh_source_replay_and_no_ma_merge(self):
        f=REGISTRY/'countries'/'EH'
        r=verify_overlay(f,f/'metadata.json','EH')
        self.assertEqual(r['hotosm_points'],77)
        m=json.loads((f/'metadata.json').read_text())
        self.assertEqual(m['hotosm']['corroboration']['no_name_near_candidate'],53)
        self.assertEqual(m['hotosm']['alpha3'],'ESH')
        self.assertEqual(country.inspect_country('MA')['country'],'MA')
    def test_priority_crosswalk_and_nigeria(self):
        for code,key,value in [('CR','canton_changes',3),('NG','ocha_wards',714)]:
            f=REGISTRY/'countries'/code
            r=verify_overlay(f,f/'metadata.json',code)
            self.assertEqual(r['priority_sources'][key],value)
    def test_integrated_country_adapter(self):
        r=country.verify_country('EH')
        self.assertEqual(r['status'],'passed',r)
        x=next(e for e in r['layers'] if e['id']=='locality-enrichment-20261223')
        self.assertEqual(x['row_integrity'],'passed')
        self.assertEqual(x['hotosm_points'],77)
