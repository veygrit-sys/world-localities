import json
import unittest
from localities.drc_localities import REGISTRY, payload, verify_drc, search_grid, search_rgc, norm
from localities import country

class DRCSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta=json.loads((REGISTRY/'metadata.json').read_text())
    def test_drc_verified_source_layers_and_counts(self):
        r=verify_drc(REGISTRY,self.meta)
        self.assertEqual(r['grid3_points'],125726)
        self.assertEqual(r['historic_rgc_localities'],30259)
        self.assertEqual(r['ocha_health_areas'],9566)
        self.assertEqual(r['grid3_health_area_candidates'],115426)
        self.assertEqual(r['rgc_grid3_unique_candidates'],5378)
        self.assertEqual(r['rgc_ceni_exact_tuple_candidates'],611)
    def test_health_namespace_never_civil(self):
        x=payload(REGISTRY,self.meta,'drc-ocha-health-hierarchy.json.gz')
        self.assertTrue(all(r['kind']=='health_area' for r in x if r['level']==4))
        self.assertTrue(all(r['kind']=='health_zone' for r in x if r['level']==3))
        self.assertTrue(all(r['raw_type'] is None for r in x))
        self.assertFalse(self.meta['current_official_hierarchy_verified'])
        self.assertFalse(self.meta['deliverability_verified'])
    def test_historical_duplicate_and_type_conflicts(self):
        r=payload(REGISTRY,self.meta,'drc-civil-budget2015.json.gz')
        self.assertEqual({x['name'] for x in r if x['code']=='131300'},{'Territoire de DILOLO','Territoire de LUBUDI'})
        self.assertEqual({x['code'] for x in r if x['type_code_level_conflict']},{'060400','060401'})
        self.assertEqual(sum(x['parent_status']=='missing_prefix_parent' for x in r),11)
    def test_scoped_lookup_no_automatic_assignment(self):
        x=search_grid(REGISTRY,self.meta,'Mpungue','Haut-Lomami','Kayamba')
        self.assertGreaterEqual(x['count'],1)
        self.assertFalse(x['civil_assignment_verified'])
        self.assertTrue(all(m['health_candidate']['civil_assignment'] is None for m in x['matches']))
        r=search_rgc(REGISTRY,self.meta,'Mpene','Kwilu','Bagata')
        self.assertGreaterEqual(r['count'],1)
        self.assertFalse(r['civil_assignment_verified'])
        with self.assertRaises(ValueError):search_rgc(REGISTRY,self.meta,'Mpene','Kwilu','')
    def test_ceni_only_administrative_tuple(self):
        r=payload(REGISTRY,self.meta,'drc-ceni-groupements2024.json.gz')
        self.assertEqual(len(r),118)
        self.assertEqual({x['territory'] for x in r},{'MASI-MANIMBA','YAKOMA'})
        self.assertTrue(all(set(x)=={'province','territory','sector_chiefdom_commune','groupement_quartier','current_boundary_verified'} for x in r))
