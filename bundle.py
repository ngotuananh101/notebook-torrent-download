import base64,json,zlib
from pathlib import Path
root=Path(__file__).resolve().parent
nb=root/'ponta-upload.ipynb'
doc=json.loads(nb.read_text())
files=['server.py','ui/index.html','ui/style.css','ui/app.js']
data={name:(root/name).read_text(encoding='utf8') for name in files}
blob=base64.b64encode(zlib.compress(json.dumps(data).encode(),9)).decode()
for cell in doc['cells']:
    if cell['cell_type']=='code':
        cell.update(outputs=[],execution_count=None)
        cell['source']=[f'snapshot = {blob!r}\n' if line.startswith('snapshot = ') else line for line in cell['source']]
nb.write_text(json.dumps(doc,ensure_ascii=False,indent=1))
