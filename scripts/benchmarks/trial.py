"""Windows synthetic trials. Run with backend/.venv/Scripts/python.exe."""
import ctypes as c
import json
import os
import statistics
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

MODEL = 'gemma3:1b'
ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / 'backend/tests/fixtures'
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def api(route, **body):
    req = urllib.request.Request('http://127.0.0.1:11434/api/' + route,
        json.dumps(body).encode() if body else None, {'Content-Type': 'application/json'})
    return HTTP.open(req, timeout=240)


def read(route, **body):
    with api(route, **body) as response:
        return json.load(response)


def verify():
    models = read('tags')['models']
    assert len(models) == 1 and models[0]['digest'] == '97558784bdc9175075a72655bf360b15da17df6b3b9e5182af9f8c0c8e58ba7c'
    assert read('version')['version'] == '0.40.22'


def unload():
    active = read('ps')['models']
    if active:
        assert all(m['name'] == MODEL for m in active)
        read('generate', model=MODEL, keep_alive=0, stream=False)
    for _ in range(60):
        if not read('ps')['models']:
            return
        time.sleep(.5)
    raise RuntimeError('Still loaded')


def infer(ctx, prompt):
    start = time.perf_counter()
    first = None
    answer = ''
    with api('generate', model=MODEL, prompt=prompt, stream=True, keep_alive='5m',
             options=dict(num_ctx=ctx, num_predict=512, temperature=0, seed=42)) as response:
        for line in response:
            event = json.loads(line)
            if 'error' in event:
                raise RuntimeError(event['error'])
            answer += event['response']
            if answer and first is None:
                first = time.perf_counter() - start
    elapsed = time.perf_counter() - start
    assert event['done'] and event['done_reason'] != 'length'
    return [round(x, 3) for x in (elapsed, first, event['load_duration']/1e9)], answer.strip()


def snapshot():
    k = c.windll.kernel32
    t = (c.c_ulonglong * 3)()
    assert k.GetSystemTimes(*(c.byref(t, i*8) for i in range(3)))
    mem = (c.c_ulonglong * 8)()
    mem[0] = 64
    assert k.GlobalMemoryStatusEx(mem)
    # Enumerate process counters without additional Python packages.
    ids = (c.c_ulong * 8192)()
    size = c.c_ulong()
    assert c.windll.psapi.EnumProcesses(ids, c.sizeof(ids), c.byref(size))
    cpu = rss = 0
    names = set()
    for pid in ids[:size.value//4]:
        h = k.OpenProcess(0x1000, 0, pid)
        if not h:
            continue
        try:
            path = c.create_unicode_buffer(1024)
            if not k.QueryFullProcessImageNameW(h, 0, path, c.byref(c.c_ulong(1024))):
                continue
            name = os.path.basename(path.value).lower()
            if name not in ('ollama.exe', 'llama-server.exe') and pid != os.getpid():
                continue
            times = (c.c_ulonglong * 4)()
            counters = (c.c_ulonglong * 10)()
            if k.GetProcessTimes(h, *(c.byref(times, i*8) for i in range(4))):
                cpu += times[2]+times[3]
            if k.K32GetProcessMemoryInfo(h, counters, c.sizeof(counters)):
                rss += counters[2]
                names.add(name)
        finally:
            k.CloseHandle(h)
    return (t[0], t[1]+t[2], cpu, (mem[1]-mem[2])//1048576, rss//1048576, names)


class Monitor:
    def __init__(self):
        self.rows = []
        self.names = set()
        self.gpu = subprocess.Popen(['nvidia-smi','--query-gpu=utilization.gpu,memory.used',
            '--format=csv,noheader,nounits','-lms','1000'], stdout=subprocess.PIPE, text=True)
        self.last = snapshot()
        threading.Thread(target=self.collect, daemon=True).start()

    def collect(self):
        for line in self.gpu.stdout:
            old, new = self.last, snapshot()
            self.last = new
            delta = new[1]-old[1]
            if delta <= 0 or new[2] < old[2]:
                continue
            self.names.update(new[5])
            try:
                gpu = list(map(int,line.split(',')))
            except ValueError:
                print('GPU counter missing',line.strip())
                gpu = [-1,-1]
            self.rows.append([round(100*(1-(new[0]-old[0])/delta),1),
                round(100*(new[2]-old[2])/delta,1), *new[3:5], *gpu])

    def finish(self):
        self.gpu.terminate()
        print('counter coverage', sorted(self.names), 'samples', len(self.rows))


def task(source, question=None):
    instruction = ('Answer in one short sentence. Cite the supporting label in brackets. '
        'If missing, ambiguous or conflicting, output only UNKNOWN. Question: '+question
        if question else 'Summarize in three short bullets. End each with its supporting label in brackets.')
    return 'Use only these notes. Preserve exact source labels.\n'+source+'\n'+instruction


def timed(ctx, prompt):
    unload()
    times = []
    for i in range(4):
        metrics, answer = infer(ctx, prompt)
        if i == 0:
            model = read('ps')['models'][0]
            assert model['context_length'] == ctx
            print('VRAM bytes', model['size_vram'], 'reply', answer.replace('\n',' ')[:300])
        times.append(metrics)
    print('seconds total/first/load',times,'warm median',statistics.median(r[0] for r in times[1:]))


if __name__ == '__main__':
    verify()
    monitor = Monitor()
    try:
        time.sleep(3)
        print('idle',monitor.rows[-1] if monitor.rows else 'unavailable')
        timed(4096,task('[P1] The Lumen seminar meets on Friday.', 'When does Lumen meet?'))
        print('peaks',list(map(max,zip(*monitor.rows))))
    finally:
        monitor.finish()
