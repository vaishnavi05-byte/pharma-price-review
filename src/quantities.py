"""Test a different demand mix using disclosed 2024 units instead of uniform fill sizes."""
import numpy as np
import pandas as pd

from validate import DATA, OUT, read


def evaluate():
    volume = read(DATA / 'volume.csv').set_index('NDC').units
    basket = read(DATA / 'basket.csv').set_index('NDC')
    assert volume.index.is_unique and volume.index.equals(basket.index)
    assert volume.gt(0).all()
    # Hold total volume at 300,000 units. Vary the distribution across products.
    qty = 300000 * volume / volume.sum()
    signals = read(OUT / 'signals.csv').sort_values(['review_date', 'ndc']).copy()
    units = signals.ndc.map(qty)
    assert units.notna().all()
    signals['unit_mix_impact_usd'] = (signals.current_ticks - signals.baseline) * units / 100000
    signals['unit_mix_rank'] = signals.groupby('review_date').unit_mix_impact_usd.rank(
        method='first', ascending=False).astype(int)
    delta = (signals.later - signals.baseline) * units / 100000
    signals['excess'] = delta.where(signals.outcome.eq('Elevated'), 0).where(signals.later.notna())
    completed = signals.loc[signals.outcome.ne('Open')]
    pool = completed.excess.sum()
    output = []
    for name, rank in [('Cost impact using unit shares', 'unit_mix_rank'),
                       ('Cost impact using Rx shares', 'impact_rank'),
                       ('Rx volume', 'volume_rank'), ('Price jump', 'growth_rank')]:
        selected = completed[completed[rank] <= 10]
        captured = selected.excess.sum()
        output.append([name, len(selected), selected.excess.count(), captured, pool,
                       100 * captured / pool])
    result = pd.DataFrame(output, columns=['ranking', 'reviews', 'priced', 'captured_usd',
                                           'possible_usd', 'coverage_pct'])
    last = signals[signals.review_date.eq(signals.review_date.max())]
    both_lists = last.loc[(last.impact_rank <= 10) | (last.unit_mix_rank <= 10),
                          ['ndc', 'product', 'impact_rank', 'unit_mix_rank', 'impact_usd',
                           'unit_mix_impact_usd']].sort_values('unit_mix_rank').copy()
    both_lists['list_membership'] = np.select(
        [both_lists.impact_rank.gt(10), both_lists.unit_mix_rank.gt(10)],
        ['Unit mix only', 'Rx mix only'], default='Both')
    return result, both_lists


if __name__ == '__main__':
    summary, shortlist = evaluate()
    summary.to_csv(OUT / 'unit_mix.csv', index=False, float_format='%.4f', lineterminator='\n')
    shortlist.to_csv(OUT / 'shortlist_change.csv', index=False, float_format='%.4f', lineterminator='\n')
    print(summary.to_string(index=False))
    print(shortlist.to_string(index=False))
