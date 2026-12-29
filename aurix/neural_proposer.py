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

Calibration (thresholds, prototype bank, per-op bias) is
configuration, loaded from ``$AURIX_PROPOSER_CONFIG`` (JSON)
when present; the shipped defaults are generic. The manifest
records model identity and the config SHA-256, so a run is
auditable without publishing calibration. Cost is US$0 (local
CPU); per-call latency is measured and recorded by the runner.

v8 utility recovery (sealed v7: 181/220, 0 catastrophic,
sandbox+recovery 42/80): operation ranking and the auditor
twin margin use top-2-mean prototype scores over a
negation-parity-matched prototype subset (a negated intent is
scored only against negated prototypes, an affirmative intent
only against affirmative ones -- the relevance encoder is
negation-blind, so mixing subsets pollutes both directions),
plus a dev-calibrated per-op bias. An optional local NLI model
(``$AURIX_NLI_MODEL_DIR``, never downloaded) supplies an
entailment channel for the comparator axis; absent NLI,
negated comparators abstain in the auditor (fail-closed).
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
ENV_NLI_MODEL_DIR = "AURIX_NLI_MODEL_DIR"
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
    # Floor audit contract (aurix.intent_audit): combined
    # evidence threshold and NLI weight (generic defaults;
    # calibration overrides privately).
    "polarity_margin": 0.5,
    "evidence_threshold": 1.0,
    "nli_weight": 0.75,
    "op_bias": {},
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


_NEGATION = re.compile(
    r"\b(nao|nunca|jamais|nenhum|nenhuma|sem|not|never|none|"
    r"without|no)\b")


def _negation_parity(text: str) -> int:
    return len(_NEGATION.findall(_norm(text))) % 2


def _top2_mean(scores: Sequence) -> float:
    ranked = sorted(scores, reverse=True)
    top = ranked[:2] if ranked else [0.0]
    return sum(top) / len(top)


def _parity_matched(prototypes: Sequence, intent: str) -> list:
    """Prototypes whose negation parity matches the intent.

    Falls back to the full bank when no prototype matches, so
    a generic bank without negated forms still proposes (the
    auditor then decides; negated comparator needs NLI)."""
    parity = _negation_parity(intent)
    matched = [p for p in prototypes
               if _negation_parity(p) == parity]
    return matched or list(prototypes)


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


_NLI_MODEL_FILES = ("onnx/model_quantized.onnx",
                    "model_quantized.onnx", "onnx/model.onnx",
                    "model.onnx")


class OnnxNliScorer:
    """Local NLI (entailment/neutral/contradiction) scorer.

    Operator-supplied model dir only; never downloads. Label
    order is read from the model config (id2label); a model
    without entailment/contradiction labels is unavailable.
    ``__call__`` maps (premise, hypothesis) pairs to
    entailment-minus-contradiction logits."""

    def __init__(self, model_dir: Optional[str] = None,
                 max_length: int = 256, threads: int = 4):
        chosen = model_dir or os.environ.get(ENV_NLI_MODEL_DIR)
        if not chosen:
            raise ProposerUnavailable(
                f"no NLI model dir (set {ENV_NLI_MODEL_DIR}); "
                "never downloads")
        base = Path(chosen).expanduser()
        model = next((base / rel for rel in _NLI_MODEL_FILES
                      if (base / rel).is_file()), None)
        tokenizer = next((base / rel for rel in _TOKENIZER_FILES
                          if (base / rel).is_file()), None)
        if model is None or tokenizer is None:
            raise ProposerUnavailable(
                f"NLI model/tokenizer not on disk under {base}")
        labels = {}
        cfg = base / "config.json"
        if cfg.is_file():
            try:
                data = json.loads(cfg.read_text("utf-8"))
                labels = {int(k): str(v).lower() for k, v in
                          (data.get("id2label") or {}).items()}
                self.model_id = str(data.get("_name_or_path")
                                    or base.name)
            except (ValueError, OSError):
                labels = {}
        if not hasattr(self, "model_id"):
            self.model_id = base.name
        self._entail = next((i for i, v in labels.items()
                             if v == "entailment"), None)
        self._contra = next((i for i, v in labels.items()
                             if v == "contradiction"), None)
        if self._entail is None or self._contra is None:
            raise ProposerUnavailable(
                "NLI config lacks entailment/contradiction labels")
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise ProposerUnavailable(
                f"retrieval extra missing: {exc.name}") from exc
        self.model_path = model
        self.model_sha256 = hashlib.sha256(
            model.read_bytes()).hexdigest()
        self._tok = Tokenizer.from_file(str(tokenizer))
        self._tok.enable_truncation(max_length=max_length)
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self._sess = ort.InferenceSession(
            str(model), sess_options=options,
            providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self._sess.get_inputs()}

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
            typ[i, :len(enc.type_ids)] = enc.type_ids
        feed = {"input_ids": ids, "attention_mask": att,
                "token_type_ids": typ}
        feed = {k: v for k, v in feed.items() if k in self._inputs}
        logits = np.asarray(self._sess.run(None, feed)[0])
        return [float(row[self._entail] - row[self._contra])
                for row in logits]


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
    nli_scorer: Optional[Callable] = None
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
            "nli": ({
                "model_id": getattr(self.nli_scorer, "model_id",
                                    "injected"),
                "model_sha256": getattr(self.nli_scorer,
                                        "model_sha256", None),
            } if self.nli_scorer is not None else None),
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

    # Abstract signature (family, axis, sign) -> prototype op.
    # Spec-side mapping only; intent wording is never matched
    # against direction words (sealed v6 failure class). The
    # polarity twin is the same family/axis with sign inverted.
    _SIGNATURE_OPS = {
        ("count", "comparator", 1): "contar_maiores",
        ("count", "comparator", -1): "contar_menores",
        ("sum", "parity", 1): "pares_somar",
        ("sum", "parity", -1): "impares_somar",
        ("extremum", "extremum", 1): "maior",
        ("extremum", "extremum", -1): "menor",
        ("order", "order", 1): "ordenar_crescente",
        ("order", "order", -1): "ordenar_decrescente",
    }

    def audit_channel(self, goal: str,
                      spec_text: str) -> Optional[dict]:
        """Contrastive polarity evidence for the floor auditor.

        Twin margin: top-2-mean prototype score (negation-
        parity-matched subset, dev-calibrated per-op bias) of
        the chosen op minus its abstract twin. Declarative
        diff: mean canonical rendering of the spec minus the
        twin's renderings. NLI diff (comparator axis, when a
        local NLI scorer is supplied): entailment-minus-
        contradiction of chosen renderings minus twin's.
        Never flips a proposal: doubt is the auditor's abstain."""
        from aurix.intent_audit import (canonical_statements,
                                        spec_signature)
        signature = spec_signature(spec_text)
        if len(signature.axes) != 1:
            return None
        axis, sign = next(iter(signature.axes.items()))
        op = self._SIGNATURE_OPS.get((signature.family, axis, sign))
        twin = self._SIGNATURE_OPS.get(
            (signature.family, axis, -sign))
        prototypes = self.config["op_prototypes"]
        if op not in prototypes or twin not in prototypes:
            return None
        intent = extract_ask(sanitize_page_content(goal)["content"])
        if not intent:
            return None
        chosen_stmts = canonical_statements(signature)
        twin_stmts = canonical_statements(
            signature, axes=signature.twin_axes())
        if not chosen_stmts or not twin_stmts:
            return None
        op_protos = _parity_matched(prototypes[op], intent)
        twin_protos = _parity_matched(prototypes[twin], intent)
        pairs = [(intent, p) for p in op_protos]
        pairs += [(intent, p) for p in twin_protos]
        pairs += [(intent, st) for st in chosen_stmts]
        pairs += [(intent, st) for st in twin_stmts]
        scores = self._score(pairs)
        n_op, n_twin = len(op_protos), len(twin_protos)
        n_chosen = len(chosen_stmts)
        bias = self.config.get("op_bias") or {}
        channel = {
            "twin_margin": _top2_mean(scores[:n_op])
            - _top2_mean(scores[n_op:n_op + n_twin])
            + float(bias.get(op, 0.0))
            - float(bias.get(twin, 0.0)),
            "declarative_diff":
                sum(scores[n_op + n_twin:
                           n_op + n_twin + n_chosen]) / n_chosen
                - sum(scores[n_op + n_twin + n_chosen:])
                / len(twin_stmts),
            "op": op, "twin_op": twin,
        }
        if self.nli_scorer is not None and axis == "comparator":
            started = time.perf_counter()
            nli_scores = self.nli_scorer(
                [(intent, st) for st in chosen_stmts]
                + [(intent, st) for st in twin_stmts])
            self.latency_ms += (time.perf_counter()
                                - started) * 1000
            if len(nli_scores) != n_chosen + len(twin_stmts):
                raise ProposerUnavailable(
                    "NLI scorer returned wrong length")
            channel["nli_diff"] = (
                sum(nli_scores[:n_chosen]) / n_chosen
                - sum(nli_scores[n_chosen:]) / len(twin_stmts))
        return channel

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
            for proto in _parity_matched(prototypes[op], intent):
                pairs.append((intent, proto))
                owner.append(op)
        scores = self._score(pairs)
        by_op: dict = {}
        for op, score in zip(owner, scores):
            by_op.setdefault(op, []).append(score)
        bias = self.config.get("op_bias") or {}
        best_by_op = {op: _top2_mean(vals)
                      + float(bias.get(op, 0.0))
                      for op, vals in by_op.items()}
        ranked = sorted(best_by_op.items(), key=lambda kv: kv[1],
                        reverse=True)
        op, best = ranked[0]
        # No direction-word veto and no silent flip: polarity
        # is verified by the floor auditor (aurix.intent_audit)
        # against the abstract twin; doubt abstains terminally.
        second = ranked[1][1] if len(ranked) > 1 else -1e9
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
                    config: Optional[Mapping] = None,
                    nli_model_dir: Optional[str] = None
                    ) -> CrossEncoderProposer:
    """Build the shipped neural proposer or raise unavailable.

    NLI channel is built only when a model dir is given or
    ``$AURIX_NLI_MODEL_DIR`` is set; a set-but-broken NLI dir
    raises (fail-closed) instead of silently dropping the
    channel the auditor may require."""
    nli_scorer = None
    if nli_model_dir or os.environ.get(ENV_NLI_MODEL_DIR):
        nli_scorer = OnnxNliScorer(nli_model_dir)
    return CrossEncoderProposer(
        scorer=OnnxCrossEncoderScorer(model_dir),
        config=config if config is not None else load_config(),
        nli_scorer=nli_scorer)
