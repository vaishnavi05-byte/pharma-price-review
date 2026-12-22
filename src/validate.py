"""Recompute the MySQL analysis with pandas and NumPy. No database needed."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'results'
DATA = ROOT/'data'/'processed'


def read(path):
    return pd.read_csv(path, dtype={'ndc':'str','NDC':'str'})


def validate():
    items = read(DATA/'basket.csv').set_index('NDC')
    prices = read(DATA/'prices.csv').pivot(index='date',columns='NDC',values='ticks')
    audit = json.loads((DATA/'audit.json').read_text())
    assert items.index.is_unique and items['product'].is_unique
    assert items.index.str.fullmatch(r'\d{11}').all()
    assert len(items)==audit['products']==1924
    assert items.scripts.sum()==audit['historical_scripts']
    assert len(prices)==14 and (pd.to_datetime(prices.index).to_series().diff().dt.days.dropna()==28).all()
    weights = items.scripts.reindex(prices.columns)/items.scripts.sum()
    np.testing.assert_allclose(weights*10000,items['fills'].reindex(prices.columns))
    base = prices.shift(1)
    later = prices.shift(-1)
    rise = prices*100 >= base*105
    premium = (prices-base)*weights*3  # ticks / 100000 x 30 x 10000 fills
    confirmed = ((later-base)*weights*3).where(later*100>=105*base,0).where(later.notna())
    checks = read(OUT/'signals.csv').set_index(['review_date','ndc'])
    assert checks.index.is_unique and len(checks)==int(rise.sum().sum())
    scope = read(OUT/'coverage.csv').set_index('snapshot')
    np.testing.assert_array_equal(scope.alerts,rise.sum(axis=1))
    np.testing.assert_array_equal(scope.comparable,(prices.notna() & base.notna()).sum(axis=1))
    np.testing.assert_array_equal(scope.anchors,prices.notna().sum(axis=1))
    summary = read(OUT/'rounds.csv').set_index(['review_date','rule','capacity'])
    assert len(summary)==12*3*3 and summary.index.is_unique
    for i,date in enumerate(prices.index[1:],1):
        names=prices.columns[rise.loc[date]]
        actual=checks.loc[date].loc[names]
        np.testing.assert_allclose(actual.impact_usd,premium.loc[date,names],atol=0.000001)
        np.testing.assert_allclose(actual.confirmed_usd,confirmed.loc[date,names],atol=0.000001,equal_nan=True)
        outcome=np.where(later.loc[date,names].isna(),'Open' if i==len(prices)-1 else 'Unavailable',
                         np.where(confirmed.loc[date,names]>0,'Elevated','Below threshold'))
        np.testing.assert_array_equal(actual.outcome,outcome)
        rules={'Cost impact':('impact_rank',premium.loc[date,names]),
               'Price jump':('growth_rank',prices.loc[date,names]/base.loc[date,names]),
               'Rx volume':('volume_rank',items.scripts.loc[names])}
        for rule,(col,score) in rules.items():
            ranking = score.sort_index().sort_values(ascending=False,kind='stable').index
            np.testing.assert_array_equal(actual.sort_values(col).index,ranking)
            if i==len(prices)-1:
                continue
            for k in (5,10,20):
                row=summary.loc[(date,rule,k)]
                selected=confirmed.loc[date,ranking[:k]]
                assert len(selected)==row.reviewed==min(k,len(names))
                assert (selected>0).sum()==row.elevated and selected.isna().sum()==row.unavailable
                np.testing.assert_allclose([row.captured_usd,row.possible_usd],
                                           [selected.sum(),confirmed.loc[date,names].sum()],atol=1e-6)
    q=read(OUT/'queue.csv')
    expected=premium.iloc[-1][rise.iloc[-1]].nlargest(10)
    np.testing.assert_array_equal(q.ndc,expected.index)
    np.testing.assert_allclose(q.price_usd,prices.iloc[-1].loc[q.ndc]/100000)
    np.testing.assert_allclose(q.previous_usd,base.iloc[-1].loc[q.ndc]/100000)
    comp=read(OUT/'comparison.csv').set_index(['rule','capacity'])
    assert len(comp)==9 and comp.index.is_unique
    for pair,part in summary.groupby(level=['rule','capacity']):
        row=comp.loc[pair]
        assert row.reviews==part.reviewed.sum()
        assert row.elevated==part.elevated.sum()
        np.testing.assert_allclose(row.coverage_pct,100*part.captured_usd.sum()/part.possible_usd.sum(),atol=.005)
        np.testing.assert_allclose(row.hit_pct,100*part.elevated.sum()/(part.reviewed-part.unavailable).sum(),atol=.005)
    print('Verified all signals, queue, three policies, 108 policy-round-capacity combinations and nine totals.')


def sensitivity():
    frame=read(OUT/'rounds.csv')
    ten=frame[frame.capacity.eq(10)]
    dates=ten.review_date.unique()
    records=[]
    for omit in dates:
        sub=ten.loc[ten.review_date.ne(omit)]
        grouped=sub.groupby('rule')[['captured_usd','possible_usd']].sum()
        row={'omitted_round':omit}
        row.update({name:round(100*g.captured_usd/g.possible_usd,2) for name,g in grouped.iterrows()})
        records.append(row)
    df=pd.DataFrame(records)
    df.to_csv(OUT/'sensitivity.csv',index=False,lineterminator='\n')
    print(df.to_string(index=False))


if __name__=='__main__':
    validate()
    sensitivity()
