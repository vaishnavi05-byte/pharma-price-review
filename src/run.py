"""Load the compact public snapshot into MySQL and export analysis tables."""
import argparse
import csv
import io
import re
from pathlib import Path

from mysql_local import call, mysql_bin, isolated_mysql

ROOT = Path(__file__).resolve().parents[1]
SQL = ROOT / 'sql'
OUT = ROOT / 'results'


def quote(s):
    if any(c in s for c in '\x00\n\r\\'):
        raise ValueError('Invalid CSV value')
    return "'" + s.replace("'", "''") + "'"


def import_sql():
    target = ROOT/'build'/'workbench.sql'
    target.parent.mkdir(exist_ok=True)
    with target.open('w', encoding='utf-8', newline='\n') as out:
        out.write((SQL/'01_schema.sql').read_text(encoding='utf-8')+'\n')
        for table, filename in [('basket','basket'), ('price_snapshot','prices')]:
            with (ROOT/'data'/'processed'/f'{filename}.csv').open(encoding='utf-8') as f:
                reader = csv.reader(f)
                next(reader)
                values = ['('+','.join(map(quote,row))+')' for row in reader]
            for pos in range(0, len(values), 400):
                out.write(f"INSERT INTO {table} VALUES\n"+',\n'.join(values[pos:pos+400])+';\n')
        out.write((SQL/'02_review.sql').read_text(encoding='utf-8')+'\n')
    print('Workbench script:',target,flush=True)
    return target


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mysql-bin',help='Path to the MySQL bin directory')
    parser.add_argument('--workbench-only',action='store_true')
    args = parser.parse_args()
    path = import_sql()
    if args.workbench_only:
        return
    OUT.mkdir(exist_ok=True)
    with isolated_mysql(mysql_bin(args.mysql_bin)) as client:
        with path.open('rb') as f:
            call(client,file=f)
        blocks = re.split(r'^-- export: ([a-z_]+)\s*$', (SQL/'03_results.sql').read_text(encoding='utf-8'), flags=re.M)
        for name, query in zip(blocks[1::2],blocks[2::2]):
            tsv = call(client,sql=blocks[0]+'\n'+query)
            rows = list(csv.reader(io.StringIO(tsv),delimiter='\t',quoting=csv.QUOTE_NONE))
            if len(rows)<2:
                raise RuntimeError('Empty export: '+name)
            with (OUT/f'{name}.csv').open('w',encoding='utf-8',newline='') as f:
                csv.writer(f,lineterminator='\n').writerows(
                    ['' if v=='NULL' else v for v in row] for row in rows)
            print(f'{name}: {len(rows)-1} rows')


if __name__ == '__main__':
    run()
