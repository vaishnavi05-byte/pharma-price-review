"""Create an offline, portable Power BI project from MySQL result CSVs."""
import base64
import gzip
import json
from pathlib import Path
from textwrap import wrap
import uuid

ROOT = Path(__file__).resolve().parents[1]
BI = ROOT / 'powerbi'
MODEL = BI / 'QuoteReview.SemanticModel'
REPORT = BI / 'QuoteReview.Report'
BASE = 'https://developer.microsoft.com/json-schemas/fabric/'
INT = '#,0'
PCT = '0.00%'
USD = '$#,0.00'
PRICE = '$0.00000'

# source CSV column, display name, storage type and format.
tables = {
    'Rounds': ('rounds', [
        ('review_date','Round','string'),('rule','Policy','string'),('capacity','Slots','int64'),
        ('candidates','Candidates','int64'),('reviewed','Checked','int64'),
        ('elevated','Still elevated','int64'),('unavailable','Unpriced','int64'),
        ('captured_usd','Selected USD','double',USD),('possible_usd','Pool USD','double',USD)]),
    'Queue': ('queue', [
        ('priority','Rank','int64'),('product','Product','string'),('form','Form','string'),
        ('ndc','Anchor NDC','string'),('scripts','Scripts','int64',INT),
        ('previous_usd','Prior price','double',PRICE),('price_usd','Unit price','double',PRICE),
        ('rise_pct','Rise %','double','0.00'),('impact_usd','Impact USD','double',USD),
        ('growth_rank','Jump rank','int64'),('volume_rank','Rx rank','int64')]),
    'Signals': ('signals', [
        ('review_date','Round','string'),('product','Product','string'),('form','Form','string'),
        ('ndc','Anchor NDC','string'),('outcome','Outcome','string'),('scripts','Scripts','int64',INT),
        ('rise_pct','Rise %','double','0.00'),('impact_usd','Impact USD','double',USD),
        ('impact_rank','Cost rank','int64'),('growth_rank','Jump rank','int64'),
        ('volume_rank','Rx rank','int64'),('confirmed_usd','At follow-up','double',USD)]),
    'Calendar': ('coverage', [
        ('snapshot','Snapshot','string'),('anchors','Anchors','int64'),
        ('comparable','Comparable','int64'),('alerts','Alerts','int64'),
        ('priced_mix_pct','Mix %','double','0.000')])
}
measures = {
    'Rounds': {
        'Review limit': ('SELECTEDVALUE(Rounds[Slots], 10)',INT),
        'Quote checks': ('VAR k = [Review limit] RETURN CALCULATE(SUM(Rounds[Checked]), Rounds[Slots] = k)',INT),
        'Elevated checks': ('VAR k = [Review limit] RETURN CALCULATE(SUM(Rounds[Still elevated]), Rounds[Slots] = k)',INT),
        'Missing checks': ('VAR k = [Review limit] RETURN CALCULATE(SUM(Rounds[Unpriced]), Rounds[Slots] = k)',INT),
        'Hit rate': ('DIVIDE([Elevated checks], [Quote checks] - [Missing checks])',PCT),
        'Captured': ('VAR k = [Review limit] RETURN CALCULATE(SUM(Rounds[Selected USD]), Rounds[Slots] = k)',USD),
        'Pool': ('VAR k = [Review limit] RETURN CALCULATE(SUM(Rounds[Pool USD]), Rounds[Slots] = k)',USD),
        'Coverage': ('DIVIDE([Captured], [Pool])',PCT),
        'Cost coverage': ('CALCULATE([Coverage], Rounds[Policy] = "Cost impact")',PCT),
        'Jump coverage': ('CALCULATE([Coverage], Rounds[Policy] = "Price jump")',PCT),
        'Volume coverage': ('CALCULATE([Coverage], Rounds[Policy] = "Rx volume")',PCT),
        'Cost hit rate': ('CALCULATE([Hit rate], Rounds[Policy] = "Cost impact")',PCT),
        'Cost checks': ('CALCULATE([Quote checks], Rounds[Policy] = "Cost impact")',INT)
    },
    'Queue': {
        'Products': ('COUNTROWS(Queue)',INT),
        'Queue impact': ('SUM(Queue[Impact USD])',USD),
        'Largest increase': ('MAX(Queue[Rise %]) / 100',PCT),
        'Review impact': ('SUM(Queue[Impact USD])',USD),
    },
    'Signals': {
        'Alert count': ('COUNTROWS(Signals)',INT),
        'Descriptions': ('DISTINCTCOUNT(Signals[Product])',INT),
        'Measured impact': ('SUM(Signals[At follow-up])',USD),
        'Elevated alerts': ('COALESCE(CALCULATE([Alert count], KEEPFILTERS(Signals[Outcome] = "Elevated")), 0)',INT)
    }
}


def emit(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text((json.dumps(value, indent=2,ensure_ascii=False) if isinstance(value,dict)
                     else value).rstrip()+'\n', encoding='utf-8', newline='\n')


def metadata(folder, typ):
    emit(folder/'.platform',{'$schema':BASE+'gitIntegration/platformProperties/2.0.0/schema.json',
        'metadata':{'type':typ,'displayName':'QuoteReview'},
        'config':{'version':'2.0','logicalId':str(uuid.uuid5(uuid.NAMESPACE_URL,'pharma-price-review/'+typ))}})


def model():
    emit(BI/'QuoteReview.pbip',{'version':'1.0','artifacts':[{'report':{'path':REPORT.name}}],
        'settings':{'enableAutoRecovery':True},'$schema':BASE+'pbip/pbipProperties/1.0.0/schema.json'})
    metadata(REPORT,'Report')
    metadata(MODEL,'SemanticModel')
    emit(REPORT/'definition.pbir',{'version':'4.0','datasetReference':{'byPath':{'path':'../'+MODEL.name}},
        '$schema':BASE+'item/report/definitionProperties/2.0.0/schema.json'})
    emit(MODEL/'definition.pbism',{'version':'4.2','settings':{}})
    folder=MODEL/'definition'
    emit(folder/'database.tmdl','database\n\tcompatibilityLevel: 1606')
    emit(folder/'model.tmdl','model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n'
         '\tsourceQueryCulture: en-US\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n'
         'annotation __PBI_TimeIntelligenceEnabled = 0\n\n' + '\n'.join(f'ref table {name}' for name in tables))
    rels=[]
    for name in ['Rounds','Signals']:
        key=uuid.uuid5(uuid.NAMESPACE_URL,'pharma-price-review/relationship/'+name)
        rels.append(f"relationship {key}\n\tfromColumn: {name}.Round\n\ttoColumn: Calendar.Snapshot")
    emit(folder/'relationships.tmdl','\n\n'.join(rels))
    for name,(csvname,cols) in tables.items():
        parts=[f'table {name}']
        for label,(dax,fmt) in measures.get(name,{}).items():
            parts.append(f"\tmeasure '{label}' = {dax}\n\t\tformatString: {fmt}")
        for col,label,dtype,*fmt in cols:
            field=f"\tcolumn '{label}'\n\t\tdataType: {dtype}\n"
            if fmt:
                field+='\t\tformatString: '+fmt[0]+'\n'
            parts.append(field+f'\t\tsummarizeBy: none\n\t\tsourceColumn: {col}')
        # Embed compressed public CSVs in M, so refresh needs no private file paths.
        body=(ROOT/'results'/(csvname+'.csv')).read_bytes()
        data=base64.b64encode(gzip.compress(body,mtime=0)).decode()
        chunks=',\n\t\t\t\t'.join('"'+x+'"' for x in wrap(data,12000))
        types={'string':'type text','int64':'Int64.Type','double':'type number'}
        schema=', '.join('{"'+col+'", '+types[t]+'}' for col,_,t,*_ in cols)
        m=('let\n    Packed = Text.Combine({'+chunks+'}),\n'
           '    Bytes = Binary.Decompress(Binary.FromText(Packed, BinaryEncoding.Base64), Compression.GZip),\n'
           '    Rows = Csv.Document(Bytes, [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),\n'
           '    Headers = Table.PromoteHeaders(Rows, [PromoteAllScalars=true]),\n'
           '    Typed = Table.TransformColumnTypes(Headers, {'+schema+'}, "en-US")\n'
           'in\n    Typed')
        parts.append(f'\tpartition {name} = m\n\t\tmode: import\n\t\tsource =\n\t\t\t'+m.replace('\n','\n\t\t\t'))
        emit(folder/'tables'/(name+'.tmdl'),'\n\n'.join(parts))


if __name__=='__main__':
    model()
