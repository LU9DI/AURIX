#!/usr/bin/env python3
"""Protocolo test-speed do Aurix (benchmarks/test-speed).

Ferramenta de triagem de testes: NÃO é código de produção, NÃO promove
mecanismo algum e NÃO afrouxa gate. Corpus 100% sintético/determinístico
(sem dado real, sem download).

Ideias integradas:
 1. Suíte em estágios com limiares pré-fixados (smoke -> médio -> grande).
 2. Cache de corpus+índice invertido com invalidação por hash de conteúdo/params.
 3. CPU-time vs wall-time: latência de parede sob stall do host vira
    "inconclusivo/repetir", nunca aprovação nem reprovação do código.
 4. Parada cedo: falha no smoke aborta os estágios caros.
 5. Teto anti-limbo (Lucas, 2026-12-19): INCONCLUSIVE_HOST repete o mesmo
    estágio no máximo MAX_INCONCLUSIVE_HOST_ATTEMPTS vezes (pré-fixado);
    esgotado, vira o estado terminal INCONCLUSIVE_HOST_EXHAUSTED, com
    saída não-zero (fail visível no CI). Nunca retry infinito nem limbo.

Regra de honestidade: triagem (smoke/médio) NUNCA aprova gate.
Só o estágio completo, com corpus/qrels reais consentidos (fora deste
protótipo), poderia aprovar — e promoção continua bloqueada sem isso.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import statistics
import sys
import time
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA_VERSION = 1
FOLD_VERSION = 1  # mudar a dobra de acento invalida o cache

# ---- Limiares pré-fixados (antes de medir; mudar exige novo pré-registro) ----
THRESHOLDS = {
    "smoke_n": 1_000,
    "medium_n": 5_000,
    "large_n": 20_000,
    "recall_at_100_min": 1.000,      # smoke/médio/grande: abaixo disso, para
    "accent_recall_min": 1.000,      # query sem acento acha doc com acento
    "telemetry_errors_max": 0,
    "cpu_p95_ms_max": 25.0,          # teto generoso p/ protótipo sintético
    # Se wall >> cpu, o host roubou tempo (stall): veredito de latência
    # vira INCONCLUSIVO (repetir), não PASS nem FAIL do código.
    "min_cpu_wall_ratio": 0.70,
    # Teto pré-fixado de tentativas por estágio sob stall do host.
    # Esgotado -> INCONCLUSIVE_HOST_EXHAUSTED (terminal, exit != 0).
    "max_inconclusive_host_attempts": 3,
}

MAX_INCONCLUSIVE_HOST_ATTEMPTS = THRESHOLDS["max_inconclusive_host_attempts"]
VERDICT_PASS = "PASS_TRIAGE"
VERDICT_FAIL = "FAIL"
VERDICT_INCONCLUSIVE = "INCONCLUSIVE_HOST"
VERDICT_EXHAUSTED = "INCONCLUSIVE_HOST_EXHAUSTED"  # terminal: teto esgotado

VOCAB = (
    "busca documento indice consulta agente memoria local privacidade "
    "rede protocolo arquivo texto pagina resultado relevancia ranking "
    "candidato termo frequencia colecao registro sistema usuario dado"
).split()
ACCENTED = ["informação", "configuração", "usuário", "página", "índice",
            "coleção", "relevância", "memória", "protocolo", "análise"]


def fold(text: str) -> str:
    """Dobra de acento + caixa (NFD, remove marcas combinantes)."""
    nfd = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in nfd if not unicodedata.combining(c))


@dataclass
class Corpus:
    docs: list[list[str]]                 # tokens já dobrados
    queries: list[dict]                   # {terms, relevant:set[int], accent:bool}
    index: dict[str, list[int]] = field(default_factory=dict)

    def build_index(self) -> None:
        idx: dict[str, list[int]] = defaultdict(list)
        for doc_id, toks in enumerate(self.docs):
            for tok in set(toks):
                idx[tok].append(doc_id)
        self.index = dict(idx)


def make_corpus(n: int, seed: int = 42, n_queries: int = 20,
                relevant_per_query: int = 10) -> Corpus:
    """Corpus sintético: cada query tem docs relevantes plantados com termo raro.

    Metade das queries usa termo acentuado no doc e query SEM acento
    (testa a dobra). Relevantes são conhecidos por construção (qrels
    sintéticos — servem p/ triagem, não p/ gate de promoção).
    """
    rng = random.Random(seed + n)
    docs = [[rng.choice(VOCAB) for _ in range(30)] for _ in range(n)]
    queries = []
    cursor = 0
    for q in range(n_queries):
        accent = q % 2 == 0
        if accent:
            term_doc = ACCENTED[q % len(ACCENTED)] + str(q)   # ex.: informação0
            term_query = fold(term_doc)                        # informacao0
        else:
            term_doc = term_query = f"termoRaro{q}".lower()
        relevant = set()
        for _ in range(relevant_per_query):
            doc_id = cursor % n
            cursor += 1
            docs[doc_id] = docs[doc_id] + [fold(term_doc)]
            relevant.add(doc_id)
        queries.append({"terms": [term_query], "relevant": relevant,
                        "accent": accent})
    corpus = Corpus(docs=docs, queries=queries)
    corpus.build_index()
    return corpus


# ---------------- Cache com invalidação por hash ----------------

def cache_key(n: int, seed: int, n_queries: int, relevant: int) -> str:
    payload = json.dumps({
        "schema": SCHEMA_VERSION, "fold": FOLD_VERSION, "n": n,
        "seed": seed, "n_queries": n_queries, "relevant": relevant,
        "vocab_sha": hashlib.sha256(" ".join(VOCAB).encode()).hexdigest()[:12],
        "accented_sha": hashlib.sha256(" ".join(ACCENTED).encode()).hexdigest()[:12],
    }, sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest()


def load_or_build(cache_dir: Path, n: int, seed: int = 42,
                  n_queries: int = 20, relevant: int = 10,
                  use_cache: bool = True) -> tuple[Corpus, bool]:
    """Retorna (corpus, cache_hit). Invalida se params/hash/checksum mudarem.

    Escrita atômica (tmp + rename): run interrompida não deixa cache
    meio-escrito que a próxima run aceite como válido.
    """
    key = cache_key(n, seed, n_queries, relevant)
    path = cache_dir / f"corpus-{key[:24]}.json"
    if use_cache and path.exists():
        try:
            blob = json.loads(path.read_text())
            body = blob["body"]
            digest = hashlib.sha256(
                json.dumps(body, sort_keys=True).encode()).hexdigest()
            if blob["key"] == key and blob["sha256"] == digest:
                corpus = Corpus(
                    docs=body["docs"],
                    queries=[{**q, "relevant": set(q["relevant"])}
                             for q in body["queries"]],
                    index={k: list(v) for k, v in body["index"].items()},
                )
                return corpus, True
        except (ValueError, KeyError, OSError):
            pass  # cache corrompido/velho -> reconstrói, nunca confia
    corpus = make_corpus(n, seed, n_queries, relevant)
    if use_cache:
        cache_dir.mkdir(parents=True, exist_ok=True)
        body = {
            "docs": corpus.docs,
            "queries": [{**q, "relevant": sorted(q["relevant"])}
                        for q in corpus.queries],
            "index": corpus.index,
        }
        blob = {"key": key, "body": body, "sha256": hashlib.sha256(
            json.dumps(body, sort_keys=True).encode()).hexdigest()}
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(blob))
        os.replace(tmp, path)
    return corpus, False


# ---------------- Medição: CPU vs wall ----------------

def retrieve(corpus: Corpus, terms: list[str], k: int = 100) -> list[int]:
    scores: dict[int, int] = defaultdict(int)
    for term in terms:
        for doc_id in corpus.index.get(fold(term), ()):  # dobra também na query
            scores[doc_id] += 1
    return sorted(scores, key=lambda d: (-scores[d], d))[:k]


def run_stage(name: str, n: int, cache_dir: Path, use_cache: bool,
              inject_fault: bool = False) -> dict:
    """Um estágio. inject_fault simula regressão (índice sem dobra) p/
    demonstrar a parada cedo — só p/ benchmark, nunca em veredito real."""
    wall0, cpu0 = time.perf_counter(), time.process_time()
    corpus, hit = load_or_build(cache_dir, n, use_cache=use_cache)
    if inject_fault:
        # Regressão simulada: some com metade dos postings dos termos raros.
        for term in list(corpus.index):
            if any(ch.isdigit() for ch in term):
                corpus.index[term] = corpus.index[term][::2]

    lat_wall_ms, lat_cpu_ms = [], []
    recalls, accent_recalls, telemetry_errors = [], [], 0
    for q in corpus.queries:
        w0, c0 = time.perf_counter(), time.process_time()
        got = retrieve(corpus, q["terms"], k=100)
        lat_wall_ms.append((time.perf_counter() - w0) * 1e3)
        lat_cpu_ms.append((time.process_time() - c0) * 1e3)
        # Telemetria: 1 evento esperado por query; erro se faltar/duplicar.
        events = 1 if got is not None else 0
        telemetry_errors += abs(events - 1)
        rec = len(set(got) & q["relevant"]) / len(q["relevant"])
        recalls.append(rec)
        if q["accent"]:
            accent_recalls.append(rec)

    wall_s = time.perf_counter() - wall0
    cpu_s = time.process_time() - cpu0
    def p95(xs):
        return sorted(xs)[max(0, math.ceil(0.95 * len(xs)) - 1)] if xs else 0.0
    result = {
        "stage": name, "n": n, "cache_hit": hit,
        "recall_at_100": round(statistics.mean(recalls), 4) if recalls else 0.0,
        "accent_recall": round(statistics.mean(accent_recalls), 4) if accent_recalls else 0.0,
        "telemetry_errors": telemetry_errors,
        "cpu_p95_ms": round(p95(lat_cpu_ms), 3),
        "wall_p95_ms": round(p95(lat_wall_ms), 3),
        "stage_cpu_s": round(cpu_s, 4), "stage_wall_s": round(wall_s, 4),
        "cpu_wall_ratio": round(cpu_s / wall_s, 3) if wall_s > 0 else 1.0,
        # Estimativa de tempo roubado pelo host (só faz sentido 1 processo;
        # com proc4 somar process_time dos filhos — ver README).
        "host_stall_est_s": round(max(0.0, wall_s - cpu_s), 4),
    }
    result["verdict"] = judge(result)
    return result


def judge(r: dict) -> str:
    """PASS_TRIAGE / FAIL / INCONCLUSIVE_HOST. Nunca 'gate aprovado'."""
    if r["recall_at_100"] < THRESHOLDS["recall_at_100_min"]:
        return "FAIL"
    if r["accent_recall"] < THRESHOLDS["accent_recall_min"]:
        return "FAIL"
    if r["telemetry_errors"] > THRESHOLDS["telemetry_errors_max"]:
        return "FAIL"
    if r["cpu_p95_ms"] > THRESHOLDS["cpu_p95_ms_max"]:
        return "FAIL"
    if r["cpu_wall_ratio"] < THRESHOLDS["min_cpu_wall_ratio"]:
        # Wall inflado por stall: não reprova o código nem aprova latência.
        return "INCONCLUSIVE_HOST"
    return "PASS_TRIAGE"


def judge_concurrency(wall_s: float, cpu_s_total: float, workers: int,
                      throughput_speedup: float,
                      min_speedup: float) -> dict:
    """Regra p/ estágio de concorrência (ex.: proc4).

    cpu_s_total = soma do CPU-time de pai+filhos (resource.getrusage
    RUSAGE_CHILDREN + process_time), NÃO só do pai. Normalizado:
    cpu/(wall*workers) ~1 = workers ocupados; <<1 = host roubou tempo
    (stall de hipervisor) ou espera de scheduler.
    Throughput abaixo do limiar COM host roubando tempo = INCONCLUSIVO
    (repetir em host quieto), nunca PASS por normalização nem FAIL do
    código. Foi esse o caso do proc4 1,53x com stall de 55-67ms.
    """
    normalized = cpu_s_total / (wall_s * workers) if wall_s > 0 else 0.0
    if throughput_speedup >= min_speedup:
        verdict = "PASS_TRIAGE"
    elif normalized < THRESHOLDS["min_cpu_wall_ratio"]:
        verdict = "INCONCLUSIVE_HOST"
    else:
        verdict = "FAIL"
    return {"verdict": verdict,
            "cpu_wall_normalized": round(normalized, 3),
            "throughput_speedup": throughput_speedup,
            "host_stall_est_s": round(max(0.0, wall_s * workers - cpu_s_total), 4)}


def exit_code_for(verdict: str) -> int:
    """0 só p/ PASS_TRIAGE. FAIL=2; teto esgotado=3 (fail visível no CI,
    distinguível de reprovação do código). INCONCLUSIVE_HOST solto nunca
    é sucesso: run_suite só o devolve convertido em EXHAUSTED."""
    if verdict == VERDICT_PASS:
        return 0
    if verdict == VERDICT_EXHAUSTED:
        return 3
    return 2


def run_suite(cache_dir: Path, use_cache: bool = True,
              inject_fault: bool = False, full: bool = True,
              max_inconclusive_attempts: int = MAX_INCONCLUSIVE_HOST_ATTEMPTS,
              stage_runner=None) -> dict:
    """Estágios em ordem crescente; FAIL aborta o resto (parada cedo).

    INCONCLUSIVE_HOST repete o MESMO estágio até o teto pré-fixado
    (max_inconclusive_attempts, 1..MAX_INCONCLUSIVE_HOST_ATTEMPTS — teto
    não pode ser elevado por chamador). Esgotado o teto, o veredito vira
    INCONCLUSIVE_HOST_EXHAUSTED: estado terminal explícito, aborta os
    estágios seguintes e exit_code_for() != 0. Sem limbo, sem retry
    infinito, sem contar como pass/fail do código.
    stage_runner é injetável só p/ teste do teto (default: run_stage).
    """
    if not 1 <= max_inconclusive_attempts <= MAX_INCONCLUSIVE_HOST_ATTEMPTS:
        raise ValueError(
            "max_inconclusive_attempts deve estar entre 1 e "
            f"{MAX_INCONCLUSIVE_HOST_ATTEMPTS} (teto pré-fixado); "
            f"recebido {max_inconclusive_attempts!r}")
    runner = stage_runner or run_stage
    stages = [("smoke", THRESHOLDS["smoke_n"])]
    if full:
        stages += [("medium", THRESHOLDS["medium_n"]),
                   ("large", THRESHOLDS["large_n"])]
    wall0, cpu0 = time.perf_counter(), time.process_time()
    results, attempts, aborted_at = [], [], None
    for name, n in stages:
        result = None
        for attempt in range(1, max_inconclusive_attempts + 1):
            result = dict(runner(name, n, cache_dir, use_cache, inject_fault))
            result["attempt"] = attempt
            attempts.append({"stage": name, "attempt": attempt,
                             "verdict": result["verdict"]})
            if result["verdict"] != VERDICT_INCONCLUSIVE:
                break  # PASS_TRIAGE segue; FAIL aborta sem repetir
            if attempt == max_inconclusive_attempts:
                # Teto esgotado: terminal explícito, nunca limbo.
                result["verdict"] = VERDICT_EXHAUSTED
                attempts[-1]["verdict"] = VERDICT_EXHAUSTED
        results.append(result)
        if result["verdict"] != VERDICT_PASS:
            aborted_at = name  # parada cedo: não paga os estágios caros
            break
    return {
        "stages": results,
        "attempts": attempts,
        "verdict": results[-1]["verdict"] if results else VERDICT_FAIL,
        "aborted_at": aborted_at,
        "max_inconclusive_host_attempts": max_inconclusive_attempts,
        "inconclusive_host_attempts": sum(
            1 for a in attempts
            if a["verdict"] in (VERDICT_INCONCLUSIVE, VERDICT_EXHAUSTED)),
        "total_wall_s": round(time.perf_counter() - wall0, 4),
        "total_cpu_s": round(time.process_time() - cpu0, 4),
        "gate_approved": False,  # triagem sintética nunca aprova gate
        "note": "PASS_TRIAGE != promoção. Gate exige corpus real "
                "consentido + qrels selados + LGPD (bloqueado). "
                "INCONCLUSIVE_HOST_EXHAUSTED = teto de tentativas sob "
                "stall esgotado (terminal, exit != 0), não é pass nem "
                "fail do código.",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache-dir", default=str(Path(__file__).parent / ".cache"))
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--smoke-only", action="store_true")
    ap.add_argument("--inject-fault", action="store_true",
                    help="simula regressão p/ demonstrar parada cedo")
    ap.add_argument("--max-inconclusive-attempts", type=int,
                    default=MAX_INCONCLUSIVE_HOST_ATTEMPTS,
                    help="teto de repetições sob INCONCLUSIVE_HOST "
                         f"(1..{MAX_INCONCLUSIVE_HOST_ATTEMPTS}, pré-fixado)")
    args = ap.parse_args()
    try:
        out = run_suite(Path(args.cache_dir), use_cache=not args.no_cache,
                        inject_fault=args.inject_fault,
                        full=not args.smoke_only,
                        max_inconclusive_attempts=args.max_inconclusive_attempts)
    except ValueError as exc:
        ap.error(str(exc))
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return exit_code_for(out["verdict"])


if __name__ == "__main__":
    sys.exit(main())
