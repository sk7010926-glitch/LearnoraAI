"""Generate only two persistent synthetic fixtures. Boundary documents stay in memory."""
from hashlib import sha256
from io import BytesIO
from time import perf_counter
from statistics import median
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
from trial import FIX

PDF = ['The Lumen seminar meets on Friday in Cedar Hall.',
       'The tutor is Mira Vale. She brings six maps.',
       'The final activity is a river survey.']
TXT = ['The Orion workshop meets on Tuesday in Elm Hall.',
       'The tutor is Ben Park. He brings nine lenses.',
       'The first notice says entry costs two coins. The revised notice is undated and says five coins. Both notices claim to be current.',
       'The final activity is a moon sketch.']


def pdf(pages, padding=0, password=False):
    w = PdfWriter()
    font = DictionaryObject({NameObject('/'+k):NameObject('/'+v) for k,v in
        [('Type','Font'),('Subtype','Type1'),('BaseFont','Helvetica')]})
    for text in pages:
        page = w.add_blank_page(width=612, height=792)
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'):
            DictionaryObject({NameObject('/F1'):font})})
        stream = DecodedStreamObject()
        stream.set_data(('BT /F1 10 Tf 30 730 Td ('+text+') Tj ET').encode('ascii'))
        page[NameObject('/Contents')] = w._add_object(stream)
    if padding:
        w.add_metadata({'/Subject':'A'*padding})
    if password:
        w.encrypt('fixture')
    buf = BytesIO()
    w.write(buf)
    return buf.getvalue()


def extract(raw, kind):
    if kind == 'txt':
        return raw.decode('utf-8').replace('\r\n','\n').replace('\r','\n').split('\n\n')
    reader = PdfReader(BytesIO(raw))
    if reader.is_encrypted:
        raise ValueError('encrypted')
    return [page.extract_text() for page in reader.pages]


def cases():
    FIX.mkdir(parents=True,exist_ok=True)
    docs = []
    for name, data, expected in [('lumen.pdf',pdf(PDF),PDF),('orion.txt','\n\n'.join(TXT).encode(),TXT)]:
        path = FIX/name
        if not path.exists():
            path.write_bytes(data)
        if path.is_symlink() or path.read_bytes() != data:
            raise RuntimeError('Fixture differs from synthetic source')
        raw = data
        parts = extract(raw,path.suffix[1:])
        assert parts == expected
        print(name,len(raw),sha256(raw).hexdigest())
        prefix = name[0].upper()
        docs.append('\n'.join(f'[{prefix}{i}] {part}' for i,part in enumerate(parts,1)))
    return docs


def sized(n):
    start = 'The Lumen seminar meets on Friday. '
    end = ' The final activity is a river survey.'
    filler = 'Students review their field notes and compare maps. '
    return start + (filler*(n//len(filler)+1))[:n-len(start)-len(end)] + end


def limits():
    for n in (1000,10000,30000):
        text = sized(n)
        for kind in ('pdf','txt'):
            raw = pdf([text[i:i+75] for i in range(0,n,75)]) if kind=='pdf' else text.encode()
            runs = []
            for _ in range(4):
                t = perf_counter()
                result = ''.join(extract(raw,kind))
                runs.append(round((perf_counter()-t)*1000,4))
                assert result == text
            print(kind,n,len(raw),sha256(raw).hexdigest()[:12],runs,median(runs[1:]))
    for n in (29999,30000,30001):
        raw = sized(n).encode()
        assert len(extract(raw,'txt')[0]) == n
        print('text',n,n<=30000)
    edges()


def edges():
    for n in (5242879,5242880,5242881):
        pad = n-len(pdf(['Test'],1))+1
        raw = pdf(['Test'],pad)
        if len(raw)!=n:
            raw = pdf(['Test'], pad+n-len(raw))
        assert len(raw)==n
        print('bytes',n,n<=5242880,extract(raw,'pdf') if n<=5242880 else 'skip')
    print('mixed',extract(pdf(['one','','three']),'pdf'))
    for name,raw,kind in [('empty',b'','txt'),('space',b'  ','txt'),('invalid',b'\xff','txt'),
            ('corrupt',b'%PDF-1.4','pdf'),('encrypted',pdf(['x'],password=True),'pdf'),
            ('blank',pdf(['']),'pdf'),('renamed',b'hello','pdf'),('binary',b'\0\1','txt')]:
        try:
            parts=extract(raw,kind)
            print(name, 'nonblank' if ''.join(parts).strip() else 'blank')
        except Exception as exc:
            print(name,type(exc).__name__)


if __name__ == '__main__':
    cases()
    limits()
