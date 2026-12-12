"""Deterministic PT->EN query expansion for cross-lingual retrieval.

The user operates in Portuguese while memory records are often English, and
the pinned static embedder is English-only: measured PT recall against EN
records was 5/21 vs 11/21 for EN queries (research/retrieval-quality,
2026-12-12). A multilingual static model is the recorded next step, but it
costs a download; this module is the zero-cost interim: a small hand-written
dictionary of common Portuguese words (general + software domain) plus
regular cognate suffix rules (-ção->-tion, -dade->-ty, -mente->-ly,
-vel->-ble), applied to query tokens only. No model, no network, no tokens.

Honest limits: vocabulary coverage is finite and author-written; verb
conjugations beyond the listed forms and idioms are missed. Expansion only
adds equivalents -- it never removes or rewrites the original query, so an
English query passes through unchanged except for cognate-shaped tokens.
"""

from __future__ import annotations

import unicodedata

# Folded (lowercase, accent-free) PT token -> EN equivalent(s).
# General-purpose core vocabulary plus software/agent domain terms.
_PT_EN: dict[str, tuple[str, ...]] = {
    # common verbs (infinitive + frequent conjugations)
    "abrir": ("open", "read"), "abre": ("opens", "reads"),
    "aceitar": ("accept",), "acontece": ("happens",),
    "aplicar": ("apply",), "aplica": ("applies", "apply"),
    "aplicacao": ("application", "applying"),
    "aprovar": ("approve",), "aprovado": ("approved",),
    "aprovei": ("approved",), "armazenar": ("store",),
    "buscar": ("search", "fetch"), "busca": ("search",),
    "conferir": ("check", "review"), "consegue": ("can",),
    "conseguem": ("can",), "decide": ("decides", "ranks"),
    "deixar": ("allow", "let"), "devo": ("should",),
    "editar": ("edit",), "enviar": ("send",), "escrever": ("write",),
    "escreve": ("writes",), "estuda": ("studies", "study"),
    "executar": ("execute", "run"), "ficam": ("stay", "stored"),
    "funciona": ("works",), "guardar": ("store", "save"),
    "guarda": ("stores",), "guardados": ("stored",),
    "indexar": ("index",), "lembra": ("remembers", "remember"),
    "lembrar": ("remember",), "ler": ("read",),
    "melhorar": ("improve",), "mostrar": ("show",),
    "pagar": ("pay", "paid"), "perguntar": ("ask", "asking"),
    "permitir": ("allow", "permit"), "preciso": ("need", "required"),
    "precisa": ("needs", "required"), "quiser": ("want",),
    "recusa": ("refuses", "never"), "repetir": ("repeat", "repetition"),
    "repete": ("repeats", "repetition"), "responder": ("respond", "answer"),
    "roda": ("runs",), "rodam": ("run",), "rodar": ("run",),
    "salvar": ("save", "store"), "sei": ("know",),
    "sugerir": ("suggest", "propose"), "sugere": ("suggests", "proposes"),
    "sugerida": ("suggested", "proposed"), "sugeridas": ("suggested",),
    "testar": ("test",), "testa": ("tests",), "travar": ("crash", "fail"),
    "usar": ("use", "using"), "viram": ("become",),
    # nouns: general
    "altura": ("height",), "arquivo": ("file",), "arquivos": ("files",),
    "chave": ("key",), "codigo": ("code",),
    "comando": ("command",), "comandos": ("commands",),
    "conteudo": ("content",), "dados": ("data",),
    "dinheiro": ("money",), "erro": ("error", "defect"),
    "ferramenta": ("tool",), "ferramentas": ("tools",),
    "imagem": ("image",), "inicio": ("start",),
    "licao": ("lesson",), "licoes": ("lessons", "learning"),
    "maquina": ("computer", "machine"), "memoria": ("memory",),
    "modelo": ("model",), "mudanca": ("change", "patch"),
    "nuvem": ("cloud", "hosted"), "pagina": ("page",),
    "pasta": ("folder", "workspace", "directory"),
    "permissao": ("permission", "authority"),
    "projeto": ("project", "workspace"), "quebrado": ("broken", "malformed"),
    "quebrada": ("broken",), "rede": ("network",),
    "registro": ("record",), "registros": ("records",),
    "resposta": ("response", "answer"), "tema": ("topic",),
    "temas": ("topics",), "teste": ("test",), "testes": ("tests", "pytest"),
    "tipo": ("type", "kind"), "trabalho": ("work", "task"),
    "usuario": ("user",), "vez": ("time", "instead"),
    # nouns: software / agent domain
    "agente": ("agent",), "ambiente": ("environment",),
    "automatico": ("automatic",), "automaticamente": ("automatically",),
    "banco": ("database",), "biblioteca": ("library",),
    "cache": ("cache",), "configuracao": ("configuration", "config"),
    "conhecimento": ("knowledge",), "consulta": ("query",),
    "contexto": ("context",), "custo": ("cost",),
    "dependencia": ("dependency",), "diretorio": ("directory",),
    "documentacao": ("documentation",), "fila": ("queue",),
    "funcao": ("function",), "historico": ("history",),
    "indice": ("index",), "instalacao": ("installation", "setup"),
    "instrucao": ("instruction",), "janela": ("window",),
    "limite": ("limit",), "lista": ("list",),
    "local": ("local",), "mensagem": ("message",),
    "mudancas": ("changes",), "nivel": ("level",),
    "nome": ("name",), "numero": ("number",),
    "opcao": ("option",), "padrao": ("default",),
    "parametro": ("parameter",), "passo": ("step",),
    "pergunta": ("question", "query"), "pesquisa": ("research", "search"),
    "processo": ("process",), "programa": ("program",),
    "proposta": ("proposal",), "provedor": ("provider",),
    "qualidade": ("quality",), "recuperacao": ("retrieval", "recovery"),
    "regra": ("rule",), "regras": ("rules",),
    "repositorio": ("repository",), "resultado": ("result", "outcome"),
    "resultados": ("results", "outcomes"), "revisao": ("review",),
    "seguranca": ("safety", "security"), "senha": ("password",),
    "servidor": ("server",), "sessao": ("session",),
    "sistema": ("system",), "tarefa": ("task",),
    "tarefas": ("tasks",), "texto": ("text",),
    "token": ("token",), "tokens": ("tokens",),
    "valor": ("value",), "versao": ("version",),
    "web": ("web", "http"),
    # adjectives / adverbs / misc
    "antes": ("before",), "apenas": ("only",),
    "exatamente": ("exactly",), "fora": ("outside",),
    "gratis": ("free",), "hora": ("time", "hour"),
    "inteiro": ("whole",), "livre": ("free",),
    "melhor": ("best", "better"), "meio": ("middle",),
    "novo": ("new",), "offline": ("offline", "local"),
    "primeiro": ("first",), "principal": ("main",),
    "proprio": ("own",), "publica": ("public",),
    "publico": ("public",), "rapido": ("fast",),
    "recente": ("recent",), "recentes": ("recent",),
    "seguro": ("safe",), "sem": ("without", "no"),
    "sempre": ("always",), "sozinho": ("alone", "automatically"),
    "sozinhas": ("alone", "automatically"), "sozinhos": ("alone",),
    "tudo": ("everything",), "unico": ("unique", "only"),
    "varios": ("several",),
}

# Regular PT->EN cognate suffixes, applied to the folded token.
_COGNATE_SUFFIXES: tuple[tuple[str, str], ...] = (
    ("coes", "tions"), ("cao", "tion"), ("dade", "ty"),
    ("mente", "ly"), ("vel", "ble"), ("agem", "age"),
    ("ismo", "ism"), ("ista", "ist"), ("ivo", "ive"),
    ("iva", "ive"), ("oso", "ous"), ("osa", "ous"),
)


def fold(token: str) -> str:
    """Lowercase and strip accents (memória -> memoria)."""
    decomposed = unicodedata.normalize("NFKD", token.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def pt_en_equivalents(token: str) -> tuple[str, ...]:
    """EN equivalents for one token; empty when none are known."""
    folded = fold(token)
    found = list(_PT_EN.get(folded, ()))
    for pt_suffix, en_suffix in _COGNATE_SUFFIXES:
        if folded.endswith(pt_suffix) and len(folded) > len(pt_suffix) + 2:
            candidate = folded[: -len(pt_suffix)] + en_suffix
            if candidate not in found:
                found.append(candidate)
            break
    return tuple(found)


def expand_query_text(query: str, tokens: list[str]) -> str:
    """Query plus its EN equivalents, for embedders that read raw text."""
    extra: list[str] = []
    for token in tokens:
        for equivalent in pt_en_equivalents(token):
            if equivalent not in extra:
                extra.append(equivalent)
    return query if not extra else f"{query} {' '.join(extra)}"
