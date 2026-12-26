#!/usr/bin/env python3
"""Por que relevantes do lote selado seguem ausentes apos curtos: <50, segredo ou outro.
Somente leitura; nao ajusta nada."""
import importlib.util, json, re, sqlite3, zipfile
from collections import Counter
from pathlib import Path

ROOT = Path.home() / "workspace/aurix-corpus-maximo"
MAIN = Path.home() / "workspace/aurix-corpus-maximo-ingestao"
OUT = Path.home() / "workspace/aurix-curtos-pipeline-9m"
_spec = importlib.util.spec_from_file_location("orig_run", MAIN / "run.py")
_orig = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_orig)
SECRET, clean = _orig.SECRET, _orig.clean

sealed = json.loads((MAIN / 'fresh-sealed.json').read_text())
dbm = sqlite3.connect(f"file:{MAIN}/corpus.sqlite?mode=ro", uri=True)
alias_main = dict(dbm.execute('SELECT doc_id, kept_id FROM alias'))
dbs = sqlite3.connect(f"file:{OUT}/shorts.sqlite?mode=ro", uri=True)
alias_shorts = dict(dbs.execute('SELECT doc_id, kept_id FROM alias'))

missing = {}  # doc_id -> source
for c in sealed:
    for d in c['relevant']:
        kept = alias_main.get(d, d)
        if dbm.execute('SELECT 1 FROM dedup WHERE kept_id=? LIMIT 1', (kept,)).fetchone():
            continue
        if d in alias_shorts:
            continue
        if dbs.execute('SELECT 1 FROM cand WHERE doc_id=? AND dup9m=0 AND dup_short=0 LIMIT 1', (d,)).fetchone():
            continue
        missing[d] = c['source']
print('missing relevant doc_ids', len(missing), Counter(missing.values()))

reasons = Counter(); examples_len = []
by_source = {}
for d, src in missing.items():
    by_source.setdefault(src, set()).add(d.split(':', 1)[1])
for src, ids in by_source.items():
    found = 0
    with zipfile.ZipFile(ROOT / f'raw/beir/{src}.zip') as z:
        fn = [n for n in z.namelist() if n.endswith('corpus.jsonl')][0]
        with z.open(fn) as f:
            for line in f:
                # pre-filtro barato pelo id
                d = json.loads(line)
                if str(d['_id']) not in ids:
                    continue
                found += 1
                text = clean(d.get('text', ''))
                if len(text) < 50:
                    reasons[(src, 'curto_demais_<50')] += 1
                elif SECRET.search(text):
                    reasons[(src, 'segredo')] += 1
                else:
                    reasons[(src, 'outro_investigar')] += 1
                    examples_len.append((src, d['_id'], len(text)))
                if found == len(ids):
                    break
    reasons[(src, 'nao_encontrado_no_corpus')] += len(ids) - found
out = {f"{k[0]}|{k[1]}": v for k, v in sorted(reasons.items())}
print(json.dumps(out, indent=1))
print('outro examples', examples_len[:10])
(OUT / 'missing-reasons.json').write_text(json.dumps(
    dict(missing_total=len(missing), reasons=out, outro_examples=examples_len[:10]), indent=1))
