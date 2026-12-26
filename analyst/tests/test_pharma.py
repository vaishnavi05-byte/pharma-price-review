"""Offline procurement parity and question checks. Run with unittest discovery."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pharma_analysis as pharma
from build_pharma import PROJECT, build, rows


class ProcurementTests(unittest.TestCase):
    @unittest.skipUnless((PROJECT/'results').is_dir(), 'Companion procurement project unavailable')
    def test_snapshot_matches_sources(self):
        self.assertEqual(pharma.DATA, build())
        web = (PROJECT / 'web/data.js').read_text(encoding='utf-8').strip()
        self.assertEqual(pharma.DATA, json.loads(web.removeprefix('window.PHARMA_DATA=').removesuffix(';')))

    @unittest.skipUnless((PROJECT/'results').is_dir(), 'Companion procurement project unavailable')
    def test_all_sql_results(self):
        for source in ('comparison', 'rounds'):
            for row in rows(source):
                dates = [row['review_date']] if 'review_date' in row else pharma.DAYS[:-1]
                stats = pharma.score(dates, int(row['capacity']), pharma.RULES.index(row['rule']))
                self.assertEqual(stats['reviews'], int(row.get('reviews', row.get('reviewed'))))
                self.assertEqual(stats['elevated'], int(row['elevated']))
                self.assertAlmostEqual(stats['captured'], float(row['captured_usd']), delta=.0001)
                self.assertAlmostEqual(stats['pool'], float(row['possible_usd']), delta=.0001)
                self.assertAlmostEqual(stats['pct'], float(row['coverage_pct']), delta=.005)
                if 'hit_pct' in row:
                    self.assertAlmostEqual(stats['hit'], float(row['hit_pct']), delta=.005)

    def test_examples(self):
        for goal, prompts in pharma.PROMPTS.items():
            for prompt in prompts:
                with self.subTest(goal=goal, prompt=prompt):
                    result = pharma.analyse(goal, prompt)
                    self.assertTrue(result['summary'] and result['findings'] and result['followups'])
                    for finding in result['findings']:
                        self.assertTrue(finding['answer'] and finding['note'] and finding['title'])
                        self.assertLessEqual(len(finding['rows']), 30)
                    json.dumps(result, allow_nan=False)

    def test_custom_limits_and_date(self):
        self.assertIn('1 slot per round', pharma.analyse('policies','Compare policies at 1 slot per round')['summary'])
        self.assertIn('7 slots per round', pharma.analyse('policies','Compare ranking policies at 7 slots per round.')['summary'])
        result = pharma.analyse('policies', 'Compare 7 and 13 reviews in February')
        table = result['findings'][0]['rows']
        self.assertEqual([r['Reviewed'] for r in table], [7]*3 + [13]*3)
        self.assertIn('2025-02-26', result['summary'])
        self.assertIn('1 qualifying alert', pharma.analyse('rounds','What happened in July?')['summary'])
        self.assertIn('43.41%', pharma.analyse('sensitivity','Omit February')['summary'])
        self.assertIn('25.48%', pharma.analyse('quantities','What if the unit mix changes?')['summary'])

    def test_shortlist_and_rank(self):
        result = pharma.analyse('shortlist', 'Why aprepitant?')
        self.assertEqual(result['findings'][0]['rows'][0]['Jump rank'], 110)
        self.assertIn('75.46', pharma.analyse('shortlist', 'Show the top ten on December 31')['summary'])
        rows = pharma.analyse('shortlist', 'Show the five biggest percentage increases')['findings'][0]['rows']
        self.assertEqual([r['Jump rank'] for r in rows], list(range(1, 6)))

    def test_percentage_and_december_regressions(self):
        result = pharma.analyse('shortlist', 'Which drug had the largest percent price increase?')
        self.assertIn('PREGABALIN ER 82.5 MG TABLET rose 39.66%', result['summary'])
        self.assertEqual(result['findings'][0]['rows'][0]['Jump rank'], 1)
        result = pharma.analyse('policies', 'What percentage of costs was covered with 10 slots?')
        self.assertTrue(result['summary'].startswith('Cost impact covered 30.48%'))
        result = pharma.analyse('rounds', 'How many alerts did we have in December 2025?')
        self.assertIn('253 qualifying alerts', result['summary'])
        self.assertEqual([r['Alerts'] for r in result['findings'][0]['rows']], [124,129])
        self.assertIn('129 qualifying alerts', pharma.analyse('rounds', 'How many alerts on December 31?')['summary'])
        self.assertIn('124 qualifying alerts', pharma.analyse('rounds', 'How many alerts on December 3?')['summary'])

    def test_unsupported(self):
        for text in ('How much money did this save?', 'What were actual savings?'):
            self.assertIn('savings were not observed', pharma.analyse('overview',text)['summary'])
        for text in ('Coverage on December 31?', 'Can we use a 9% threshold?', 'Top 44 alerts',
                     'What was the coverage in 2022?', 'Coverage for 2025-02-14?', 'Breakdown by state'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                pharma.analyse('policies', text)
