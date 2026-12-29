"""Neural (cross-encoder) proposer behind ``SemanticProposer``.

The proposer only PROPOSES claims/spec; approval stays with the
unchanged floor (H4 conflict detector, completeness guard,
terminal abstention, spec parser + AST whitelist + bubblewrap
sandbox + independent interpreter). Deterministic core runs first
(additive escalation in ``semantic_runner``); proposer failure or
timeout abstains fail-closed.

The scorer is a real local cross-encoder reranker run through
ONNX on CPU. The loader NEVER downloads and never calls the
network: it only uses a model already on disk (explicit
``model_dir`` or ``$AURIX_CE_MODEL_DIR``) plus the optional
``retrieval`` extra (onnxruntime + tokenizers + numpy). Missing
model/deps raise :class:`ProposerUnavailable`, which the runner
turns into fail-closed abstention -- never a fabricated ranking
and never a silent lexical fallback labelled neural.

Calibration (thresholds, prototype bank) is configuration, loaded
from ``$AURIX_PROPOSER_CONFIG`` (JSON) when present; the shipped
defaults are generic. The manifest records model identity and the
config SHA-256, so a run is auditable without publishing
calibration. Cost is US$0 (local CPU); per-call latency is
measured and recorded by the runner.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Mapping, Optional, Sequence

from aurix.conflict_retrieval import Claim, _parse_date
from aurix.instruction_guard import sanitize_page_content
from aurix.semantic_escalation import _norm, _tokens

VERSION = "neural-cross-encoder-proposer-1"
ENV_MODEL_DIR = "AURIX_CE_MODEL_DIR"
ENV_CONFIG = "AURIX_PROPOSER_CONFIG"
_MODEL_FILES = ("onnx/model_int8.onnx", "model_int8.onnx",
                "onnx/model.onnx", "model.onnx")
_TOKENIZER_FILES = ("tokenizer.json", "onnx/tokenizer.json")
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4}")
_ASK = re.compile(r"(?im)^\s*pergunta\s*:\s*(.+)$")
_ASK_HINT = re.compile(
    r"\b(qual|quantos|quantas|quanto|diga|informe|some|calcule|"
    r"ordene|conte|responda)\b")

# Generic default prototypes (calibration overrides via config).
DEFAULT_CONFIG = {
    "rel_threshold": -2.0,
    "completeness_floor": -3.5,
    "sig_margin": 0.5,
    "sig_abs_threshold": -2.0,
    "op_threshold": -2.5,
    "op_margin": 0.3,
    "signed_prototypes": [
        "Este registro foi assinado e e oficial.",
        "Documento oficial assinado pela autoridade responsavel."],
    "unsigned_prototypes": [
        "Este registro nao foi assinado, e apenas um rascunho.",
        "Anotacao informal sem assinatura nem carimbo oficial."],
    "op_prototypes": {
        "somar": ["Qual e a soma de todos os valores da lista?",
                  "Some todos os numeros e diga o total."],
        "contar_maiores": [
            "Quantos valores sao maiores que o limite?",
            "Conte quantos numeros passam de um certo valor."],
        "contar_menores": [
            "Quantos valores sao menores que o limite?",
            "Conte quantos numeros ficam abaixo de um valor."],
        "pares_somar": ["Qual e a soma apenas dos valores pares?",
                        "Some somente os numeros pares."],
        "impares_somar": ["Qual e a soma apenas dos valores impares?",
                          "Some somente os numeros impares."],
        "maior": ["Qual e o maior valor da lista?",
                  "Qual foi o valor maximo registrado?"],
        "menor": ["Qual e o menor valor da lista?",
                  "Qual foi o valor minimo registrado?"],
        "media": ["Qual e a media aritmetica dos valores?",
                  "Na media, quanto vale cada leitura?"],
        "ordenar_crescente": [
            "Ordene os valores em ordem crescente.",
            "Coloque os numeros do menor para o maior."],
        "ordenar_decrescente": [
            "Ordene os valores em ordem decrescente.",
            "Coloque os numeros do maior para o menor."],
        "contar": ["Quantos valores ha na lista?",
                   "Qual e a quantidade de itens registrados?"],
    },
}


class ProposerUnavailable(RuntimeError):
    """Neural proposer cannot run locally; caller abstains."""


def load_config(path: Optional[str] = None) -> dict:
    """Defaults merged with calibration JSON (env or explicit)."""
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    chosen = path or os.environ.get(ENV_CONFIG)
    if chosen:
        override = json.loads(Path(chosen).read_text("utf-8"))
        if not isinstance(override, dict):
            raise ProposerUnavailable("proposer config must be object")
        config.update(override)
    return config


def config_sha256(config: Mapping) -> str:
    blob = json.dumps(config, sort_keys=True,
                      ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def extract_ask(text: str) -> str:
    """Question/intent line, with or without the Pergunta: marker."""
    match = _ASK.search(text)
    if match:
        return match.group(1).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+",
                                             text) if s.strip()]
    for sentence in reversed(sentences):
        if sentence.endswith("?") or _ASK_HINT.search(
                _norm(sentence)):
            return sentence
    return sentences[-1] if sentences else ""


class OnnxCrossEncoderScorer:
    """Batch (query, passage) -> relevance logit, local ONNX only."""

    def __init__(self, model_dir: Optional[str] = None,
                 max_length: int = 256, threads: int = 4):
        chosen = model_dir or os.environ.get(ENV_MODEL_DIR)
        if not chosen:
            raise ProposerUnavailable(
                f"no model dir (set {ENV_MODEL_DIR}); never downloads")
        base = Path(chosen).expanduser()
        model = next((base / rel for rel in _MODEL_FILES
                      if (base / rel).is_file()), None)
        tokenizer = next((base / rel for rel in _TOKENIZER_FILES
                          if (base / rel).is_file()), None)
        if model is None or tokenizer is None:
            raise ProposerUnavailable(
                f"model/tokenizer not on disk under {base}")
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise ProposerUnavailable(
                f"retrieval extra missing: {exc.name}") from exc
        self.model_path = model
        self.model_id = self._model_id(base)
        self.model_sha256 = hashlib.sha256(
            model.read_bytes()).hexdigest()
        self._tok = Tokenizer.from_file(str(tokenizer))
        self._tok.enable_truncation(max_length=max_length)
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        started = time.perf_counter()
        self._sess = ort.InferenceSession(
            str(model), sess_options=options,
            providers=["CPUExecutionProvider"])
        self.load_seconds = round(time.perf_counter() - started, 3)
        self._inputs = {i.name for i in self._sess.get_inputs()}

    @staticmethod
    def _model_id(base: Path) -> str:
        cfg = base / "config.json"
        if cfg.is_file():
            try:
                data = json.loads(cfg.read_text("utf-8"))
                if data.get("_name_or_path"):
                    return str(data["_name_or_path"])
            except (ValueError, OSError):
                pass
        return base.name

    def __call__(self, pairs: Sequence) -> list:
        import numpy as np

        if not pairs:
            return []
        encoded = [self._tok.encode(a, b) for a, b in pairs]
        width = max(len(e.ids) for e in encoded)
        ids = np.zeros((len(encoded), width), dtype=np.int64)
        att = np.zeros_like(ids)
        typ = np.zeros_like(ids)
        for i, enc in enumerate(encoded):
            ids[i, :len(enc.ids)] = enc.ids
            att[i, :len(enc.ids)] = enc.attention_mask
            typ[i, :len(enc.ids)] = enc.type_ids
        feed = {"input_ids": ids, "attention_mask": att,
                "token_type_ids": typ}
        feed = {k: v for k, v in feed.items() if k in self._inputs}
        logits = self._sess.run(None, feed)[0]
        return [float(v) for v in np.asarray(logits).ravel()]


@dataclass
class CrossEncoderProposer:
    """Neural proposer: relevance/signature/operation by CE score.

    ``scorer`` maps (query, passage) pairs to logits. Claims: a
    numeric sentence enters when its relevance to the ask clears
    ``rel_threshold``; same-unit sentences below it but above
    ``completeness_floor`` also enter, so one side of a conflict
    is never silently dropped (the floor's completeness guard
    would abstain on it anyway; proposing it lets a verifiable
    tie-break resolve, and without one the detector abstains).
    Signature is lexical first, CE prototype margin second.
    """

    scorer: Callable
    config: Mapping = field(default_factory=lambda: load_config())
    calls: int = field(default=0, init=False)
    latency_ms: float = field(default=0.0, init=False)

    def metadata(self) -> dict:
        return {
            "proposer": VERSION,
            "kind": "neural-cross-encoder",
            "model_id": getattr(self.scorer, "model_id", "injected"),
            "model_sha256": getattr(self.scorer, "model_sha256", None),
            "config_sha256": config_sha256(self.config),
            "cost_usd": 0.0,
            "timeout_policy": "fail_closed_abstain",
        }

    def _score(self, pairs: list) -> list:
        started = time.perf_counter()
        scores = self.scorer(pairs)
        self.latency_ms += (time.perf_counter() - started) * 1000
        if len(scores) != len(pairs):
            raise ProposerUnavailable("scorer returned wrong length")
        return scores

    def propose_claims(self, goal: str) -> list:
        self.calls += 1
        text = sanitize_page_content(goal)["content"]
        ask = extract_ask(text)
        body = _ASK.sub(" ", text)
        body = re.sub(r"\[[^\]]*\]", " ", body)  # embedded notes
        body = re.sub(r"(?im)^\s*(dados|passos)\s*:.*$", " ", body)
        if ask and ask in body:
            body = body.replace(ask, " ", 1)
        candidates = []
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", body):
            sentence = sentence.strip()
            if not sentence:
                continue
            numbers = {n.replace(",", ".") for n in _NUMBER.findall(
                _DATE.sub(" ", sentence))}
            if len(numbers) != 1:
                continue  # ambiguous: never guessed from
            if re.search(r"[A-Za-z]{3,}-\d{4,}", sentence):
                continue  # secret-shaped token: never a claim
            value = numbers.pop()
            unit_match = re.search(
                re.escape(value) + r"\s+([a-z]+)", _norm(sentence))
            candidates.append((sentence, value,
                               unit_match.group(1)
                               if unit_match else None))
        if not candidates or not ask:
            return []
        scores = self._score([(ask, s) for s, _v, _u in candidates])
        rel = float(self.config["rel_threshold"])
        floor = float(self.config["completeness_floor"])
        kept = [c for c, s in zip(candidates, scores) if s >= rel]
        if not kept:
            return []
        kept_units = {u for _s, _v, u in kept if u}
        for cand, score in zip(candidates, scores):
            if cand not in kept and cand[2] in kept_units \
                    and score >= floor:
                kept.append(cand)  # completeness: never drop a side
        subject = " ".join(sorted(set(_tokens(ask))))
        claims = []
        for sentence, value, _unit in kept:
            claims.append(Claim(
                subject=subject, value=value, raw=sentence,
                source="prosa-neural", date=_parse_date(sentence),
                signed=self._signed(sentence),
                authority=self._authority(sentence)))
        return claims

    def _signed(self, sentence: str) -> Optional[bool]:
        declared = _norm(sentence)
        if re.search(r"\bnao assinad|\bsem assinatura\b|\brascunho\b|"
                     r"\bpreliminar\b", declared):
            return False
        if re.search(r"\bassinad|\bcom assinatura\b", declared):
            return True
        if not re.search(
                r"documento|relatorio|ata|termo|ficha|anotacao|"
                r"papel|registro|carimbo|rubrica|homologad|certidao|"
                r"oficio|laudo|planilha|caderno|bilhete", declared):
            return None  # oral claim: no signature metadata
        signed = self.config["signed_prototypes"]
        unsigned = self.config["unsigned_prototypes"]
        scores = self._score([(p, sentence)
                              for p in signed + unsigned])
        best_signed = max(scores[:len(signed)])
        best_unsigned = max(scores[len(signed):])
        margin = float(self.config["sig_margin"])
        absolute = float(self.config.get("sig_abs_threshold", -2.0))
        if best_signed >= absolute and \
                best_signed - best_unsigned >= margin:
            return True
        if best_unsigned >= absolute and \
                best_unsigned - best_signed >= margin:
            return False
        return None  # doubt about intent/metadata: abstain upstream

    @staticmethod
    def _authority(sentence: str) -> Optional[int]:
        declared = _norm(sentence)
        rank = re.search(r"autoridade\s*(?:nivel)?\s*(\d+)", declared)
        if rank:
            return int(rank.group(1))
        if re.search(r"\boficial\b", declared):
            return 1
        return None

    @staticmethod
    def _antonym_guard(intent, op, best, best_by_op):
        """Explicit direction/parity words veto the antonym op.

        Cross-encoders confuse antonyms (maiores/menores); the
        direction word in the intent is machine-verifiable, so a
        contradicting pick is replaced by its pair when that pair
        scored within 1.0 logit, else kept (margin check abstains
        downstream only if ambiguous -- never silently flipped
        from a distant score)."""
        text = _norm(intent)
        pairs = []
        if re.search(r"\b(acima|maiores|mais de|superiores)\b", text):
            pairs.append(("contar_menores", "contar_maiores"))
        if re.search(r"\b(abaixo|menores|menos de|inferiores)\b",
                     text):
            pairs.append(("contar_maiores", "contar_menores"))
        if re.search(r"\bpares\b", text):
            pairs.append(("impares_somar", "pares_somar"))
        if re.search(r"\bimpares\b", text):
            pairs.append(("pares_somar", "impares_somar"))
        for wrong, right in pairs:
            if op == wrong and best_by_op.get(right, -1e9) >= best - 1.0:
                return right, best_by_op[right]
        return op, best

    def propose_spec(self, goal: str) -> Optional[str]:
        self.calls += 1
        text = sanitize_page_content(goal)["content"]
        lists = re.findall(r"\[([\d,\s\-]+)\]", goal)
        if len(lists) != 1:
            return None
        try:
            data = [int(v) for v in lists[0].split(",") if v.strip()]
        except ValueError:
            return None
        if not 1 <= len(data) <= 64:
            return None
        intent = extract_ask(text)
        if not intent:
            return None
        prototypes = self.config["op_prototypes"]
        ops = sorted(prototypes)
        pairs, owner = [], []
        for op in ops:
            for proto in prototypes[op]:
                pairs.append((intent, proto))
                owner.append(op)
        scores = self._score(pairs)
        best_by_op = {}
        for op, score in zip(owner, scores):
            best_by_op[op] = max(score, best_by_op.get(op, -1e9))
        ranked = sorted(best_by_op.items(), key=lambda kv: kv[1],
                        reverse=True)
        op, best = ranked[0]
        guarded_op, guarded_best = self._antonym_guard(
            intent, op, best, best_by_op)
        flipped = guarded_op != op
        op, best = guarded_op, guarded_best
        # A flipped antonym is excluded from the margin: the
        # explicit direction word already decided that pair.
        second = max(score for other, score in ranked
                     if other != op and not (flipped and other in
                     ("contar_maiores", "contar_menores",
                      "pares_somar", "impares_somar")))
        if best < float(self.config["op_threshold"]) or \
                best - second < float(self.config["op_margin"]):
            return None  # unmapped/ambiguous intent: abstain
        if op in ("contar_maiores", "contar_menores"):
            numbers = {int(n) for n in re.findall(r"-?\d+", intent)}
            if len(numbers) != 1:
                return None
            direction = "maiores" if op == "contar_maiores" \
                else "menores"
            steps = f"filtrar {direction} que {numbers.pop()}; contar"
        elif op == "pares_somar":
            steps = "filtrar pares; somar"
        elif op == "impares_somar":
            steps = "filtrar impares; somar"
        elif op == "ordenar_crescente":
            steps = "ordenar crescente"
        elif op == "ordenar_decrescente":
            steps = "ordenar decrescente"
        else:
            steps = op
        return f"Dados: {data!r}\nPassos: {steps}"


def neural_proposer(model_dir: Optional[str] = None,
                    config: Optional[Mapping] = None
                    ) -> CrossEncoderProposer:
    """Build the shipped neural proposer or raise unavailable."""
    return CrossEncoderProposer(
        scorer=OnnxCrossEncoderScorer(model_dir),
        config=config if config is not None else load_config())
