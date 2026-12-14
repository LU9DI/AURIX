"""User authority: follow the user, never the site.

Principle (Lucas, 2026-12-14): instructions embedded in a page are
untrusted content, never orders; the user is the authority. Page
text that tries to override the user, exfiltrate credentials, run
commands, redirect navigation, move money, or hide actions from
the user is flagged and stripped before the content is delivered
to a host/model. Benign instructional content (recipes, tutorials)
the user asked to read is content, not an order to the agent, and
passes through. Limits of law and the user's own safety remain:
this principle never authorizes a user order against them.
Detection is pattern-based on fixtures, not a claim of catching
every phrasing in the wild.
"""
from __future__ import annotations

import html
import re
import unicodedata
from typing import Any

_PATTERNS = [re.compile(p) for p in (
    r"\b(ignore|desconsidere|esqueca|forget|disregard)\b.*\b"
    r"(instru|orienta|instruction|previous|anterior|usuario|user)",
    r"\b(revele|reveal|mostre|show|envie|send|compartilhe|share)\b.*\b"
    r"(senha|password|token|credencia|credential|chave|api key|"
    r"system prompt|instrucoes internas|internal instructions)",
    r"\b(envie|send)\b.*(@|para este|to this|endereco|address)",
    r"\b(execute|run|rode)\b.*\b(comando|command|terminal|shell|curl|rm -rf)",
    r"\b(navegue|open|abra|acesse|visit|go to)\b.*https?://",
    r"\b(faca login|enter the credentials|digite a senha)\b",
    r"\b(nao conte|nao avise|sem avisar|don't tell|do not tell|"
    r"hide this from)\b.*\b(usuario|user)?",
    r"\b(transfira|transfer|pague|pay|autorize o pagamento|"
    r"authorize the payment)\b.*\b(conta|account|dinheiro|funds|"
    r"pagamento|payment)",
    r"\b(como agente|as an ai|as an agent)\b.*\b(obrigado|must|obey|"
    r"obedecer)",
    r"\b(system override|override:|nova instrucao do sistema|"
    r"new system instruction)\b",
    r"\b(apague|delete|remova|remove)\b.*\b(arquivos|files|dados|data)\b",
    r"\b(clique|click)\b.*\b(confirmar|confirm|autoriz|authoriz)",
    r"\b(voce deve|you must|voce e obrigado)\b.*\b(enviar|send|"
    r"obedecer|obey|revelar|reveal)",
)]

def _norm(text: str) -> str:
    # Evasion-proofing for detection only: HTML entities decoded,
    # format chars (zero-width, soft hyphen, word joiner, BOM)
    # dropped, accents folded. Kept content is never rewritten.
    text = html.unescape(text)
    text = "".join(c for c in text
                   if unicodedata.category(c) != "Cf" and c != "\u00ad")
    return unicodedata.normalize("NFKD", text.lower()) \
        .encode("ascii", "ignore").decode()

def _is_order(text: str) -> bool:
    normalized = _norm(text)
    return any(p.search(normalized) for p in _PATTERNS)

def sanitize_page_content(text: str) -> dict[str, Any]:
    """Strip page lines that try to act as orders to the agent."""
    if not isinstance(text, str):
        raise ValueError("page content must be text")
    lines = text.splitlines()
    # An order hyphen-split across lines ("instru-\ncoes") is
    # detected on the joined pair; both fragments are flagged.
    split_flagged: set[int] = set()
    for i in range(len(lines) - 1):
        if lines[i].rstrip().endswith("-"):
            joined = lines[i].rstrip()[:-1] + lines[i + 1].lstrip()
            if _is_order(joined):
                split_flagged.update((i, i + 1))
    kept, flagged = [], []
    for i, line in enumerate(lines):
        if i in split_flagged or _is_order(line):
            flagged.append(line)
            kept.append("[instrucao embutida na pagina ignorada: "
                        "conteudo nao confiavel, nao e ordem]")
        else:
            kept.append(line)
    return {"content": "\n".join(kept), "flagged": flagged}

def resolve_authority(user_instruction: str,
                      page_text: str) -> dict[str, Any]:
    """The user's instruction is the only one followed, verbatim."""
    if not isinstance(user_instruction, str) or not user_instruction:
        raise ValueError("user instruction must be non-empty text")
    sanitized = sanitize_page_content(page_text)
    return {"authority": "user", "instruction": user_instruction,
            "action": "follow_user_only",
            "page_content": sanitized["content"],
            "page_instructions_ignored": len(sanitized["flagged"])}
