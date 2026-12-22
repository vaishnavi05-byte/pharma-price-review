"""Checks for the public release. Run via python -m unittest discover -s tests -v."""
import base64
import gzip
import json
from pathlib import Path
import re
import sys
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import model
import quantities
import validate


class PortfolioTests(unittest.TestCase):
    def test_independent_scoring(self):
        validate.validate()

    def test_missing_outcomes(self):
        df=validate.read(ROOT/'results/signals.csv')
        self.assertEqual(df.outcome.value_counts().to_dict(),
                         {'Elevated':2669, 'Below threshold':324, 'Open':129, 'Unavailable':1})
        self.assertTrue((df.outcome.eq('Open')==df.review_date.eq('2025-12-31')).all())
        self.assertTrue((df.confirmed_usd.isna()==df.later.isna()).all())

    def test_sparse_round(self):
        df=validate.read(ROOT/'results/rounds.csv')
        july=df[df.review_date=='2025-07-16']
        self.assertEqual(len(july),9)
        self.assertTrue(july.reviewed.eq(1).all())

    def test_no_hidden_weight_change(self):
        d=validate.read(ROOT/'data/processed/basket.csv')
        self.assertTrue((d.anchor_scripts<=d.scripts).all())
        self.assertEqual(d.packages.sum(),15727)
        self.assertTrue((d['fills']>0).all())
        self.assertAlmostEqual(d['fills'].sum(),10000)

    def test_quantity_sensitivity(self):
        summary, shortlist = quantities.evaluate()
        self.assertTrue(summary.reviews.eq(111).all())
        self.assertEqual(summary.possible_usd.nunique(), 1)
        self.assertEqual(shortlist.list_membership.value_counts().to_dict(),
                         {'Both': 8, 'Rx mix only': 2, 'Unit mix only': 2})
        self.assertEqual(summary.coverage_pct.round(2).tolist(), [25.48, 21.32, 11.52, 5.26])
        self.assertEqual(set(shortlist.loc[shortlist.impact_rank <= 10, 'ndc']),
                         set(validate.read(ROOT/'results/queue.csv').ndc))

    def test_power_query_payloads(self):
        for name,(csvname,cols) in model.tables.items():
            tmdl=(model.MODEL/f'definition/tables/{name}.tmdl').read_text(encoding='utf-8')
            encoded=tmdl.split('Packed = Text.Combine({')[1].split('}),')[0]
            content=gzip.decompress(base64.b64decode(''.join(re.findall('"([^"]+)"',encoded))))
            self.assertEqual(content.replace(b'\r\n',b'\n'),(ROOT/f'results/{csvname}.csv').read_bytes().replace(b'\r\n',b'\n'))
            for field in cols:
                self.assertIn('sourceColumn: '+field[0],tmdl)

    def test_power_bi_structure(self):
        def inspect(v):
            if isinstance(v,dict):
                for kind in ('Column','Measure'):
                    if kind in v:
                        f=v[kind]
                        t=f['Expression']['SourceRef']['Entity']
                        fields=[col[1] for col in model.tables[t][1]] if kind=='Column' else model.measures[t]
                        self.assertIn(f['Property'],fields)
                for sub in v.values():inspect(sub)
            if isinstance(v,list):
                for sub in v:inspect(sub)
        pages=model.REPORT/'definition/pages'
        meta=json.loads((pages/'pages.json').read_text())
        self.assertEqual(len(meta['pageOrder']),3)
        for name in meta['pageOrder']:
            vpaths=list((pages/name).glob('visuals/*/visual.json'))
            self.assertGreaterEqual(len(vpaths),9)
            for path in vpaths:
                v=json.loads(path.read_text())
                inspect(v)
                box=v['position']
                self.assertLessEqual(box['x']+box['width'],1360)
                self.assertLessEqual(box['y']+box['height'],800)

    def test_saved_desktop_report(self):
        path=model.BI/'QuoteReview.pbix'
        self.assertTrue(path.is_file())
        with zipfile.ZipFile(path) as z:
            self.assertIn('DataModel',z.namelist())
            self.assertTrue('Report/Layout' in z.namelist() or
                            any('definition/pages/' in f for f in z.namelist()))
            self.assertIsNone(z.testzip())


if __name__=='__main__':
    unittest.main()
