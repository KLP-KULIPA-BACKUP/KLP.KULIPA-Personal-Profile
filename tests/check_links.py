import io, re
from pathlib import Path

dist = Path('E:/KLP.KULIPA/dist/docs')
broken = []
total = 0
pat = re.compile(r'href="(notes/[^"]+|intj/[^"]+)/index\.html"')
for page in ['index.html', 'notes.html', 'intj.html']:
    t = io.open(dist / page, encoding='utf-8').read()
    for m in pat.finditer(t):
        total += 1
        href = m.group(1)
        if not (dist / href / 'index.html').exists():
            broken.append((page, href))
print('total article links:', total)
print('broken:', len(broken))
for b in broken[:40]:
    print('  MISSING', b)
