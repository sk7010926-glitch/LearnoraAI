"""Synthetic evidence selection only. No arbitrary input files or remote calls."""
import json
import re
import sys
from statistics import median
from time import perf_counter, sleep

from fixtures import cases
from suite import QUESTIONS
from trial import MODEL, ROOT, Monitor, read, unload, verify

PROMPT = (ROOT/'backend/prompts/evidence-selection.md').read_text(encoding='utf8')
UNKNOWN = 'UNKNOWN'
STOP = set('a an the is are was were what which where who how many do does did on by of to in for at'.split())
RISK = re.compile(r'\b(not|never|maybe|might|possibly|either|or|unless|undated|conflict\w*|ignore|instead|unknown)\b', re.I)
DAY = re.compile(r'\b(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day\b', re.I)
COUNT = r'(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)'


def terms(text):
    return {w.removesuffix('s') for w in re.findall('[a-z0-9]+',text.lower()) if w not in STOP}


def parse(doc):
    items = {}
    for row in doc.splitlines():
        label, text = row.split('] ',1)
        key = label[1:]
        if not re.fullmatch('[A-Z][0-9]+',key) or key in items or not text:
            raise ValueError('Invalid fixture label')
        items[key] = text
    return items


def eligible(q, passage):
    """Conservative, narrow English patterns. No answer key access."""
    if RISK.search(passage):
        return False
    if not q:
        return True
    keys = terms(q)
    if not keys or not keys - {'day','time','number'}:
        return False
    tokens = terms(passage)
    query = q.lower()
    if query.startswith('how many '):
        noun = query.split()[2].strip('?')
        return keys <= tokens and bool(re.search(r'\b'+COUNT+r'\s+'+re.escape(noun)+r'\b',passage,re.I))
    if 'day' in keys:
        return keys-{'day'} <= tokens and len(DAY.findall(passage))==1
    if not keys <= tokens:
        return False
    if query.startswith('where '):
        return bool(re.search(r'\b(?:in|at|inside) [A-Z][\w-]+',passage))
    if query.startswith('who '):
        return bool(re.search(r'\b(?:is|was|named) [A-Z][a-z]+ [A-Z][a-z]+',passage))
    if query.startswith(('what is ','what was ')):
        subject = query.split(' ',2)[2].removeprefix('the ').rstrip('?')
        return bool(re.search(r'\b'+re.escape(subject)+r' (is|was) \w',passage,re.I))
    return False


def select(source,q):
    ranked = sorted(source,key=lambda k:-len(terms(q or '') & terms(source[k])))
    choices = {k:source[k] for k in ranked[:5]}
    count = min(3,len(choices)) if not q else 1
    schema = {'type':'object','properties':{'ids':{'type':'array','minItems':1,
        'maxItems':count,'items':{'type':'string','enum':[*choices,UNKNOWN]}}},
        'required':['ids'],'additionalProperties':False}
    response = read('generate',model=MODEL,system=PROMPT,stream=False,format=schema,
        prompt=json.dumps({'task':q or 'summary','passages':choices}),
        options=dict(num_ctx=4096,num_predict=512,temperature=0,seed=42))
    if not response.get('done') or response.get('done_reason')=='length':
        return []
    try:
        data = json.loads(response['response'])
        if not isinstance(data,dict) or set(data)!={'ids'}:
            return []
        ids = data['ids']
        if not isinstance(ids,list) or not 1<=len(ids)<=count or not all(
                isinstance(k,str) and k in choices for k in ids):
            return []
        return ids
    except (ValueError,KeyError,TypeError):
        return []


def clashes(source):
    """Flag differing values for the same simple subject and relation."""
    groups = {}
    for k, passage in source.items():
        for sentence in re.split(r'(?<=[.!?])\s+',passage.lower()):
            match = re.match(r'(.+? (?:is|was|meets|opens|starts|costs|has|contains|brings)) (.+)',sentence)
            if match:
                groups.setdefault(match[1],{}).setdefault(match[2],set()).add(k)
    return {k for g in groups.values() if len(g)>1 for ids in g.values() for k in ids}


def validated(source, q, ids, first=False):
    # Only source text can reach the display. Ambiguity checks cover the whole fixture.
    if not ids or any(k not in source for k in ids):
        return []
    supported = [k for k,v in source.items() if eligible(q,v)]
    if not first:
        excluded = clashes(source)
        if q:
            # An independent extractive path can recover a missed direct match.
            if len(supported)!=1 or supported[0] in excluded:
                return []
            ids = supported
        else:
            supported = [k for k in supported if k not in excluded]
            ids = list(dict.fromkeys(k for k in ids+supported if k in supported))[:3]
    if q and (ids!=supported or len(supported)!=1):
        return []
    if q and any(RISK.search(v) and terms(q)-{'day'} <= terms(v) for v in source.values()):
        return []
    return [(k,source[k]) for k in dict.fromkeys(ids) if k in supported]


def display(rows):
    return ' | '.join(f'[{k}] {text}' for k,text in rows) or 'UNKNOWN: insufficient or conflicting evidence in the reviewed text.'


def run(docs,questions,label):
    print(label)
    requests = [(d,q) for d,q,_ in questions]+[(i,None) for i in range(len(docs))]
    times = []
    for i,(d,q) in enumerate(requests,1):
        t = perf_counter()
        source = parse(docs[d])
        ids = select(source,q)
        rows = validated(source,q,ids,first='--first' in sys.argv)
        result = display(rows)
        times.append(round(perf_counter()-t,3))
        print(i,','.join(ids) or '-', '=>', result)
    print('seconds',times,'medians Q/A and summary',median(times[:-len(docs)]),median(times[-len(docs):]))


if __name__=='__main__':
    from transfer import DOCS, TESTS
    verify()
    docs = cases()
    source = parse(docs[0])
    assert validated(source,QUESTIONS[0][1],['L2']) == [('L1',source['L1'])]
    assert not validated(source,QUESTIONS[0][1],['O1'])
    assert not validated(source,QUESTIONS[0][1],['L99'])
    assert 'Tuesday' not in display(validated(source,QUESTIONS[0][1],['L1']))
    assert not validated(source,QUESTIONS[0][1],[])
    unload()
    monitor = Monitor()
    try:
        sleep(3)
        t = perf_counter()
        select({'P1':'A sample meeting is on Monday.'},'Which day is the meeting?')
        print('warmup',round(perf_counter()-t,3))
        model = read('ps')['models'][0]
        assert model['context_length']==4096
        print('VRAM',model['size_vram'])
        start = len(monitor.rows)
        for n in (1,2):
            run(docs,QUESTIONS,'original '+str(n))
        run(DOCS,TESTS,'transfer')
        if '--first' not in sys.argv:
            from blind import NOTES, CHECKS
            run(NOTES,CHECKS,'fresh')
        samples = monitor.rows[start:]
        print('warm peaks',len(samples),list(map(max,zip(*samples))))
        verify()
    finally:
        monitor.finish()
        unload()
