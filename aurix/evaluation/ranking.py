"""Held-out ranking evaluation on a labelled synthetic corpus.

Purpose: decide (maintainer's call) whether ``ranking="idf"`` in
``ContentIndex.search`` deserves to become the default. The earlier
fixture was author-written and biased toward rare terms; this corpus
is generated deterministically (fixed seed) from topic vocabularies
with varied document lengths and term frequencies, and relevance
grades come from each document's generating topic/subtopic -- not
from term rarity, title placement, or repetition, i.e. not from
either ranking's mechanics. It is synthetic and labelled as such:
it can falsify "idf always wins" and measure relative order quality
under realistic skew, but it is not a real-corpus claim and does
not by itself justify flipping the default.
"""

from __future__ import annotations

import math
import random
from typing import Any

from aurix.content_index import ContentIndex
from aurix.evaluation.retrieval_quality import (
    paired_delta_stats,
    paired_harness,
)

# (topic, subtopics, topic vocabulary); generic filler is shared.
_TOPICS = [
    ("saude", ["vacina", "nutricao", "exercicio"],
     "medico paciente tratamento doenca prevencao hospital clinica "
     "sintoma exame remedio terapia dieta sono pressao sangue"),
    ("energia", ["solar", "eolica", "bateria"],
     "eletricidade rede geracao consumo painel turbina armazenamento "
     "tarifa distribuicao demanda potencia renovavel usina cabo"),
    ("transporte", ["onibus", "bicicleta", "metro"],
     "cidade trajeto passageiro tarifa horario linha estacao "
     "congestionamento via ponte bairro centro viagem motorista"),
    ("clima", ["chuva", "seca", "temperatura"],
     "previsao tempo regiao oceano vento umidade frente fria "
     "estacao rio floresta emissao carbono atmosfera padrao"),
    ("educacao", ["escola", "universidade", "leitura"],
     "aluno professor aula curso livro biblioteca aprendizagem "
     "ensino avaliacao turma curriculo pesquisa diploma escola"),
    ("economia", ["emprego", "inflacao", "credito"],
     "mercado preco salario empresa banco juros investimento "
     "consumo producao comercio renda imposto crescimento setor"),
    ("tecnologia", ["software", "rede", "dados"],
     "computador sistema programa usuario servico seguranca "
     "aplicativo servidor protocolo arquivo interface codigo teste"),
    ("agricultura", ["plantio", "irrigacao", "colheita"],
     "solo safra fazenda semente fertilizante agua clima rural "
     "producao grao pasto maquina mercado preco regiao"),
    ("esporte", ["futebol", "corrida", "natacao"],
     "atleta treino competicao equipe vitoria campeonato torcida "
     "estadio recorde temporada tecnico jogo ponto medalha"),
    ("cultura", ["musica", "cinema", "teatro"],
     "artista obra publico festival historia tradicao exposicao "
     "livro palco tela som imagem critica patrimonio cidade"),
    ("moradia", ["aluguel", "condominio", "reforma"],
     "casa apartamento bairro rua preco contrato obra parede "
     "telhado cozinha quarto vizinho financiamento imovel area"),
    ("alimentacao", ["receita", "mercado", "restaurante"],
     "comida ingrediente cozinha sabor prato tempero forno "
     "fruta verdura carne pao cafe almoco jantar preco"),
]
_GENERIC = ("guia completo informacao importante sobre tema atual "
            "novo estudo resultado analise dados regiao ano pessoas "
            "forma uso qualidade servico publico geral local").split()


def build_corpus(seed: int = 20261215, docs_per_topic: int = 30):
    """Return (index, queries); queries carry graded qrels {id: grade}.

    Grade 2 = same topic and subtopic as the query, 1 = same topic,
    other subtopic, 0 otherwise (absent from qrels). Query text is
    the subtopic plus two topic words; documents are sampled with
    Zipf-like skew so common/rare term mixes occur naturally, and
    some relevant documents lack a query term (unretrievable under
    AND search -- identical for both rankings, same result set).
    """
    rng = random.Random(seed)
    idx = ContentIndex()
    meta: dict[str, tuple[str, str]] = {}
    for topic, subtopics, vocab in _TOPICS:
        words = vocab.split()
        weights = [1 / (i + 1) for i in range(len(words))]
        for j in range(docs_per_topic):
            sub = subtopics[j % len(subtopics)]
            n = rng.randint(25, 160)
            body_words = []
            for _ in range(n):
                r = rng.random()
                if r < 0.55:
                    body_words.append(rng.choices(words, weights)[0])
                elif r < 0.70:
                    body_words.append(sub)
                elif r < 0.85:
                    body_words.append(rng.choice(_GENERIC))
                else:  # cross-topic noise, as in real collections
                    other = rng.choice(_TOPICS)[2].split()
                    body_words.append(rng.choice(other))
            title_words = rng.choices(words, weights, k=3)
            if rng.random() < 0.5:
                title_words.insert(0, sub)
            doc_id = f"{topic}-{j}"
            idx.register("synthetic", doc_id,
                         title=" ".join(title_words),
                         body=" ".join(body_words))
            meta[doc_id] = (topic, sub)
    queries = []
    for topic, subtopics, vocab in _TOPICS:
        words = vocab.split()
        for sub in subtopics:
            # Two mid-frequency topic words (not head, not tail).
            text = f"{sub} {words[3]} {words[7]}"
            qrels = {doc_id: (2 if s == sub else 1)
                     for doc_id, (t, s) in meta.items() if t == topic}
            queries.append({"query": text, "qrels": qrels})
        # Broad query (no subtopic): grade 2 = any doc of the topic.
        # Real query mixes include broad/common-term searches, where
        # rare-term weighting has nothing to exploit.
        queries.append({
            "query": f"guia {words[0]} {words[1]}",
            "qrels": {doc_id: 2 for doc_id, (t, _s) in meta.items()
                      if t == topic}})
    return idx, queries


def _metrics(ranked_ids: list[str], qrels: dict[str, int]) -> dict:
    gains = [qrels.get(i, 0) for i in ranked_ids[:10]]
    dcg = sum(g / math.log2(k + 2) for k, g in enumerate(gains))
    ideal = sorted(qrels.values(), reverse=True)[:10]
    idcg = sum(g / math.log2(k + 2) for k, g in enumerate(ideal))
    first_rel = next((k for k, i in enumerate(ranked_ids)
                      if qrels.get(i, 0) == 2), None)
    return {"top1_grade2": bool(ranked_ids)
            and qrels.get(ranked_ids[0], 0) == 2,
            "rr": 0.0 if first_rel is None else 1 / (first_rel + 1),
            "ndcg10": dcg / idcg if idcg else 0.0}


def evaluate(idx: ContentIndex, queries: list[dict]) -> dict[str, Any]:
    """Mean metrics, per-query win/loss/tie and paired delta stats."""
    out: dict[str, Any] = {}
    per_query: dict[str, list[float]] = {}
    per_query_rr: dict[str, list[float]] = {}
    for ranking in ("current", "idf", "bm25"):
        rows = []
        for q in queries:
            ids = [h["id"] for h in idx.search(
                q["query"], limit=100, ranking=ranking)]
            rows.append(_metrics(ids, q["qrels"]))
        per_query[ranking] = [r["ndcg10"] for r in rows]
        per_query_rr[ranking] = [r["rr"] for r in rows]
        out[ranking] = {
            "top1_grade2": sum(r["top1_grade2"] for r in rows),
            "mrr": round(sum(r["rr"] for r in rows) / len(rows), 4),
            "ndcg10": round(sum(r["ndcg10"] for r in rows)
                            / len(rows), 4),
            "queries": len(rows),
        }
    for candidate in ("idf", "bm25"):
        wins = sum(a > b + 1e-9 for a, b in
                   zip(per_query[candidate], per_query["current"]))
        losses = sum(a < b - 1e-9 for a, b in
                     zip(per_query[candidate], per_query["current"]))
        out[f"{candidate}_vs_current_ndcg10"] = {
            "wins": wins, "losses": losses,
            "ties": len(queries) - wins - losses}
        # Paired uncertainty beside the mean delta (bootstrap CI95 +
        # sign-flip permutation p, fixed seed). Evidence for the
        # maintainer's gate decision only: it adds no gate criterion
        # and promotes nothing (BM25 stays opt-in).
        out[f"{candidate}_vs_current_paired"] = {
            "ndcg10": paired_harness(
                per_query[candidate], per_query["current"]),
            "mrr": paired_delta_stats(
                per_query_rr[candidate], per_query_rr["current"]),
        }
    return out
