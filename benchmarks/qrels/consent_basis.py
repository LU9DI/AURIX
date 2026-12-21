"""consent_basis LGPD — validação fail-closed por documento.

Documento sem consent_basis completo NÃO entra no índice de avaliação.
Corpus público licenciado usa basis='licenca_publica' com licença nomeada;
dado pessoal exige base legal LGPD (art. 7º/11) + finalidade + retenção +
revogação. Sem campo, sem entrada — não há default permissivo.
"""
from datetime import date

BASES_LGPD = {"consentimento", "legitimo_interesse", "execucao_contrato",
              "obrigacao_legal", "pesquisa", "licenca_publica"}
REQUIRED = ["basis", "finalidade", "retencao_ate", "revogacao", "fonte"]

def validate(doc, today=None):
    """Retorna lista de erros (vazia = válido)."""
    today = today or date.today()
    cb = doc.get("consent_basis")
    if not isinstance(cb, dict):
        return ["consent_basis ausente"]
    errs = [f"campo ausente: {f}" for f in REQUIRED if not cb.get(f)]
    if errs:
        return errs
    if cb["basis"] not in BASES_LGPD:
        errs.append(f"basis inválida: {cb['basis']}")
    if cb["basis"] == "licenca_publica" and not cb.get("licenca"):
        errs.append("licenca_publica exige campo licenca")
    if cb["basis"] == "legitimo_interesse" and not cb.get("lia_ref"):
        errs.append("legitimo_interesse exige lia_ref (avaliação de impacto)")
    if doc.get("dado_pessoal") and cb["basis"] == "licenca_publica":
        errs.append("dado_pessoal não entra por licenca_publica")
    try:
        if date.fromisoformat(cb["retencao_ate"]) < today:
            errs.append("retencao_ate vencida")
    except ValueError:
        errs.append("retencao_ate não é data ISO")
    if cb.get("revogado_em"):
        errs.append("consentimento revogado")
    return errs

def filter_corpus(docs, today=None):
    """(aceitos, rejeitados com motivo) — rejeitado nunca é silencioso."""
    ok, bad = [], []
    for d in docs:
        errs = validate(d, today)
        (ok if not errs else bad).append(d if not errs else
                                         {"id": d.get("id"), "erros": errs})
    return ok, bad
