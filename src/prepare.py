"""Construct a fixed set of January products and their four-week reference prices."""
from pathlib import Path
from hashlib import sha256
import json
import urllib.request

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
RAW = DATA / 'raw'
READY = DATA / 'processed'
SOURCES = {
    'nadac': ('nadac-national-average-drug-acquisition-cost-12-31-2025.csv',
              '317c0387d2005b18ade760029bf61b3ff5a3aab74ef96e322d319432c410ed80'),
    'sdud': ('sdud2024_updated11242026.csv',
             '146f53f22a5f4b5187e40bec8b58814c7c11e3d0bf7e309ee4602e41cea37d0a')
}
DATES = pd.date_range('2025-01-01', '2025-12-31', freq='28D')


def digest(path):
    h = sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def source(name):
    filename, expected = SOURCES[name]
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / (name + '.csv')
    if not path.exists():
        print('Downloading', filename, flush=True)
        part = path.with_suffix('.part')
        with urllib.request.urlopen('https://download.medicaid.gov/data/' + filename,
                                    timeout=180) as r, part.open('wb') as f:
            for chunk in iter(lambda: r.read(1024 * 1024), b''):
                f.write(chunk)
        if digest(part) != expected:
            raise ValueError('CMS file revision changed. Review it before using a new snapshot.')
        part.replace(path)
    elif digest(path) != expected:
        raise ValueError(f'Unexpected {name} file. Check the release and file integrity.')
    return path


def prescriptions(audit):
    # National totals already combine states. Keep the NDC as text, including leading zeroes.
    pieces, count = [], 0
    cols = ['Utilization Type', 'State', 'NDC', 'Year', 'Quarter',
            'Suppression Used', 'Number of Prescriptions', 'Units Reimbursed']
    for chunk in pd.read_csv(source('sdud'), usecols=cols, dtype={'NDC': 'str'}, chunksize=250000):
        count += len(chunk)
        pieces.append(chunk.loc[chunk.State.eq('XX')].copy())
    us = pd.concat(pieces, ignore_index=True)
    assert us.Year.eq(2024).all() and set(us['Utilization Type']) == {'MCOU', 'FFSU'}
    assert not us.duplicated(['Utilization Type', 'NDC', 'Quarter']).any()
    suppressed = us['Suppression Used'].eq(True)
    assert suppressed.equals(us['Number of Prescriptions'].isna())
    visible = us.loc[~suppressed]
    audit.update(sdud_rows=count, national_rows=len(us), suppressed_rows=int(suppressed.sum()),
                 disclosed_rows=len(visible), disclosed_ndcs=int(visible.NDC.nunique()))
    assert visible['Units Reimbursed'].notna().all()
    grouped = visible.groupby('NDC').agg(rx=('Number of Prescriptions', 'sum'),
                                         units=('Units Reimbursed', 'sum'))
    grouped['rx'] = grouped.rx.astype('int64')
    return grouped


def price_panel(path, audit):
    """Audit all weekly releases, then normalize only eligible review observations."""
    cols = ['NDC Description', 'NDC', 'NADAC Per Unit', 'As of Date', 'Pricing Unit',
            'Classification for Rate Setting', 'Pharmacy Type Indicator', 'OTC']
    # A package usually appears in dozens of releases. Keep repeated text encoded
    # and parse the small release calendar once. Preserve zeros in NDC identifiers.
    types = {col: 'category' for col in cols if col != 'NADAC Per Unit'}
    raw = pd.read_csv(path, usecols=cols, dtype=types)
    dates = raw.pop('As of Date')
    calendar = pd.to_datetime(dates.cat.categories, format='%m/%d/%Y')
    if dates.isna().any() or not DATES.isin(calendar).all():
        raise ValueError('Missing NADAC release date or review snapshot')
    raw['date'] = calendar.take(dates.cat.codes)
    if raw.NDC.isna().any() or not raw.NDC.cat.categories.str.fullmatch('[0-9]{11}').all():
        raise ValueError('Expected an 11-digit NDC')
    if raw.duplicated(['NDC', 'date']).any():
        raise ValueError('Duplicate NDC on the same release date')
    audit.update(nadac_rows=len(raw), snapshots=len(calendar.unique()), review_snapshots=len(DATES))
    select = (raw.date.isin(DATES) & raw['Pricing Unit'].eq('EA') & raw.OTC.eq('N') &
              raw['Classification for Rate Setting'].eq('G') &
              raw['Pharmacy Type Indicator'].eq('C/I') &
              raw['NADAC Per Unit'].gt(0))
    panel = raw.loc[select, ['NDC', 'date', 'NDC Description', 'NADAC Per Unit']].copy()
    panel['NDC'] = panel.NDC.astype('str')
    descriptions = panel.pop('NDC Description')
    normalized = descriptions.cat.categories.str.strip().str.upper().str.replace(r'\s+', ' ', regex=True)
    panel['product'] = descriptions.map(dict(zip(descriptions.cat.categories, normalized))).astype('str')
    return panel.loc[panel['product'].str.contains(r'\b(?:TABLET|CAPSULE|TAB|CAP)\b', na=False)]


def prepare():
    READY.mkdir(exist_ok=True, parents=True)
    audit = {}
    rx = prescriptions(audit)
    print('National counts ready', flush=True)
    panel = price_panel(source('nadac'), audit)
    jan = panel[panel.date.eq(DATES[0])].copy()
    matched = jan.join(rx, on='NDC', how='inner').copy()
    # Freeze a representative package before making any comparisons. Never swap in a later NDC.
    matched['scripts'] = matched.groupby('product').rx.transform('sum')
    matched['packages'] = matched.groupby('product').rx.transform('size')
    basket = (matched.sort_values(['product', 'rx', 'NDC'], ascending=[True, False, True])
              .drop_duplicates('product')[['product', 'NDC', 'scripts', 'packages', 'rx']]
              .rename(columns={'rx': 'anchor_scripts'}))
    basket['form'] = np.where(basket['product'].str.contains(r'\b(?:TABLET|TAB)\b'), 'Tablet', 'Capsule')
    basket['fills'] = 10000 * basket.scripts / basket.scripts.sum()
    # Keep disclosed units in a separate file for the quantity sensitivity test.
    # Each representative NDC is the key for all packages sharing its description.
    units = basket[['NDC', 'product']].join(matched.groupby('product').units.sum(), on='product')
    assert units.NDC.is_unique and units.units.gt(0).all()
    units[['NDC', 'units']].to_csv(READY/'volume.csv', index=False,
                                   float_format='%.3f', lineterminator='\n')
    prices = panel.merge(basket[['NDC', 'product']], on=['NDC', 'product'], validate='many_to_one')
    # Integer ticks avoid floating point drift around the 5% alert boundary.
    prices['ticks'] = np.rint(prices['NADAC Per Unit'].to_numpy()*100000).astype('int64')
    assert np.allclose(prices.ticks / 100000, prices['NADAC Per Unit'], atol=1e-9, rtol=0)
    prices = prices[['date', 'NDC', 'ticks']].sort_values(['date', 'NDC'])
    assert basket.NDC.is_unique and basket['scripts'].gt(0).all()
    assert np.isclose(basket.fills.sum(), 10000)
    audit.update(jan_eligible_ndcs=len(jan), matched_ndcs=len(matched), products=len(basket),
                 historical_scripts=int(basket.scripts.sum()), anchor_observations=len(prices),
                 absent_anchor_dates=len(basket)*len(DATES)-len(prices))
    basket.to_csv(READY/'basket.csv', index=False, float_format='%.12f', lineterminator='\n')
    prices.to_csv(READY/'prices.csv', index=False, lineterminator='\n')
    (READY/'audit.json').write_text(json.dumps(audit,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(audit, indent=2))


if __name__ == '__main__':
    prepare()
