"""Generate three native Power BI pages and their portable semantic model."""
import hashlib
import csv
from model import model, emit, REPORT, ROOT, BASE, measures, tables

DEF = REPORT/'definition'
INK, TEAL, LIGHT, WHITE, BLUE = '#142F45','#006958','#EDF4F5','#FFFFFF','#27508D'
schemas=BASE+'item/report/definition/'


def literal(x):
    value = str(x)+'D' if type(x) in (int,float) else str(x).lower() if type(x)==bool else "'"+x.replace("'","''")+"'"
    return {'expr':{'Literal':{'Value':value}}}


def color(s):
    return {'solid':{'color':literal(s)}}


def prop(**kwargs):
    return [{'properties': {k:(v if type(v)==dict else literal(v)) for k,v in kwargs.items()}}]


def key(s):
    return hashlib.sha256(s.encode()).hexdigest()[:20]


def project(table,label):
    is_measure = label in measures.get(table,{})
    if not is_measure:
        assert label in [c[1] for c in tables[table][1]],(table,label)
    kind = 'Measure' if is_measure else 'Column'
    field={kind:{'Expression':{'SourceRef':{'Entity':table}},'Property':label}}
    return {'field':field, 'queryRef':table+'.'+label, 'nativeQueryRef':label}


class Page:
    def __init__(self,name,heading,subtitle,foot):
        self.id='ReportSection'+key(name)
        self.dir=DEF/'pages'/self.id
        self.n=0
        emit(self.dir/'page.json',{'$schema':schemas+'page/2.1.0/schema.json',
            'name':self.id,'displayName':name,'displayOption':'FitToPage','width':1360,'height':800,
            'objects':{'background':prop(color=color(LIGHT),transparency=0)}})
        self.text(0,0,1360,70,'  '+heading,32,INK,WHITE)
        self.text(20,76,1320,48,subtitle,17,LIGHT,INK)
        self.text(20,748,1320,48,foot,15,LIGHT,INK,tab_order=99)

    def add(self,kind,box,groups=None,title=None,style=None,bg=WHITE,order=None,tab_order=None):
        x,y,w,h=box
        name=key(self.id+str(self.n))
        container={'background':prop(show=True,color=color(bg),transparency=0)}
        if title:
            container['title']=prop(show=True,text=title,fontSize=13,fontColor=color(INK),fontFamily='Segoe UI Semibold')
        visual={'visualType':kind,'visualContainerObjects':container,'drillFilterOtherVisuals':True}
        if groups:
            state={k:{'projections':[project(*field) for field in fields]} for k,fields in groups.items()}
            for k in ['Category','Series']:
                if k in state:
                    state[k]['projections'][0]['active']=True
            query={'queryState':state}
            if order:
                table,label,direction=order
                query['sortDefinition']={'sort':[{'field':project(table,label)['field'],'direction':direction}]}
            visual['query']=query
        if style:
            visual['objects']=style
        emit(self.dir/'visuals'/name/'visual.json',{'$schema':schemas+'visualContainer/2.15.0/schema.json',
              'name':name,'position':{'x':x,'y':y,'width':w,'height':h,'z':1000*self.n,
                                      'tabOrder':self.n if tab_order is None else tab_order},
              'visual':visual})
        self.n+=1

    def text(self,x,y,w,h,txt,px,bg,fg,tab_order=None):
        run={'value':txt,'textStyle':{'fontFamily':'Segoe UI Semibold' if px>22 else 'Segoe UI',
             'fontSize':str(px)+'px','color':fg}}
        self.add('textbox',(x,y,w,h),style={'general':[{'properties':{'paragraphs':[
            {'textRuns':[run],'horizontalTextAlignment':'left'}]}}]},bg=bg,tab_order=tab_order)

    def card(self,x,w,table,m,title):
        self.add('card',(x,130,w,108),{'Values':[(table,m)]},title,
           {'labels':prop(fontSize=25,color=color(TEAL),labelDisplayUnits=1),
            'categoryLabels':prop(show=False)})

    def slicer(self,x,w,table,col,title):
        self.add('slicer',(x,130,w,108),{'Values':[(table,col)]},title,
           {'data':prop(mode='Dropdown'),'selection':prop(strictSingleSelect=False,singleSelect=True)})

    def table(self,box,t,fields,title,sort='Ascending',sort_by=None):
        self.add('tableEx',box,{'Values':[(t,c) for c in fields]},title,
                 {'grid':prop(rowPadding=6,textSize=12),
                  'columnHeaders':prop(fontColor=color(WHITE),backColor=color(INK),fontSize=11),
                  'values':prop(fontSize=11,fontColorPrimary=color(INK),backColorSecondary=color('#F1F7F7')),
                  'total':prop(totals=False)},order=(t,sort_by or fields[0],sort))

    def chart(self,kind,box,t,dim,val,title,series=None):
        groups={'Category':[(t,dim)],'Y':[(t,val)]}
        if series:groups['Series']=[(t,series)]
        axis=prop(showAxisTitle=False)
        style={'categoryAxis':axis,'valueAxis':axis}
        if not series:
            style['dataPoint']=prop(defaultColor=color(TEAL if kind=='barChart' else BLUE))
            style['labels']=prop(show=True,fontSize=10,labelDisplayUnits=1)
        order=(t,val,'Descending') if kind=='barChart' else (t,dim,'Ascending')
        self.add(kind,box,groups,title,style,order=order)


def comparison_graphic():
    """Show all nine results together for readers without Power BI."""
    with (ROOT/'results/comparison.csv').open(encoding='utf-8',newline='') as f:
        rows = {(r['rule'],int(r['capacity'])): r for r in csv.DictReader(f)}
    limits = (5,10,20)
    policies = ('Cost impact','Rx volume','Price jump')
    bars = {(rule,k): float(rows[rule,k]['coverage_pct']) for rule in policies for k in limits}
    scale = max(10, int(max(bars.values()) // 10 + 1) * 10)
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="318" viewBox="0 0 960 318" role="img" aria-labelledby="title details">',
        '<title id="title">Share of modeled extra cost covered by review limit</title>',
        '<desc id="details">Each row shows coverage at 5, 10 and 20 slots per round. The same scale applies to all bars.</desc>',
        f'<rect width="960" height="318" fill="{WHITE}"/>',
        f'<rect width="960" height="62" fill="{INK}"/>',
        f'<rect x="436" y="62" width="252" height="208" fill="{LIGHT}"/>',
        f'<g font-family="Segoe UI, Arial, sans-serif" fill="{INK}" font-size="20" style="font-variant-numeric:tabular-nums">',
        f'<text x="24" y="40" fill="{WHITE}" font-size="26" font-weight="600">Share of modeled extra cost covered by review limit</text>',
        '<text x="24" y="98" font-weight="600">Ranking rule</text>',
        '<path d="M24 114H936 M24 166H936 M24 218H936 M24 270H936" stroke="#CBDCDD"/>',
    ]
    for i,rule in enumerate(policies):
        y = 147 + 52*i
        svg.append(f'<text x="24" y="{y}">{rule}</text>')
        for j,k in enumerate(limits):
            x = 202 + 252*j
            if i == 0:
                label = '10 slots (default)' if k==10 else f'{k} slots'
                svg.append(f'<text x="{x}" y="98" font-weight="600">{label}</text>')
            value = bars[rule,k]
            fill = TEAL if i==0 else BLUE
            svg.append(f'<rect x="{x}" y="{y-16}" width="{144*value/scale:.2f}" height="18" fill="{fill}"/>')
            svg.append(f'<text x="{x+218}" y="{y}" text-anchor="end" font-weight="600">{value:.2f}%</text>')
    reviews = [rows['Cost impact',k]['reviews'] for k in limits]
    rounds = rows['Cost impact',10]['rounds']
    svg.append(f'<text x="24" y="301" font-size="18">{rounds} rounds in 2025 · {", ".join(reviews)} reviews per rule at 5, 10 and 20 slots · Bar scale 0–{scale}%</text>')
    svg.append('</g></svg>')
    return '\n'.join(svg)


def build():
    model()
    emit(ROOT/'docs/coverage.svg',comparison_graphic())
    emit(DEF/'version.json',{'$schema':schemas+'versionMetadata/1.0.0/schema.json','version':'2.0.0'})
    emit(DEF/'report.json',{'$schema':schemas+'report/3.4.0/schema.json',
        'themeCollection':{'baseTheme':{'name':'CY24SU06','type':'SharedResources',
        'reportVersionAtImport':{'visual':'1.8.0','report':'2.0.0','page':'1.3.0'}}},
        'settings':{'useEnhancedTooltips':True},'objects':{'outspacePane':prop(expanded=False)}})
    a=Page('Policy comparison','Generic drug sourcing   /   Which alerts deserve a quote?',
        'Choose 5, 10 or 20 slots. “All” uses 10. Coverage is the share of modeled extra cost for alerts still elevated four weeks later.',
        '12 completed rounds in 2025. The default limit is 10 quotes. Dollars refer to a 10,000-fill scenario with 30 units per fill, not realized savings.')
    a.slicer(20,230,'Rounds','Slots','Quote limit per round')
    a.card(264,253,'Rounds','Cost coverage','Cost impact coverage')
    a.card(531,253,'Rounds','Volume coverage','Rx volume coverage')
    a.card(798,253,'Rounds','Jump coverage','Price jump coverage')
    a.card(1065,275,'Rounds','Cost checks','Cost impact reviews')
    a.chart('barChart',(20,255,520,260),'Rounds','Policy','Coverage','Share of modeled extra cost covered')
    a.chart('lineChart',(555,255,785,260),'Rounds','Round','Captured','Modeled extra cost covered by review date (USD)','Policy')
    a.table((20,530,862,209),'Rounds',['Policy','Quote checks','Elevated checks','Missing checks','Hit rate','Captured','Pool','Coverage'],
            'Reviews, hit rate and cost coverage by rule',sort='Descending',sort_by='Coverage')
    a.text(897,530,443,54,'  Example with 10 slots',23,INK,WHITE)
    a.text(897,584,443,155,'At a limit of 10, price jumps found 111 of 111 alerts still elevated. Cost impact found 95, but covered over seven times the modeled increase. July had only one qualifying alert.',18,WHITE,INK)
    b=Page('Quote shortlist','Supplier quote shortlist   /   31 December 2025',
        'Ten products ranked by the change in unit cost multiplied by the modeled purchase quantity. Filter by dosage form to inspect the shortlist.',
        'Compare the benchmark with purchase orders and current contract prices before requesting quotes. The final round has no follow-up in the 2025 file.')
    b.slicer(20,246,'Queue','Form','Dosage form')
    b.card(280,300,'Queue','Products','Shortlisted products')
    b.card(594,360,'Queue','Queue impact','Added cost per 10,000 fills')
    b.card(968,372,'Queue','Largest increase','Largest four-week rise')
    b.table((20,254,900,485),'Queue',['Rank','Product','Anchor NDC','Prior price','Unit price','Rise %','Impact USD','Jump rank','Rx rank'],
            'Price comparison from 3 to 31 December   /   Anchor NDC identifies the package tracked')
    b.text(935,254,405,60,'  Why rank by cost?',23,INK,WHITE)
    b.text(935,314,405,158,'Aprepitant 40 mg rose only 5.37%, placing it 110th by percentage. Its unit price rose by $2.42, moving it to second by modeled cost impact.',18,WHITE,INK)
    b.chart('barChart',(935,487,405,252),'Queue','Form','Review impact','Modeled cost increase by form (USD)')
    c=Page('Alert detail','Price alert detail   /   Trace a product through the review',
        'Select a review date and outcome. Elevated means the price was at least 5% above the original baseline again four weeks later.',
        'Open means follow-up falls outside 2025. Unavailable means the original package was absent. Rank 1 is the highest priority for each rule.')
    c.slicer(20,270,'Calendar','Snapshot','Review date')
    c.slicer(304,270,'Signals','Outcome','Follow-up status')
    c.card(588,232,'Signals','Alert count','Alerts')
    c.card(834,248,'Signals','Descriptions','Distinct products')
    c.card(1096,244,'Signals','Elevated alerts','Elevated at follow-up')
    c.chart('clusteredColumnChart',(20,255,1320,220),'Signals','Round','Alert count','Number of alerts by review date')
    c.table((20,490,1320,249),'Signals',['Round','Product','Anchor NDC','Outcome','Scripts','Rise %','Cost rank','Jump rank','Rx rank','Impact USD','At follow-up'],
            'Product-level evidence   /   Impact and follow-up values in scenario USD','Descending')
    emit(DEF/'pages/pages.json',{'$schema':schemas+'pagesMetadata/1.1.0/schema.json',
        'pageOrder':[a.id,b.id,c.id],'activePageName':a.id})


if __name__ == '__main__':
    build()
