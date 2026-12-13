"""Supplemental synthetic parser probes, not production upload validation."""
import ctypes as c
from io import BytesIO
from zipfile import ZipFile
from fixtures import extract, pdf, sized
from pypdf import PdfReader, PdfWriter


def peak():
    counters = (c.c_ulonglong*10)()
    assert c.windll.kernel32.K32GetProcessMemoryInfo(c.c_void_p(-1), counters, c.sizeof(counters))
    return round(counters[1]/1048576,2)


print('initial peak MiB', peak())
for n in (1000,10000,30000):
    text = sized(n)
    data = pdf([text[i:i+75] for i in range(0,n,75)])
    assert ''.join(extract(data,'pdf')) == text
    print(n,'cumulative peak MiB', peak())

buf = BytesIO()
writer = PdfWriter()
writer.add_page(PdfReader(BytesIO(pdf(['']))).pages[0])
writer.pages[0]['/Contents'].set_data(
    b'q 80 0 0 80 50 50 cm BI /W 1 /H 1 /CS /G /BPC 8 ID \x00 EI Q')
writer.write(buf)
assert not ''.join(extract(buf.getvalue(),'pdf')).strip()
print('image only: no text')
buf = BytesIO()
with ZipFile(buf,'w') as package:
    package.writestr('word/document.xml','<document/>')
    package.writestr('[Content_Types].xml','<Types/>')
print('DOCX-like ZIP outside PDF/TXT allowlist',buf.getvalue()[:4])
normalized = extract(b'One\r\n\r\nTwo','txt')
assert normalized == ['One','Two']
print('CRLF paragraph identity verified')
