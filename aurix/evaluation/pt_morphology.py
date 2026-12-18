"""Pre-registered synthetic PT-BR morphology fixture (2026-12-17).

NEW synthetic data, generated deterministically here; the spent
NFCorpus/FiQA/ArguAna sets are not touched.  40 target documents
carry an infinitive verb + singular noun; fillers carry generic
terms, plus 30 ``registro`` repeaters for the partial arm and 10
gender-ambiguous pairs (``segura``/``seguro`` style) for the
collision arm.  Arms over the same index:

- morph (40): gerund + plural-noun queries -- both terms OOV,
  edit distance > 2 from the document forms, so the relaxed
  baseline is empty and typo rescue cannot fire;
- partial (20): exact common term + gerund -- AND empty, the
  relaxed baseline ranks by the common term alone and the
  target is buried under the repeaters;
- correct (20): infinitive + singular verbatim (no-regression
  arm -- results must be identical to the baseline);
- nonsense (20): terms with no morphological variant in the
  vocabulary (harm arm -- must stay empty);
- ambiguous (10): plural query whose two gender variants both
  exist in the vocabulary (collision arm -- must stay identical
  to the baseline, never guessed).

Gate frozen BEFORE first execution (docs/PT_MORPHOLOGY.md):
morph and partial target Recall@10 delta >= +0.50 vs relaxed
baseline, one-sided paired sign test p < 0.01 on morph, no
baseline-only case in either rescue arm, correct identical
20/20, nonsense rescued 0/20, ambiguous identical 10/10,
rescue p95 latency < 80 ms/query on this fixture.  Synthetic
evidence only measures the mechanism; promotion needs a real
consenting corpus and Lucas's decision.
"""

from __future__ import annotations

import math
import time
from typing import Any

from aurix.content_index import ContentIndex
from aurix.pt_morphology import search_pt_morphology

# (infinitive, singular noun, plural noun); document forms are
# infinitive + singular, morph queries are gerund + plural.
_PAIRS = (
    ("navegar", "pagina", "paginas"),
    ("assinar", "documento", "documentos"),
    ("configurar", "rede", "redes"),
    ("pesquisar", "arquivo", "arquivos"),
    ("baixar", "programa", "programas"),
    ("enviar", "mensagem", "mensagens"),
    ("salvar", "foto", "fotos"),
    ("imprimir", "papel", "papeis"),
    ("conectar", "cabo", "cabos"),
    ("atualizar", "sistema", "sistemas"),
    ("proteger", "senha", "senhas"),
    ("escrever", "texto", "textos"),
    ("aprender", "idioma", "idiomas"),
    ("vender", "produto", "produtos"),
    ("receber", "pacote", "pacotes"),
    ("abrir", "janela", "janelas"),
    ("partir", "viagem", "viagens"),
    ("assistir", "filme", "filmes"),
    ("decidir", "preco", "precos"),
    ("permitir", "acesso", "acessos"),
    ("comprar", "livro", "livros"),
    ("fechar", "porta", "portas"),
    ("limpar", "quarto", "quartos"),
    ("cozinhar", "receita", "receitas"),
    ("plantar", "arvore", "arvores"),
    ("colher", "fruta", "frutas"),
    ("construir", "ponte", "pontes"),
    ("pintar", "parede", "paredes"),
    ("consertar", "carro", "carros"),
    ("dirigir", "caminhao", "caminhoes"),
    ("cuidar", "animal", "animais"),
    ("alimentar", "crianca", "criancas"),
    ("vacinar", "cidadao", "cidadaos"),
    ("registrar", "contrato", "contratos"),
    ("arquivar", "processo", "processos"),
    ("revisar", "relatorio", "relatorios"),
    ("aprovar", "proposta", "propostas"),
    ("entregar", "encomenda", "encomendas"),
    ("rastrear", "pedido", "pedidos"),
    ("bloquear", "conta", "contas"),
)
_GENDER_PAIRS = (
    ("segura", "seguro"), ("pronta", "pronto"),
    ("nova", "novo"), ("alta", "alto"), ("certa", "certo"),
    ("clara", "claro"), ("justa", "justo"),
    ("larga", "largo"), ("curta", "curto"),
    ("rapida", "rapido"),
)
_GENERIC = "contexto geral nota processo item"


def _gerund(verb: str) -> str:
    return verb[:-2] + {"ar": "ando", "er": "endo",
                        "ir": "indo"}[verb[-2:]]


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for i in range(300):
        index.register("syn", f"filler-{i}", title=f"geral{i}",
                       body=f"{_GENERIC} item{i}")
    for i in range(30):
        index.register("syn", f"repeater-{i}",
                       title="registro registro registro",
                       body=f"registro {_GENERIC}")
    for i, (verb, noun, _plural) in enumerate(_PAIRS):
        index.register("syn", f"target-{i}",
                       title=f"{verb} {noun}",
                       body=f"{verb} {noun} registro detalhe{i}")
    for i, (fem, masc) in enumerate(_GENDER_PAIRS):
        index.register("syn", f"amb-fem-{i}",
                       title=f"{fem} ctxa{i}", body=f"{fem} ctxa{i}")
        index.register("syn", f"amb-masc-{i}",
                       title=f"{masc} ctxb{i}", body=f"{masc} ctxb{i}")
    arms = {
        "morph": [(f"{_gerund(verb)} {plural}", f"target-{i}")
                  for i, (verb, _noun, plural)
                  in enumerate(_PAIRS)],
        "partial": [(f"registro {_gerund(verb)}", f"target-{i}")
                    for i, (verb, _noun, _plural)
                    in enumerate(_PAIRS[:20])],
        "correct": [(f"{verb} {noun}", f"target-{i}")
                    for i, (verb, noun, _plural)
                    in enumerate(_PAIRS[:20])],
        "nonsense": [(f"zxqw{i}vbnm", None) for i in range(20)],
        "ambiguous": [(f"{fem}s ctxa{i}", f"amb-fem-{i}")
                      for i, (fem, _masc)
                      in enumerate(_GENDER_PAIRS)],
    }
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k) for k in range(only_rescue, n + 1)) \
        / 2 ** n


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in ("morph", "partial"):
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_pt_morphology(index, query, limit=10)
            latencies_ms.append(
                (time.perf_counter() - start) * 1000)
            b = target in {h["id"] for h in base}
            m = target in {h["id"] for h in hits}
            base_ok += b
            rescue_ok += m
            only_rescue += m and not b
            only_base += b and not m
        n = len(arms[arm])
        out[f"n_{arm}"] = n
        out[f"baseline_{arm}_recall_at_10"] = base_ok / n
        out[f"rescue_{arm}_recall_at_10"] = rescue_ok / n
        out[f"{arm}_delta"] = (rescue_ok - base_ok) / n
        out[f"{arm}_only_rescue"] = only_rescue
        out[f"{arm}_only_baseline"] = only_base
        out[f"{arm}_sign_test_p_one_sided"] = _sign_p(
            only_rescue, only_base)
    identical = 0
    for query, _target in arms["correct"]:
        base = index.search(query, limit=10)
        hits = search_pt_morphology(index, query, limit=10)
        stripped = [{k: v for k, v in h.items()
                     if k not in ("pt_morphology",
                                  "morphology_map",
                                  "transformed_query")}
                    for h in hits]
        identical += stripped == base and all(
            h["pt_morphology"] is False for h in hits)
    out["n_correct"] = len(arms["correct"])
    out["correct_identical"] = identical
    out["n_nonsense"] = len(arms["nonsense"])
    out["nonsense_rescued"] = sum(
        bool(search_pt_morphology(index, query, limit=10))
        for query, _target in arms["nonsense"])
    amb_identical = 0
    for query, _target in arms["ambiguous"]:
        base = index.search(query, limit=10)
        hits = search_pt_morphology(index, query, limit=10)
        stripped = [{k: v for k, v in h.items()
                     if k not in ("pt_morphology",
                                  "morphology_map",
                                  "transformed_query")}
                    for h in hits]
        amb_identical += stripped == base and all(
            h["pt_morphology"] is False for h in hits)
    out["n_ambiguous"] = len(arms["ambiguous"])
    out["ambiguous_identical"] = amb_identical
    latencies_ms.sort()
    out["rescue_p95_ms"] = latencies_ms[
        min(len(latencies_ms) - 1,
            int(math.ceil(0.95 * len(latencies_ms))) - 1)]
    return out
