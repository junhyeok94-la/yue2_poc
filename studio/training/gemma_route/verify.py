"""Check packaged evaluation, summary, baseline, and reapplication of the app decision rules."""
from common import *
import csv
import zipfile
import music_tools

def verify():
    corpus = read(DATA/'test.jsonl')
    baseline = {r['id']:r for r in read(DATA/'baseline.jsonl')}
    cases = [r for r in read(DATA/'cases.jsonl') if r['split']=='test']
    obj = json.loads((OUT/'evaluation.json').read_text('utf8'))
    training = json.loads((OUT/'training.json').read_text('utf8'))
    assert training['base']==obj['base'] and training['data']==obj['data']==check()
    assert min(training['history'][1:],key=lambda h:h['validation']['loss'])['epoch']==training['best']
    assert hashlib.sha256((OUT/'music-tools-v2.gguf').read_bytes()).hexdigest()==obj['adapter']
    with (OUT/'comparison.csv').open(encoding='utf-8-sig',newline='') as f:
        sheet = list(csv.reader(f))[1:]
    rows = obj['rows']
    assert len(rows)==len(sheet)==len(corpus)==len(cases)==32
    scores=json.loads((OUT/'scores.json').read_text('utf8'))
    for row,item,case,line in zip(rows,corpus,cases,sheet):
        old=baseline[row['id']]
        assert row['id']==case['id']==line[0]
        assert row['original']==old['model'] and row['original_app']==old['app']
        state=json.loads(item['messages'][1]['content'])
        assert row['query']==state['요청']==line[1]
        assert row['expected']==old['expected']==line[4]==case['route']
        for k in ('before','after'):
            app,who=historical_decision(old,row[k])
            assert app==row[k+'_app'] and who==row['planner']
        assert line[5:11]==[row[k+t] for t in ('','_app') for k in ('original','before','after')]
    for suffix in ('','_app'):
        for key in ('original','before','after'):
            label=key+suffix
            assert scores[label]['total']==sum(r[label]==r['expected'] for r in rows)
            for route in ROUTES:
                group=[r for r in rows if r['expected']==route]
                assert len(group)==8 and scores[label][route]==sum(r[label]==route for r in group)
        changes=scores['changes'+suffix]
        assert sum(changes.values())==32
        assert changes['개선']-changes['하락']==scores['after'+suffix]['total']-scores['before'+suffix]['total']
    with zipfile.ZipFile(OUT/'gemma-route-v2.zip') as z:
        assert z.testzip() is None
        for f in z.namelist():
            assert z.read(f)==(OUT/f).read_bytes()
    print("OK: 32 pairs, baseline, rules, totals, export")

if __name__=='__main__':
    verify()
