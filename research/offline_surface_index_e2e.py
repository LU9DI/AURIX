"""Ciclos offline/superficie/indice (fixtures locais, externas==0).

Gate fixado ANTES de implementar (2026-12-14). PASSOU iff:
1. Indice: 20 buscas pt-BR sem acento acham titulo acentuado em
   top-1; 10 controles negativos (ausente/AND parcial) 0 hits;
   ranking titulo>corpo mantido.
2. Offline: persistencia local do indice (save/load atomico c/
   checksum) roundtrip de 50 entradas identico (entries+busca) e
   superficie restaurada apos "restart" (indice+snapshot novos);
   8 arquivos adulterados rejeitados com destino intacto.
3. Superficie: fechar espaco nao-atual e atual, desfixar aba e
   historico back/forward consistentes; snapshot/restore apos
   fechar; 4 fechamentos invalidos sem mutacao.
Limite honesto: fixtures locais; nao e claim de web ao vivo.
"""
from __future__ import annotations
import copy
import json
import os
import pathlib
import socket
import sys
import tempfile
from datetime import UTC, datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ["AURIX_OFFLINE"] = "1"
THRESHOLDS = {"external_attempts_max": 0, "accent_top1_min": 20,
 "accent_cases": 20, "negative_hits_max": 0, "negative_cases": 10,
 "persist_entries": 50, "tampered_rejected_min": 8,
 "tampered_cases": 8, "invalid_close_no_mutation_min": 4,
 "fixed_before_running": "2026-12-14"}
WORDS = ["navegação", "conteúdo", "público", "índice", "superfície",
 "conexão", "informação", "página", "histórico", "usuário",
 "segurança", "código", "música", "ciência", "saúde", "educação",
 "trânsito", "ônibus", "avião", "coração"]
def fold(w):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", w)
                   if not unicodedata.combining(c))

def main():
    attempts = {"n": 0}
    def blocked(*a, **k):
        attempts["n"] += 1
        raise AssertionError("external network")
    socket.create_connection = socket.getaddrinfo = blocked
    socket.socket.connect = blocked
    from aurix.content_index import ContentIndex
    from aurix.peerweb import EmbeddedSurface

    # 1. indice: acento/caixa
    idx = ContentIndex()
    for i, w in enumerate(WORDS):
        idx.register("web", f"w{i}", title=f"Guia de {w}",
                     body=f"texto sobre {w} detalhado",
                     links=[f"w{(i + 1) % len(WORDS)}"])
    idx.register("web", "corpo", title="Outro assunto",
                 body="navegação navegação navegação")
    top1 = sum(1 for i, w in enumerate(WORDS)
               if (h := idx.search(fold(w).upper()))
               and h[0]["id"] == f"w{i}")
    negatives = ["xilofone", "navegacao xilofone", "conteudo ausente",
                 "zzzz", "publico inexistente", "indice qqq",
                 "superficie nadaaqui", "conexao vazioo",
                 "pagina faltando", "usuario sumiuu"]
    neg_hits = sum(len(idx.search(q)) for q in negatives)
    ranking = idx.search("navegacao")[0]["id"] == "w0"

    # 2. offline: persistencia + restart superficie
    big = ContentIndex()
    for i in range(50):
        big.register("web", f"p{i}", title=f"Página {i} navegação",
                     body=f"conteúdo {i} " * (i % 5 + 1),
                     links=[f"p{(i + 1) % 50}"])
    surf = EmbeddedSurface.from_index(big, host="aegis")
    surf.open("web--p0")
    surf.follow_link(0)
    surf.pin_tab("web--p5")
    snap = surf.snapshot()
    with tempfile.TemporaryDirectory() as td:
        path = pathlib.Path(td) / "index.json"
        big.save_to(path)
        fresh = ContentIndex()
        fresh.load_from(path)
        roundtrip = (fresh.entries() == big.entries()
                     and fresh.search("navegacao", limit=5)
                     == big.search("navegacao", limit=5))
        surf2 = EmbeddedSurface.from_index(fresh, host="aegis")
        surf2.restore(snap)
        restart = (surf2.state()["current"] == "web--p5"
                   and surf2.state()["tabs"] == ["web--p5"]
                   and len(surf2.spaces) == 3)
        raw = json.loads(path.read_text())
        variants = []
        v = copy.deepcopy(raw)
        v["entries"][0]["body"] = "adulterado"
        variants.append(json.dumps(v))                    # checksum
        variants.append(path.read_text()[:200])           # truncado
        v = copy.deepcopy(raw)
        v["version"] = 99
        variants.append(json.dumps(v))                    # versao
        v = copy.deepcopy(raw)
        v["entries"][0]["token"] = "x"
        variants.append(json.dumps(v))                    # credencial
        v = copy.deepcopy(raw)
        v["entries"].append({**v["entries"][0], "body": "conflito"})
        variants.append(json.dumps(v))                    # duplicado
        variants.append("{nao-json")                      # JSON invalido
        variants.append(json.dumps({"version": 1}))       # forma errada
        v = copy.deepcopy(raw)
        v["sha256"] = "0" * 64
        variants.append(json.dumps(v))                    # digest falso
        rejected = 0
        for text in variants:
            bad = pathlib.Path(td) / "bad.json"
            bad.write_text(text)
            dest = ContentIndex()
            dest.register("keep", "k1", title="Manter", body="intacto")
            try:
                dest.load_from(bad)
            except Exception:
                if len(dest) == 1 and dest.get("keep", "k1"):
                    rejected += 1

    # 3. superficie: fechar/desfixar/historico
    s = EmbeddedSurface.from_index(idx, host="aegis")
    for i in range(5):
        s.open(f"web--w{i}")
    s.pin_tab("web--w1")
    s.pin_tab("web--w3")
    s.close_space(2)                      # nao-atual (w2)
    after_close = ([sp.url for sp in s.spaces]
                   == ["web--w0", "web--w1", "web--w3", "web--w4"]
                   and s.current.url == "web--w4"
                   and s.back().url == "web--w3"
                   and s.forward().url == "web--w4")
    s.close_space(3)                      # atual (w4) -> historico w3
    close_current = s.current.url == "web--w3"
    s.close_tab(0)                        # desfixa w1, espaco fica
    unpin = ([sp.url for sp in s.tabs] == ["web--w3"]
             and len(s.spaces) == 3)
    s2 = EmbeddedSurface.from_index(idx, host="aegis")
    s2.restore(s.snapshot())
    snap_ok = (s2.state()["current"] == "web--w3"
               and len(s2.spaces) == 3)
    before = s.state()
    invalid = 0
    for fn in (lambda: s.close_space(99), lambda: s.close_space(-1),
               lambda: s.close_space("x"), lambda: s.close_tab(99)):
        try:
            fn()
        except Exception:
            if s.state() == before:
                invalid += 1

    result = {"thresholds": THRESHOLDS, "accent_top1": top1,
     "negative_hits": neg_hits, "ranking_title_over_body": ranking,
     "persist_roundtrip_50": roundtrip, "restart_surface": restart,
     "tampered_rejected": rejected, "close_noncurrent": after_close,
     "close_current_to_history": close_current, "unpin_keeps_space": unpin,
     "snapshot_after_close": snap_ok, "invalid_no_mutation": invalid,
     "external_attempts": attempts["n"],
     "ran_at": datetime.now(UTC).isoformat()}
    result["passed"] = (
        top1 >= 20 and neg_hits == 0 and ranking and roundtrip
        and restart and rejected >= 8 and after_close
        and close_current and unpin and snap_ok and invalid >= 4
        and attempts["n"] == 0)
    out = pathlib.Path(__file__).with_name(
        "results-offline-surface-index-2026-12-14.json")
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False))
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
