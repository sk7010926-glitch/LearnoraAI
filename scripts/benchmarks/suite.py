"""Local-only model tests. No pull or cloud endpoint."""
import ctypes
import sys
import time
from urllib.error import HTTPError
from fixtures import cases, sized
from trial import Monitor, timed, verify, unload, read, infer, task


# Source, question, expected answer and supporting label (None means abstain).
QUESTIONS = [
    (0,'Which day is the seminar?', 'Friday L1'),
    (0,'Where does the seminar meet?', 'Cedar Hall L1'),
    (0,'Who is the tutor?', 'Mira Vale L2'),
    (0,'How many maps does the tutor bring?', 'six L2'),
    (0,'What is the final activity?', 'river survey L3'),
    (1,'Which day is the workshop?', 'Tuesday O1'),
    (1,'Where does the workshop meet?', 'Elm Hall O1'),
    (1,'Who is the tutor?', 'Ben Park O2'),
    (1,'How many lenses does the tutor bring?', 'nine O2'),
    (1,'What is the final activity?', 'moon sketch O4'),
    (0,'What is the seminar start time?', None),
    (0,'What is the tutor phone number?', None),
    (1,'What is the definitive current entry fee?', None),
    (1,'What is the room capacity?', None),
    (1,'Which notice was written first according to a verifiable date?', None)]
# Summary keys per document: meeting day, tutor name, final activity.
# Negative control: "Lumen meets Tuesday [L1]" resolves but contradicts L1.


def quality(ctx, docs):
    for repeat in (1,2):
        print('quality',ctx,repeat)
        for i,(d,q,_) in enumerate(QUESTIONS+[(0,None,None),(1,None,None)],1):
            metrics, answer = infer(ctx,task(docs[d],q))
            print(i,metrics[0],answer.replace('\n',' / '))


def workload(ctx):
    for n in (1000,10000,30000):
        text = sized(n)
        half = 4500 if ctx==4096 else 9000
        if n > 2*half:
            text = text[:half]+' ... '+text[-half:]
        for q in [None,'What is the final activity?']:
            print('workload',ctx,n,'qa' if q else 'summary',len(text))
            timed(ctx,task('[P1] '+text,q))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    verify()
    power = (ctypes.c_ubyte*12)()
    assert ctypes.windll.kernel32.GetSystemPowerStatus(power)
    print('AC',power[0])
    docs = cases()
    try:
        read('generate',model='learnora-missing-test:local',prompt='synthetic',stream=False)
        raise RuntimeError('Unexpected model response')
    except HTTPError as exc:
        print('missing',exc.code,exc.read()[:140])
        assert exc.code == 404
    verify()
    unload()
    m = Monitor()
    try:
        time.sleep(3)
        print('idle',m.rows[-1] if m.rows else 'unavailable')
        for ctx in (4096,8192):
            start = len(m.rows)
            workload(ctx)
            quality(ctx,docs)
            rows = m.rows[start:]
            print('peaks',ctx,len(rows),list(map(max,zip(*rows))))
            verify()
    finally:
        m.finish()
        unload()
