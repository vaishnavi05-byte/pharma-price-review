"""Refresh the web app and the analyst from the same public CMS aggregate snapshot."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent


def rows(name):
    with (PROJECT / 'results' / f'{name}.csv').open(encoding='utf-8', newline='') as file:
        return list(csv.DictReader(file))


def build():
    audit = json.loads((PROJECT / 'data/processed/audit.json').read_text(encoding='utf-8'))
    products = {}
    rounds = {}
    for event in rows('signals'):
        ndc = event['ndc']
        product = [event['product'], event['form'], int(event['scripts'])]
        if products.setdefault(ndc, product) != product:
            raise ValueError(f'Conflicting product data for {ndc}')
        rounds.setdefault(event['review_date'], []).append([
            ndc, int(event['baseline']), int(event['current_ticks']),
            int(event['later']) if event['later'] else None,
            int(event['impact_rank']), int(event['volume_rank']), int(event['growth_rank'])
        ])
    expected = {r['snapshot']: int(r['alerts']) for r in rows('coverage') if int(r['alerts'])}
    if expected != {day: len(events) for day, events in rounds.items()}:
        raise ValueError('Alert counts differ from coverage.csv')
    for day, events in rounds.items():
        for col in (4, 5, 6):
            if sorted(e[col] for e in events) != list(range(1, len(events) + 1)):
                raise ValueError(f'Invalid ranks on {day}')
    return {
        'sources': {
            'NADAC 2025': 'https://data.medicaid.gov/dataset/f38d0706-1239-442c-a3cc-40ef1b686ac0',
            'SDUD 2024': 'https://data.medicaid.gov/dataset/61729e5a-7aa8-448c-8903-ba3e0cd0ea3c',
            'files': ['data/processed/audit.json', 'results/signals.csv', 'results/coverage.csv',
                      'results/unit_mix.csv', 'results/shortlist_change.csv'],
            'schema': {'products': ['name', 'form', 'scripts'],
                       'rounds': ['ndc', 'baseline', 'current', 'later', 'costRank', 'volumeRank', 'jumpRank']},
            'ticksPerDollar': 100000, 'fillsPerRound': 10000, 'unitsPerFill': 30, 'alertPercent': 5
        },
        'audit': audit, 'products': products, 'rounds': dict(sorted(rounds.items())),
        'unitMix': rows('unit_mix'), 'rankChanges': rows('shortlist_change')
    }


if __name__ == '__main__':
    payload = json.dumps(build(), separators=(',', ':'), allow_nan=False)
    for target, text in [
        (ROOT / 'data/pharma.json', payload),
        (PROJECT / 'web/data.js', 'window.PHARMA_DATA=' + payload + ';'),
    ]:
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_text(text + '\n', encoding='utf-8', newline='\n')
        print(target.name, target.stat().st_size, 'bytes')
