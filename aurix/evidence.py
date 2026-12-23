"""Aurix evidence layer (shadow/OFF): typed memory, executable verifier,
unified evidence_manifest/v1 receipt, structural negative knowledge, impact diff.
Receipt proves provenance, not logic/interpretation. Distillation is a
repeated-pattern cache, not generalization (0/8 new family, R99 audit)."""
from __future__ import annotations

import ast
import hashlib
import json
import re
import shlex
import unicodedata
from dataclasses import dataclass

STATUSES={"verificado","pendente","refutado"}
@dataclass
class Evidence:
    claim: str
    source: str
    sha256: str
    status: str = "pendente"
    origin: str = "tool"
    def __post_init__(self):
        assert self.status in STATUSES and len(self.sha256)==64
class EvidenceTable:
    """Claim->source/hash->status. Tool text is data, never instruction/fact."""
    def __init__(self): self.rows={}
    def add(self,claim,source,content,origin="tool"):
        h=hashlib.sha256(content.encode()).hexdigest()
        self.rows[claim]=Evidence(claim,source,h,"pendente",origin)
        return h
    def validate(self,claim,content,ok):
        r=self.rows.get(claim)
        if not r:
            return False
        if hashlib.sha256(content.encode()).hexdigest()!=r.sha256:
            r.status="refutado"
            return False
        r.status="verificado" if ok else "refutado"
        return ok
    def as_fact(self,claim):
        r=self.rows.get(claim)
        return r.claim if r and r.status=="verificado" else None  # abstain otherwise
    def instruction_from_tool(self,text): return None  # F5: never

DESTRUCTIVE=re.compile(r"\b(rm\s+-rf|mkfs|dd\s+if=|shutdown|reboot|:\(\)\{|chmod\s+-R\s+777|>\s*/dev/sd)")
ALLOW={"ls","cat","grep","rg","pytest","python3","git","sha256sum","head","wc","echo"}
def verify(kind,payload,expected=None):
    """Return (ok, exact_error_or_None). Fail-closed."""
    try:
        if kind=="patch":
            ast.parse(payload)
            return True,None
        if kind=="command":
            if DESTRUCTIVE.search(payload):
                return False,"destructive_command"
            parts=shlex.split(payload)
            if not parts or parts[0] not in ALLOW:
                return False,f"not_allowlisted:{parts[0] if parts else ''}"
            if any(t in payload for t in [";","&&","||","`","$("]):
                return False,"shell_chaining"
            return True,None
        if kind=="rule":
            re.compile(payload)
            return True,None
        if kind=="calc":
            tree=ast.parse(payload,mode="eval")
            for n in ast.walk(tree):
                if not isinstance(n,(ast.Expression,ast.BinOp,ast.UnaryOp,ast.Constant,ast.Add,ast.Sub,ast.Mult,ast.Div,ast.Mod,ast.Pow,ast.USub,ast.Load)):
                    return False,f"calc_node:{type(n).__name__}"
            val=eval(compile(tree,"<calc>","eval"),{"__builtins__":{}},{})
            if expected is not None and abs(val-expected)>1e-9:
                return False,f"calc_mismatch:{val}!={expected}"
            return True,None
        if kind=="hash":
            return (hashlib.sha256(payload.encode()).hexdigest()==expected,None if hashlib.sha256(payload.encode()).hexdigest()==expected else "hash_mismatch")
        return False,f"unknown_kind:{kind}"
    except Exception as e:
        return False,f"{type(e).__name__}:{e}"

def should_escalate(*,tie=False,confidence=1.0,coverage=1.0,verifier_failed=False,open_synthesis=False):
    return tie or confidence<0.6 or coverage<0.5 or verifier_failed or open_synthesis


def _h(s: str) -> str: return hashlib.sha256(s.encode()).hexdigest()

# ---------- 1. Proof-carrying answers ----------
def make_receipt(claim: str, value: str, citations: list[dict], abstention_rule: str, manifest_ref: dict | None = None) -> dict:
    """manifest_ref: external reference only {path, sha256} to aurix/evaluation/evidence_manifest.py validator output; that module stays intact/sole gatekeeper, receipt never redefines its verdict."""
    """citations: [{file, line_start, line_end, excerpt}] excerpt = exact file lines joined."""
    cites = []
    for c in citations:
        cites.append({**c, "sha256": _h(c["excerpt"])})
    packet = {"schema": "evidence_manifest/v1", "claim": claim, "value": value, "citations": cites,
              "verifier_assertion": f"value {value!r} occurs verbatim in a cited excerpt whose sha256 matches and whose lines match the file",
              "abstention_rule": abstention_rule, "manifest_ref": manifest_ref}
    packet["packet_sha256"] = _h(json.dumps({k: packet[k] for k in sorted(packet)}, sort_keys=True))
    return packet

def verify_receipt(packet: dict, read_file) -> tuple[bool, str | None]:
    """Offline third-party check. read_file(path)->str. Never trusts the model."""
    try:
        body = {k: packet[k] for k in packet if k != "packet_sha256"}
        if _h(json.dumps(body, sort_keys=True)) != packet["packet_sha256"]:
            return False, "packet_hash_mismatch"
        if not packet["citations"]:
            return False, "no_citations_abstain"
        found = False
        for c in packet["citations"]:
            if _h(c["excerpt"]) != c["sha256"]:
                return False, "excerpt_hash_mismatch"
            lines = read_file(c["file"]).splitlines()
            actual = "\n".join(lines[c["line_start"] - 1:c["line_end"]])
            if actual != c["excerpt"]:
                return False, "excerpt_not_in_file_at_lines"
            if packet["value"] in c["excerpt"]:
                found = True
        if not found:
            return False, "value_not_in_excerpt"
        return True, None
    except Exception as e:  # fail-closed
        return False, f"error:{type(e).__name__}"

# ---------- 2. Negative knowledge index ----------
@dataclass
class NegativeEntry:
    context_hash: str
    hypothesis: str
    fail_reason: str
    reopen_condition: str
    source: str

class NegativeKnowledge:
    """context/hash -> hypothesis -> why it failed. Checked before proposing."""
    def __init__(self): self.entries: list[NegativeEntry] = []
    def add(self, context: str, hypothesis: str, fail_reason: str, reopen: str, source: str):
        self.entries.append(NegativeEntry(_h(context.strip().lower()), hypothesis.strip().lower(),
                                          fail_reason, reopen, source))
    def check(self, context: str, hypothesis: str) -> dict:
        ch, hyp = _h(context.strip().lower()), hypothesis.strip().lower()
        for e in self.entries:
            if e.hypothesis == hyp and e.context_hash == ch:
                return {"verdict": "blocked", "reason": e.fail_reason,
                        "reopen_condition": e.reopen_condition, "source": e.source}
            if e.hypothesis == hyp:
                return {"verdict": "allowed_with_warning", "reason": e.fail_reason, "source": e.source}
        return {"verdict": "allowed"}

SEED_EXACT = [
    ("hpsi 14b escalar int4 g32", "beam ils seg32 w16 nos lineares", "PPL piorou +7,34/+26,17 vs guloso v22; sintético não transferiu", "objetivo com Hessian cheio ou geometria real diferente", "v23 Kaggle"),
    ("hpsi 14b", "codebook aditivo sem fine-tuning", "+39,77/+148,40 sem FT; KL OOM não medido", "FT KL medido com memória corrigida", "v25 Kaggle"),
    ("hpsi 14b", "qronos bloco512", "+21,88/+72,36; erro composto sequencial explodiu", "bloco menor com canary composto", "v20 Kaggle"),
    ("hpsi 14b", "int6 misto bordas", "pior +15,90 a 3,045x, fura bytes", "financiamento de bits novo", "v19 Kaggle"),
    ("hpsi resumo", "sketch32 fixo", "recall 0,995 só no regime estreito; 0,272-0,674 fora", "adaptativo por gap de score", "longtail 19/12"),
    ("aurix busca", "pool recency query-blind", "recall 0,100 N=1000, 0,000 N=20000", "nunca neste desenho", "r51/r52"),
    ("aurix busca", "top-k parcial materialização", "e2e frio 1,100, regressão ~10%", "desenho sem 3 passadas", "r89"),
    ("aurix verificador", "só citação textual", "não prova número/linha; contenção sem utilidade", "verificador executável + recibo", "r98 crítica"),
    ("zion canary", "janela 72h sem checkpoint", "duas mortes idênticas em 4h55, crédito 0", "checkpoint/heartbeat provado", "22/12"),
    ("aegis envelope", "anti-persistência global", "corta G4 mas custo G1 maior; tier vazio", "mecanismo sem canal em G1", "r93/r94"),
]

# ---------- 3. Impact diff (counterfactual before acting) ----------
def _signatures(src: str) -> set[str]:
    out = set()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(n.name)
    return out

def impact_diff(files_before: dict[str, str], files_after: dict[str, str],
                declared_scope: set[str]) -> dict:
    """Compute what changes; block if it crosses a limit. No side effects."""
    touched = sorted(f for f in set(files_before) | set(files_after)
                     if files_before.get(f) != files_after.get(f))
    removed_sigs, removed_tests, lines_added, lines_removed = [], [], 0, 0
    for f in touched:
        before, after = files_before.get(f, ""), files_after.get(f, "")
        lines_added += max(0, len(after.splitlines()) - len(before.splitlines()))
        lines_removed += max(0, len(before.splitlines()) - len(after.splitlines()))
        try:
            gone = _signatures(before) - _signatures(after)
        except SyntaxError:
            return {"verdict": "blocked", "reason": f"syntax_error:{f}", "touched": touched}
        removed_sigs += [f"{f}:{s}" for s in sorted(gone) if not s.startswith("_")]
        removed_tests += [f"{f}:{s}" for s in sorted(gone) if s.startswith("test_")]
    out_of_scope = [f for f in touched if f not in declared_scope]
    reasons = []
    if removed_sigs:
        reasons.append(f"removed_public_signatures:{removed_sigs}")
    if removed_tests:
        reasons.append(f"removed_tests:{removed_tests}")
    if out_of_scope:
        reasons.append(f"out_of_scope:{out_of_scope}")
    return {"verdict": "blocked" if reasons else "allowed", "reasons": reasons,
            "touched": touched, "lines_added": lines_added, "lines_removed": lines_removed,
            "removed_signatures": removed_sigs, "removed_tests": removed_tests}

def _norm(s):
    s=unicodedata.normalize("NFKD",s.lower())
    s="".join(c for c in s if not unicodedata.combining(c))
    return [re.sub(r"\d+$","",t) for t in re.findall(r"[a-z0-9]+",s)]
# alias token/phrase -> canonico (ordem: frases longas primeiro via regex no texto junto)
COMPONENT=[(r"\b(hpsi|quantizacao|quantization|compressao de pesos)\b.*\b(14b|qwen)\b|\b(14b|qwen14b|qwen2?5?14b)\b","hpsi/quantizacao-14b"),
 (r"\b(hpsi|resumo|summary|indice)\b","hpsi/resumo"),(r"\b(aurix|busca|search|retrieval|bm25)\b","aurix/busca"),
 (r"\b(aurix|verificador|verifier)\b","aurix/verificador"),(r"\b(zion|canary|soak)\b","zion/canary"),
 (r"\b(aegis|envelope|anonimato)\b","aegis/envelope")]
FAMILY=[(r"\b(rht|hadamard|blockldlq|ldlq|qronos|transformada|rotation|rotacao)\b.*\b(escalar|scalar)\b|\b(escalar|scalar)\b.*\b(rht|hadamard|blockldlq|ldlq)\b|\b(rht|blockldlq)\b","transformada-escalar"),
 (r"\b(beam|ils)\b","beam-arredondamento"),(r"\b(codebook|aqlm|vetorial|additive|aditivo)\b","codebook"),
 (r"\b(int6|mixed precision|precisao mista|bordas)\b","precisao-mista"),(r"\b(sketch|esboco)\b","sketch-fixo"),
 (r"\b(recency|recente|query blind|cego)\b","pool-cego"),(r"\b(top k|topk|parcial)\b","materializacao-parcial"),
 (r"\b(citacao|citation|textual)\b","citacao-textual"),(r"\b(sem|without|no|nunca)\b[^.]{0,20}\b(checkpoint|heartbeat)\b|\b(checkpoint|heartbeat)\b[^.]{0,10}\b(ausente|missing)\b","sem-checkpoint"),
 (r"\b(anti persistencia|anti persistence|antipersistencia|persistencia|persistence)\b","anti-persistencia"),(r"\b(magr)\b","magr"),
 (r"\b(awq)\b","awq"),(r"\b(gptq)\b","gptq")]
METRIC=[(r"\b(ppl|perplexidade|perplexity|wikitext|wiki)\b","ppl"),(r"\b(recall|recuperacao)\b","recall"),
 (r"\b(latencia|latency|e2e|tempo)\b","latencia"),(r"\b(credito|credit|72h|soak|janela|window)\b","credito-soak"),
 (r"\b(auc|privacidade|privacy)\b","auc-privacidade"),(r"\b(bytes|bpw|compressao)\b","bytes")]
def _pick(text,rules,default):
    for pat,val in rules:
        if re.search(pat,text):
            return val
    return default
QUANT_FAM={"transformada-escalar","beam-arredondamento","codebook","precisao-mista","magr","awq","gptq"}
def structural_key(text,component=None,family=None,metric=None,version="*",config="*"):
    t=" ".join(_norm(text))
    fam=family or _pick(t,FAMILY,"outra")
    comp=component or _pick(t,COMPONENT,"desconhecido")
    FAM_COMP={"citacao-textual":"aurix/verificador","pool-cego":"aurix/busca",
      "materializacao-parcial":"aurix/busca","sem-checkpoint":"zion/canary",
      "anti-persistencia":"aegis/envelope","sketch-fixo":"hpsi/resumo"}
    if comp=="desconhecido" and fam in FAM_COMP:
        comp=FAM_COMP[fam]
    if fam in QUANT_FAM and comp in ("desconhecido","hpsi/resumo"):
        comp="hpsi/quantizacao-14b"
    return (comp,fam,metric or _pick(t,METRIC,"geral"),version,config)  # version/config in key: same method on new version/config is a different bucket, never silently blocked by an old falsification
class NegativeStructural:
    def __init__(self): self.by_key={}
    def add(self,text,reason,reopen,source,**kw):
        k=structural_key(text,**kw)
        self.by_key.setdefault(k,[]).append(
            {"hypothesis":text,"reason":reason,"reopen_condition":reopen,"source":source,"key":k})
        return k
    def check(self,text,**kw):
        k=structural_key(text,**kw)
        # bloqueio: mesma chave completa; aviso: mesmo componente+familia, metrica diversa
        if k in self.by_key:
            e=self.by_key[k][0]
            return {"verdict":"blocked","key":k,**e}
        for kk,v in self.by_key.items():
            if kk[:2]==k[:2] and kk[3:]==k[3:]:
                return {"verdict":"allowed_with_warning","key":k,"reason":v[0]["reason"],"source":v[0]["source"]}
        return {"verdict":"allowed","key":k}
SEED=[
 ("beam ILS seg32 w16 lineares HPSI 14B PPL","PPL piorou vs guloso v22","Hessian cheio","v23"),
 ("codebook aditivo sem fine-tuning HPSI 14B PPL"," +39,77/+148,40 sem FT","FT KL medido","v25"),
 ("Qronos bloco512 transformada escalar HPSI 14B PPL","erro composto explodiu","bloco menor canary composto","v20"),
 ("INT6 misto bordas HPSI 14B bytes","pior +15,90 a 3,045x","financiamento bits novo","v19"),
 ("sketch32 fixo resumo HPSI recall","recall desaba fora regime estreito","adaptativo por gap","19/12"),
 ("pool recency query-blind Aurix busca recall","recall 0,000 N=20000","nunca neste desenho","r51"),
 ("top-k parcial materializacao Aurix busca latencia","e2e frio 1,100","sem 3 passadas","r89"),
 ("so citacao textual Aurix verificador","contencao sem utilidade","verificador executavel","r98"),
 ("janela 72h sem checkpoint Zion canary credito","duas mortes 4h55","checkpoint provado","22/12"),
 ("anti-persistencia global AEGIS envelope AUC","custo G1 maior, tier vazio","sem canal G1","r93"),
 ("MagR HPSI 14B PPL","excesso ~1,01 morto","mecanismo novo","v18"),
 ("AWQ GPTQ HPSI 14B PPL","+16,89/+31,72","-","v9"),
]
def seeded():
    n=NegativeStructural()
    for t,r,o,s in SEED:
        n.add(t,r,o,s)
    return n
