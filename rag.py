"""
rag.py — Módulo de Busca com RAG (Retrieval-Augmented Generation)

Implementa dois modos consistentes sobre o banco de dados:
  1. RAG Simples    — busca estruturada (SQL + normalização de palavras-chave) + resposta via Gemini
  2. RAG Embeddings — busca semântica por similaridade de cosseno alinhada aos filtros estruturados + Gemini
"""

from __future__ import annotations
import calendar
import datetime
import hashlib
import json
import math
import os
import re
import unicodedata
from dotenv import load_dotenv

load_dotenv(override=True)


# ─── HELPERS ──────────────────────────────────────────────────────────────────

_MESES = {
    "janeiro": 1,
    "fevereiro": 2,
    "marco": 3,
    "abril": 4,
    "maio": 5,
    "junho": 6,
    "julho": 7,
    "agosto": 8,
    "setembro": 9,
    "outubro": 10,
    "novembro": 11,
    "dezembro": 12,
}

_STOPWORDS = {
    "de", "da", "do", "das", "dos", "em", "no", "na", "nos", "nas",
    "o", "a", "os", "as", "um", "uma", "uns", "umas", "e", "ou", "é",
    "que", "para", "pra", "com", "sem", "por", "sobre", "entre",
    "quais", "qual", "quanto", "quantas", "quantos", "quantidade",
    "contar", "conte", "me", "mostre", "liste", "busque", "encontre",
    "ha", "existe", "existem", "quero", "saber", "valor", "valores",
    "total", "soma", "somatorio", "gasto", "gastos", "gastei", "custo", "custos",
    "menor", "menores", "maior", "maiores", "barato", "barata", "baratos", "baratas",
    "caro", "cara", "caros", "caras", "minimo", "maximo", "mais", "menos",
    "nota", "notas", "fiscal", "fiscais", "nf", "nfs",
    "registrado", "registrada", "registrados", "registradas",
    "foram", "foi", "sao", "era", "eram", "teve", "tiveram",
    "emitida", "emitidas", "emitido", "emitidos",
    "comprada", "compradas", "comprado", "comprados",
    "feita", "feitas", "feito", "feitos", "realizada", "realizadas",
    "ano", "anos", "mes", "meses", "periodo", "periodos", "data",
    "top", "relacionadas", "relacionados", "relacionada", "relacionado",
}


def _get_gemini_api_key() -> str:
    """Obtém a chave Gemini atual (incluindo atualizações em runtime)."""
    return os.getenv("GEMINI_API_KEY", "").strip()


def _normalizar_texto(texto: str) -> str:
    """Remove acentos e converte para minúsculas."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return sem_acento.lower()


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Similaridade de cosseno entre dois vetores."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _gemini_client():
    from google import genai
    return genai.Client(api_key=_get_gemini_api_key())


def _extrair_ano_mes(pergunta: str) -> tuple[int | None, int | None]:
    """Extrai ano e/ou mês da pergunta (ex: 'em 2025', 'março de 2024')."""
    p = _normalizar_texto(pergunta)
    ano_m = re.search(r"\b(202[0-9]|201[0-9]|203[0-9])\b", p)
    ano = int(ano_m.group(1)) if ano_m else None
    mes = None
    for nome, num in _MESES.items():
        if re.search(rf"\b{nome}\b", p):
            mes = num
            break
    return ano, mes


def _extrair_numero_pergunta(pergunta: str, ano: int | None = None) -> int | None:
    """Extrai número explícito de quantidade (ex: 'as 3 menores', 'top 5'), ignorando anos."""
    for m in re.finditer(r"\b(\d+)\b", pergunta):
        num = int(m.group(1))
        if ano is not None and num == ano:
            continue
        if 2010 <= num <= 2039:
            continue
        return num
    return None


def _detectar_intencao(pergunta: str) -> dict:
    """
    Detecta intenção quantitativa na pergunta.
    Retorna dict com 'tipo' (None | 'menor' | 'maior' | 'contagem' | 'total') e 'quantidade'.
    """
    p = _normalizar_texto(pergunta)
    ano, _ = _extrair_ano_mes(pergunta)
    n = _extrair_numero_pergunta(pergunta, ano=ano)

    if any(w in p for w in ["menor", "menore", "mais barato", "mais barata", "menor valor", "barato", "barata", "minimo"]):
        return {"tipo": "menor", "quantidade": n or 3}
    if any(w in p for w in ["maior", "maiore", "mais caro", "mais cara", "maior valor", "caro", "cara", "maximo"]):
        return {"tipo": "maior", "quantidade": n or 3}
    if any(w in p for w in ["quantas", "quantos", "quantidade", "contar", "conte"]):
        return {"tipo": "contagem", "quantidade": None}
    if any(w in p for w in ["total", "soma", "somatorio", "quanto gast", "valor total", "custo total", "quanto foi", "quanto cust"]):
        return {"tipo": "total", "quantidade": None}
    return {"tipo": None, "quantidade": n}


def _variantes_token(tok: str) -> set[str]:
    """Gera variações simples de singular/plural em português para o token normalizado."""
    variantes = {tok}
    if tok.endswith("oes") and len(tok) > 4:
        variantes.add(tok[:-3] + "ao")
    elif tok.endswith("ais") and len(tok) > 4:
        variantes.add(tok[:-3] + "al")
    elif tok.endswith("eis") and len(tok) > 4:
        variantes.add(tok[:-3] + "el")
    elif tok.endswith("is") and len(tok) > 4:
        variantes.add(tok[:-2] + "il")
        variantes.add(tok[:-1])
    elif tok.endswith("ns") and len(tok) > 3:
        variantes.add(tok[:-2] + "m")
    elif tok.endswith(("res", "zes", "ses")) and len(tok) > 5:
        variantes.add(tok[:-2])
    elif tok.endswith("es") and len(tok) > 4:
        variantes.add(tok[:-1])
    elif tok.endswith("s") and len(tok) > 3:
        variantes.add(tok[:-1])
    return {v for v in variantes if len(v) >= 3}


def _extrair_tokens_busca(pergunta: str, ano: int | None = None, mes: int | None = None) -> tuple[list[str], bool]:
    """
    Extrai tokens normalizados relevantes para filtro textual e indica se há conjunção
    ('e'/'ou') entre termos (caso em que qualquer termo deve casar).
    """
    p_norm = _normalizar_texto(pergunta)
    ignorar = set(_STOPWORDS)
    if ano is not None:
        ignorar.add(str(ano))
    if mes is not None:
        ignorar.update(_MESES.keys())

    raw_tokens = re.findall(r"\b\w{3,}\b", p_norm)
    tokens = []
    for t in raw_tokens:
        if t.isdigit():
            continue
        if t not in ignorar and t not in tokens:
            tokens.append(t)

    # Verifica se existe 'e' ou 'ou' ligando diretamente dois tokens relevantes
    modo_ou = False
    if len(tokens) >= 2:
        for i in range(len(tokens) - 1):
            t1 = re.escape(tokens[i])
            t2 = re.escape(tokens[i + 1])
            if re.search(rf"\b{t1}\s+(?:e|ou)\s+{t2}\b", p_norm):
                modo_ou = True
                break

    return tokens[:8], modo_ou


def _garantir_coluna_embedding(db) -> bool:
    """Garante que a coluna 'embedding' exista em contas_a_pagar (SQLite e PostgreSQL)."""
    from sqlalchemy import text as sql_text

    try:
        db.execute(sql_text("SELECT embedding FROM contas_a_pagar LIMIT 1"))
        return True
    except Exception:
        try:
            db.rollback()
            db.execute(sql_text("ALTER TABLE contas_a_pagar ADD COLUMN embedding TEXT"))
            db.commit()
            return True
        except Exception as e:
            db.rollback()
            print(f"[RAG] Erro ao criar coluna embedding: {e}")
            return False


def _consultar_notas_base(
    db,
    ano: int | None = None,
    mes: int | None = None,
    ordem: str = "data_desc",
    incluir_embedding: bool = False,
) -> list[dict]:
    """
    Consulta notas ativas no banco (compatível com SQLite e PostgreSQL),
    filtrando por período quando informado e deduplicando múltiplas classificações.
    """
    from sqlalchemy import text as sql_text

    tem_embedding = _garantir_coluna_embedding(db) if incluir_embedding else False

    filtros = ["cp.ativo = TRUE"]
    params: dict = {}

    if ano is not None:
        if mes is not None:
            ultimo_dia = calendar.monthrange(ano, mes)[1]
            params["dt_ini"] = datetime.date(ano, mes, 1)
            params["dt_fim"] = datetime.date(ano, mes, ultimo_dia)
        else:
            params["dt_ini"] = datetime.date(ano, 1, 1)
            params["dt_fim"] = datetime.date(ano, 12, 31)
        filtros.append("cp.data_emissao >= :dt_ini AND cp.data_emissao <= :dt_fim")

    order_sql = {
        "valor_asc": "cp.valor_total ASC, cp.id ASC",
        "valor_desc": "cp.valor_total DESC, cp.id DESC",
        "data_desc": "cp.data_emissao DESC, cp.id DESC",
    }.get(ordem, "cp.data_emissao DESC, cp.id DESC")

    col_emb = ", cp.embedding" if tem_embedding else ", NULL AS embedding"
    where_sql = " AND ".join(filtros)
    query = sql_text(f"""
        SELECT
            cp.id,
            cp.numero_nf,
            f.razao_social AS fornecedor,
            cp.data_emissao,
            cp.valor_total,
            cp.descricao_produtos,
            td.categoria,
            td.descricao AS subcategoria
            {col_emb}
        FROM contas_a_pagar cp
        JOIN fornecedores f ON f.id = cp.fornecedor_id
        LEFT JOIN classificacoes_conta_pagar ccp ON ccp.conta_pagar_id = cp.id
        LEFT JOIN tipos_despesa td ON td.id = ccp.tipo_despesa_id
        WHERE {where_sql}
        ORDER BY {order_sql}
    """)

    rows = db.execute(query, params).fetchall()
    notas_por_id: dict[int, dict] = {}
    ordem_ids: list[int] = []

    for row_id, numero_nf, fornecedor, data_emissao, valor_total, desc, categoria, subcategoria, embedding in rows:
        if row_id not in notas_por_id:
            ordem_ids.append(row_id)
            notas_por_id[row_id] = {
                "id": row_id,
                "numero_nf": numero_nf,
                "fornecedor": fornecedor or "",
                "data_emissao": str(data_emissao),
                "valor_total": float(valor_total) if valor_total else 0.0,
                "descricao_produtos": desc or "",
                "categoria": categoria or "",
                "subcategoria": subcategoria or "",
                "_categorias": [categoria] if categoria else [],
                "_subcategorias": [subcategoria] if subcategoria else [],
                "_embedding": embedding,
            }
        else:
            if categoria and categoria not in notas_por_id[row_id]["_categorias"]:
                notas_por_id[row_id]["_categorias"].append(categoria)
                notas_por_id[row_id]["categoria"] = ", ".join(notas_por_id[row_id]["_categorias"])
            if subcategoria and subcategoria not in notas_por_id[row_id]["_subcategorias"]:
                notas_por_id[row_id]["_subcategorias"].append(subcategoria)
                notas_por_id[row_id]["subcategoria"] = ", ".join(notas_por_id[row_id]["_subcategorias"])

    return [notas_por_id[rid] for rid in ordem_ids]


def _texto_pesquisavel_nota(nota: dict) -> str:
    """Retorna texto normalizado pesquisável da nota (produtos, fornecedor, categoria e NF)."""
    return _normalizar_texto(
        f"{nota.get('descricao_produtos', '')} "
        f"{nota.get('fornecedor', '')} "
        f"{nota.get('categoria', '')} "
        f"{nota.get('numero_nf', '')}"
    )


def _filtrar_notas_por_tokens(notas: list[dict], tokens: list[str], modo_ou: bool = False) -> list[dict]:
    """
    Filtra notas usando normalização de acentos e singular/plural em português.
    Quando não há conjunção ('e'/'ou'), exige todos os tokens; caso contrário exige ao menos um.
    """
    if not tokens:
        return list(notas)

    grupos_variantes = [_variantes_token(t) for t in tokens]
    selecionadas: list[tuple[int, dict]] = []

    for nota in notas:
        texto = _texto_pesquisavel_nota(nota)
        hits = 0
        for variantes in grupos_variantes:
            if any(re.search(rf"\b{re.escape(v)}", texto) for v in variantes):
                hits += 1

        if modo_ou:
            if hits > 0:
                selecionadas.append((hits, nota))
        else:
            if hits == len(grupos_variantes):
                selecionadas.append((hits, nota))

    return [n for _, n in selecionadas]


def _limpar_nota_publica(nota: dict, incluir_similaridade: float | None = None) -> dict:
    """Remove campos internos de controle antes de serializar na resposta JSON."""
    item = {
        "numero_nf": nota.get("numero_nf"),
        "fornecedor": nota.get("fornecedor"),
        "data_emissao": nota.get("data_emissao"),
        "valor_total": nota.get("valor_total", 0.0),
        "descricao_produtos": nota.get("descricao_produtos", ""),
        "categoria": nota.get("categoria", ""),
    }
    if incluir_similaridade is not None:
        item["similaridade"] = round(incluir_similaridade, 4)
    return item


def _gerar_resposta_local(notas: list[dict], pergunta: str, modo: str) -> str:
    """Gera resposta estruturada local inteligente quando a API do Gemini não está disponível."""
    if not notas:
        return f'Nenhuma nota fiscal encontrada para a consulta: "{pergunta}".'

    p = _normalizar_texto(pergunta)
    notas_resp = list(notas)
    ano, mes = _extrair_ano_mes(pergunta)
    n_pedido = _extrair_numero_pergunta(pergunta, ano=ano)

    # Intenção: quantas notas / contagem
    if any(w in p for w in ["quantas", "quantos", "quantidade", "contar", "conte"]):
        cats: dict[str, int] = {}
        total = 0.0
        for n in notas_resp:
            cat = n.get("categoria") or "Sem categoria"
            cats[cat] = cats.get(cat, 0) + 1
            total += float(n.get("valor_total") or 0)
        linhas = [
            f'Contagem de notas para "{pergunta}":',
            f"• Total: {len(notas_resp)} nota(s) encontrada(s)",
            f"• Valor total: R$ {total:,.2f}",
            "• Por categoria:",
        ]
        for cat, cnt in sorted(cats.items(), key=lambda x: -x[1]):
            linhas.append(f"   - {cat}: {cnt} nota(s)")
        return "\n".join(linhas)

    # Intenção: menores / mais baratas
    if any(w in p for w in ["menor", "menore", "mais barato", "mais barata", "menor valor", "barato", "barata", "minimo"]):
        notas_resp = sorted(notas_resp, key=lambda x: float(x.get("valor_total") or 0))
        qtd = n_pedido or 3
        notas_resp = notas_resp[:qtd]
        total = sum(float(n.get("valor_total") or 0) for n in notas_resp)
        linhas = [
            f'As {qtd} menor(es) nota(s) fiscal(is) para "{pergunta}":',
            f"• Soma das {qtd} menores: R$ {total:,.2f}",
            "",
        ]
        for i, n in enumerate(notas_resp, 1):
            linhas.append(
                f'{i}. NF {n.get("numero_nf", "N/A")} — {n.get("fornecedor", "N/A")} '
                f'-> R$ {float(n.get("valor_total") or 0):,.2f} (em {n.get("data_emissao", "N/A")})'
            )
        return "\n".join(linhas)

    # Intenção: maiores / mais caras
    if any(w in p for w in ["maior", "maiore", "mais caro", "mais cara", "maior valor", "caro", "cara", "maximo"]):
        notas_resp = sorted(notas_resp, key=lambda x: float(x.get("valor_total") or 0), reverse=True)
        qtd = n_pedido or 3
        notas_resp = notas_resp[:qtd]
        total = sum(float(n.get("valor_total") or 0) for n in notas_resp)
        linhas = [
            f'As {qtd} maior(es) nota(s) fiscal(is) para "{pergunta}":',
            f"• Soma das {qtd} maiores: R$ {total:,.2f}",
            "",
        ]
        for i, n in enumerate(notas_resp, 1):
            linhas.append(
                f'{i}. NF {n.get("numero_nf", "N/A")} — {n.get("fornecedor", "N/A")} '
                f'-> R$ {float(n.get("valor_total") or 0):,.2f} (em {n.get("data_emissao", "N/A")})'
            )
        return "\n".join(linhas)

    # Intenção: total / soma / quanto gastei
    if any(w in p for w in ["total", "soma", "somatorio", "quanto gast", "valor total", "custo total", "quanto foi", "quanto cust"]):
        total = sum(float(n.get("valor_total") or 0) for n in notas_resp)
        fornecedores = sorted({n.get("fornecedor") for n in notas_resp if n.get("fornecedor")})
        cats = sorted({n.get("categoria") for n in notas_resp if n.get("categoria")})
        linhas = [
            f'Total de gastos para "{pergunta}":',
            f"• {len(notas_resp)} nota(s) considerada(s)",
            f"• Valor total: R$ {total:,.2f}",
        ]
        if ano:
            linhas.append(f"• Período: {f'{mes}/{ano}' if mes else ano}")
        if cats:
            linhas.append(f"• Categorias: {', '.join(cats[:4])}")
        linhas.append(f"• Fornecedores: {', '.join(fornecedores[:5])}" + ("..." if len(fornecedores) > 5 else "."))
        return "\n".join(linhas)

    # Intenção: por período / data
    if ano:
        total = sum(float(n.get("valor_total") or 0) for n in notas_resp)
        fornecedores = sorted({n.get("fornecedor") for n in notas_resp if n.get("fornecedor")})
        periodo = f"{mes}/{ano}" if mes else str(ano)
        linhas = [
            f'Notas fiscais do período {periodo} para "{pergunta}":',
            f"• {len(notas_resp)} nota(s) encontrada(s)",
            f"• Total do período: R$ {total:,.2f}",
            f"• Fornecedores: {', '.join(fornecedores[:5])}" + ("..." if len(fornecedores) > 5 else "."),
            "",
            f"Registros (top {min(5, len(notas_resp))}):",
        ]
        for i, n in enumerate(notas_resp[:5], 1):
            linhas.append(
                f'{i}. NF {n.get("numero_nf", "N/A")} — {n.get("fornecedor", "N/A")} '
                f'(R$ {float(n.get("valor_total") or 0):,.2f} em {n.get("data_emissao", "N/A")})'
            )
        return "\n".join(linhas)

    # Resposta padrão
    total = sum(float(n.get("valor_total") or 0) for n in notas_resp)
    fornecedores = sorted({n.get("fornecedor") for n in notas_resp if n.get("fornecedor")})
    qtd = n_pedido or 5
    linhas = [
        f'Resumo da busca ({modo}) para "{pergunta}":',
        f"• {len(notas_resp)} nota(s) fiscal(is) encontrada(s), totalizando R$ {total:,.2f}.",
        f"• Fornecedores envolvidos: {', '.join(fornecedores[:5])}" + ("..." if len(fornecedores) > 5 else "."),
        "",
        f"Principais registros (top {min(qtd, len(notas_resp))}):",
    ]
    for i, n in enumerate(notas_resp[:qtd], 1):
        linhas.append(
            f'{i}. NF {n.get("numero_nf", "N/A")} — {n.get("fornecedor", "N/A")} '
            f'(R$ {float(n.get("valor_total") or 0):,.2f} em {n.get("data_emissao", "N/A")})'
        )
    return "\n".join(linhas)


def _formatar_contexto_notas(notas: list[dict], limite: int = 15) -> str:
    """Formata resumo estatístico + amostra das notas para o LLM."""
    if not notas:
        return "Nenhuma nota encontrada."

    total = sum(float(n.get("valor_total") or 0) for n in notas)
    categorias = sorted({n.get("categoria") for n in notas if n.get("categoria")})
    fornecedores = sorted({n.get("fornecedor") for n in notas if n.get("fornecedor")})

    linhas = [
        "RESUMO EXATO DO CONJUNTO ENCONTRADO:",
        f"- Quantidade total de notas encontradas: {len(notas)}",
        f"- Valor total somado de todas as {len(notas)} notas: R$ {total:,.2f}",
        f"- Categorias: {', '.join(categorias) if categorias else 'N/A'}",
        f"- Fornecedores ({len(fornecedores)}): {', '.join(fornecedores[:10])}" + ("..." if len(fornecedores) > 10 else ""),
        "",
        f"AMOSTRA DOS REGISTROS (mostrando {min(len(notas), limite)} de {len(notas)}):",
    ]
    for i, n in enumerate(notas[:limite], 1):
        linhas.append(
            f"{i}. NF {n.get('numero_nf', 'N/A')} | "
            f"Fornecedor: {n.get('fornecedor', 'N/A')} | "
            f"Categoria: {n.get('categoria', 'N/A')} | "
            f"Data: {n.get('data_emissao', 'N/A')} | "
            f"Valor: R$ {float(n.get('valor_total') or 0):,.2f} | "
            f"Descrição: {str(n.get('descricao_produtos', 'N/A'))[:120]}"
        )
    if len(notas) > limite:
        linhas.append(f"... e mais {len(notas) - limite} nota(s) incluídas no resumo exato acima.")
    return "\n".join(linhas)


def _gerar_resposta_llm(contexto: str, pergunta: str, modo: str, notas: list[dict] | None = None) -> str:
    """Envia contexto + pergunta para o Gemini e retorna resposta elaborada (com fallback local)."""
    if not notas:
        return f'Nenhuma nota fiscal encontrada para a consulta: "{pergunta}".'

    if not _get_gemini_api_key():
        return _gerar_resposta_local(notas, pergunta, modo)

    prompt = f"""Você é um assistente financeiro especializado em agronegócio.
O usuário fez a seguinte pergunta sobre as notas fiscais registradas no sistema:

PERGUNTA: {pergunta}

MODO DE BUSCA UTILIZADO: {modo}

DADOS ENCONTRADOS NO BANCO DE DADOS:
{contexto}

Com base APENAS nos dados acima (use sempre os números exatos do RESUMO EXATO quando responder sobre quantidades e somas totais), responda a pergunta de forma clara, objetiva e bem estruturada.
Use formatação com listas e valores monetários em R$ quando apropriado.
Responda em português brasileiro."""

    try:
        client = _gemini_client()
        modelos = [
            "gemini-flash-lite-latest",
            "gemini-flash-latest",
            "gemini-3.7-flash",
        ]
        for modelo in modelos:
            try:
                resp = client.models.generate_content(model=modelo, contents=prompt)
                if resp and resp.text:
                    return resp.text.strip()
            except Exception:
                continue
        return _gerar_resposta_local(notas, pergunta, modo)
    except Exception:
        return _gerar_resposta_local(notas, pergunta, modo)


def _recuperar_notas_estruturado(pergunta: str, db, incluir_embedding: bool = False) -> dict:
    """
    Pipeline unificado de recuperação estruturada usado por ambos os modos para garantir
    consistência em filtros temporais, intenções quantitativas e normalização lexical.
    """
    intencao = _detectar_intencao(pergunta)
    ano, mes = _extrair_ano_mes(pergunta)
    tokens, modo_ou = _extrair_tokens_busca(pergunta, ano=ano, mes=mes)

    ordem = "data_desc"
    if intencao["tipo"] == "menor":
        ordem = "valor_asc"
    elif intencao["tipo"] == "maior":
        ordem = "valor_desc"

    candidatas = _consultar_notas_base(
        db,
        ano=ano,
        mes=mes,
        ordem=ordem,
        incluir_embedding=incluir_embedding,
    )
    filtradas = _filtrar_notas_por_tokens(candidatas, tokens, modo_ou=modo_ou)

    if intencao["tipo"] in ("menor", "maior"):
        qtd = intencao["quantidade"] or 3
        filtradas = filtradas[:qtd]

    return {
        "intencao": intencao,
        "ano": ano,
        "mes": mes,
        "tokens": tokens,
        "modo_ou": modo_ou,
        "candidatas": candidatas,
        "filtradas": filtradas,
    }


# ─── RAG SIMPLES ──────────────────────────────────────────────────────────────

def busca_simples(pergunta: str, db) -> dict:
    """
    RAG Simples: extrai intenções, período e palavras-chave normalizadas da pergunta
    e busca no banco de dados.
    """
    rec = _recuperar_notas_estruturado(pergunta, db, incluir_embedding=False)
    intencao = rec["intencao"]
    tokens = rec["tokens"]
    notas_raw = rec["filtradas"]

    notas_publicas = [_limpar_nota_publica(n) for n in notas_raw]
    notas_exib = notas_publicas if intencao["tipo"] in ("menor", "maior") else notas_publicas[:10]

    contexto = _formatar_contexto_notas(notas_publicas)
    resposta = _gerar_resposta_llm(
        contexto,
        pergunta,
        "RAG Simples (busca por palavras-chave)",
        notas=notas_publicas,
    )

    return {
        "modo": "simples",
        "tokens_buscados": tokens,
        "total_encontrado": len(notas_publicas),
        "notas": notas_exib,
        "resposta": resposta,
    }


# ─── RAG EMBEDDINGS ───────────────────────────────────────────────────────────

_STOPWORDS_SEMANTICAS = _STOPWORDS | {
    "tive", "tivemos", "houve", "algum", "alguma", "alguns", "algumas",
    "vinda", "vindo", "vindas", "vindos", "envolvendo", "envolveu", "envolveram",
    "neste", "nesta", "nesse", "nessa", "esse", "essa", "este", "esta", "contra",
}

_SINONIMOS_SEMANTICOS = {
    "banco": ["bancaria", "bancarias", "bancario", "financeira", "financeiras", "tarifa"],
    "bancos": ["bancaria", "bancarias", "bancario", "financeira", "financeiras", "tarifa"],
    "instituicoes": ["bancarias", "financeiras"],
    "tarifa": ["tarifas", "taxa", "taxas"],
    "cobranca": ["despesa", "tarifa", "taxa"],
    "praga": ["defensivos", "agricolas", "pulverizacao", "herbicida", "fungicida", "inseticida"],
    "pragas": ["defensivos", "agricolas", "pulverizacao", "herbicida", "fungicida", "inseticida"],
    "lavoura": ["agricolas", "plantacao", "defensivos", "soja", "milho"],
    "plantacao": ["agricolas", "lavoura", "defensivos", "soja", "milho"],
    "trator": ["maquinas", "implementos", "aquisicao", "investimentos"],
    "tratores": ["maquinas", "implementos", "aquisicao", "investimentos"],
    "colheitadeira": ["maquinas", "implementos", "colheita", "investimentos"],
    "colheitadeiras": ["maquinas", "implementos", "colheita", "investimentos"],
    "caminhonete": ["veiculos", "aquisicao", "investimentos"],
    "caminhonetes": ["veiculos", "aquisicao", "investimentos"],
    "investimento": ["investimentos", "aquisicao", "maquinas", "veiculos"],
    "compra": ["aquisicao", "investimentos"],
    "oficina": ["manutencao", "maquinas", "pecas", "mecanica"],
    "conserto": ["manutencao", "mecanica", "pecas", "maquinas"],
    "reparo": ["manutencao", "mecanica", "pecas", "maquinas"],
    "funcionario": ["recursos", "humanos", "salarios", "encargos", "obra"],
    "funcionarios": ["recursos", "humanos", "salarios", "encargos", "obra"],
    "pessoal": ["recursos", "humanos", "salarios", "obra"],
    "tributo": ["impostos", "taxas", "itr", "iptu", "ipva", "incra"],
    "tributos": ["impostos", "taxas", "itr", "iptu", "ipva", "incra"],
    "logistica": ["frete", "transporte"],
    "carga": ["frete", "transporte"],
    "cargas": ["frete", "transporte"],
    "despesas": ["despesa"],
    "produtos": ["produto", "insumos"],
    "proteger": ["protecao", "defensivos"],
}


def _gerar_embedding_local(texto: str, dim: int = 512) -> list[float]:
    """Gera vetor semântico local ponderado (tokens sem stopwords + radicais + sinônimos)."""
    vec = [0.0] * dim
    clean = re.sub(r"[^\w\s]", " ", _normalizar_texto(texto))
    palavras = [p for p in clean.split() if len(p) >= 2 and p not in _STOPWORDS_SEMANTICAS]

    # Fallback caso todas as palavras tenham sido filtradas
    if not palavras:
        palavras = [p for p in clean.split() if len(p) >= 2]

    weighted_tokens: list[tuple[str, float]] = []
    for p in palavras:
        weighted_tokens.append((p, 3.0))
        if len(p) >= 3:
            for v in _variantes_token(p):
                if v != p:
                    weighted_tokens.append((v, 2.0))
            if len(p) >= 6:
                weighted_tokens.append((f"stem:{p[:5]}", 1.5))
            for sin in _SINONIMOS_SEMANTICOS.get(p, ()):
                weighted_tokens.append((sin, 2.5))

    for tok, peso in weighted_tokens:
        h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if (h // dim) % 2 == 0 else -1.0
        vec[idx] += sign * peso

    norm = math.sqrt(sum(x * x for x in vec))
    if norm > 0:
        vec = [round(x / norm, 6) for x in vec]
    return vec


def _gerar_embedding(texto: str) -> list[float] | None:
    """Gera embedding via API Gemini (text-embedding-004 / gemini-embedding-001), com fallback local."""
    if not texto.strip():
        return None
    api_key = _get_gemini_api_key()
    if api_key:
        try:
            client = _gemini_client()
            for model_name in ("text-embedding-004", "gemini-embedding-001"):
                try:
                    resp = client.models.embed_content(
                        model=model_name,
                        contents=texto[:2000],
                    )
                    if resp and resp.embeddings:
                        return list(resp.embeddings[0].values)
                except Exception:
                    continue
        except Exception as e:
            print(f"[RAG] Erro ao gerar embedding Gemini (usando fallback local): {e}")
    return _gerar_embedding_local(texto)


def _texto_para_embedding(nota: dict) -> str:
    """Monta texto completo da nota para geração de embedding semântico."""
    subcat = nota.get("subcategoria", "")
    cat_full = f"{nota.get('categoria', '')} - {subcat}".strip(" -") if subcat else nota.get("categoria", "")
    return (
        f"{nota.get('descricao_produtos', '')} | "
        f"Fornecedor: {nota.get('fornecedor', '')} | "
        f"Categoria: {cat_full}"
    )


def _similaridade_nota(nota: dict, emb_pergunta: list[float], emb_local_pergunta: list[float]) -> float:
    """
    Calcula similaridade de cosseno usando o embedding armazenado quando compatível
    com a dimensão da pergunta; caso contrário usa vetores locais no mesmo espaço.
    """
    raw_emb = nota.get("_embedding")
    if raw_emb:
        try:
            parsed = json.loads(raw_emb)
            if isinstance(parsed, list) and len(parsed) == len(emb_pergunta):
                return _cosine_similarity(emb_pergunta, parsed)
        except Exception:
            pass
    emb_local_nota = _gerar_embedding_local(_texto_para_embedding(nota), dim=len(emb_local_pergunta))
    return _cosine_similarity(emb_local_pergunta, emb_local_nota)


def atualizar_embeddings_pendentes(db, limite: int = 50) -> int:
    """
    Gera e salva embeddings para notas que ainda não possuem.
    Chame periodicamente ou após seed.
    """
    from sqlalchemy import text as sql_text

    if not _garantir_coluna_embedding(db):
        return 0

    rows = db.execute(sql_text(f"""
        SELECT
            cp.id,
            cp.descricao_produtos,
            f.razao_social AS fornecedor,
            td.categoria
        FROM contas_a_pagar cp
        JOIN fornecedores f ON f.id = cp.fornecedor_id
        LEFT JOIN classificacoes_conta_pagar ccp ON ccp.conta_pagar_id = cp.id
        LEFT JOIN tipos_despesa td ON td.id = ccp.tipo_despesa_id
        WHERE (cp.embedding IS NULL OR cp.embedding = '') AND cp.ativo = TRUE
        LIMIT {limite}
    """)).fetchall()

    atualizadas = 0
    processados = set()
    for row_id, desc, fornecedor, categoria in rows:
        if row_id in processados or not desc:
            continue
        processados.add(row_id)
        texto = _texto_para_embedding({
            "descricao_produtos": desc,
            "fornecedor": fornecedor or "",
            "categoria": categoria or "",
        })
        emb = _gerar_embedding(texto)
        if emb:
            db.execute(
                sql_text("UPDATE contas_a_pagar SET embedding = :emb WHERE id = :id"),
                {"emb": json.dumps(emb), "id": row_id},
            )
            atualizadas += 1

    db.commit()
    return atualizadas


def busca_embeddings(pergunta: str, db, top_k: int = 10) -> dict:
    """
    RAG Semântico: gera embedding da pergunta e calcula similaridade de cosseno,
    mantendo os mesmos filtros de intenção, período e tokens da busca simples para
    assegurar consistência entre os dois modos.
    """
    rec = _recuperar_notas_estruturado(pergunta, db, incluir_embedding=True)
    intencao = rec["intencao"]
    candidatas = rec["candidatas"]
    filtradas = rec["filtradas"]

    emb_local_pergunta = _gerar_embedding_local(pergunta)
    emb_pergunta = _gerar_embedding(pergunta) or emb_local_pergunta

    total_com_embedding = sum(1 for n in candidatas if n.get("_embedding"))

    # Quando há intenção estruturada/quantitativa (total, contagem, menor, maior),
    # mantemos o mesmo conjunto recuperado para garantir consistência com a busca simples.
    if intencao["tipo"] in ("menor", "maior", "total", "contagem"):
        com_score = [
            (_similaridade_nota(n, emb_pergunta, emb_local_pergunta), n)
            for n in filtradas
        ]
        notas_publicas = [_limpar_nota_publica(n, incluir_similaridade=sim) for sim, n in com_score]
        notas_exib = notas_publicas if intencao["tipo"] in ("menor", "maior") else notas_publicas[:top_k]
    else:
        # Em consultas abertas sem intenção quantitativa, priorizamos relevância semântica real:
        # só aproveitamos o filtro literal quando não vem de 'modo_ou' e atinge similaridade mínima.
        SIM_MIN_ESTRITO = 0.20
        SIM_MIN_SEMANTICA = 0.25

        aprovadas_filtradas = []
        if filtradas and not rec["modo_ou"]:
            for n in filtradas:
                sim = _similaridade_nota(n, emb_pergunta, emb_local_pergunta)
                if sim >= SIM_MIN_ESTRITO:
                    aprovadas_filtradas.append((sim, n))
            aprovadas_filtradas.sort(key=lambda x: x[0], reverse=True)

        if aprovadas_filtradas:
            notas_publicas = [_limpar_nota_publica(n, incluir_similaridade=sim) for sim, n in aprovadas_filtradas]
            notas_exib = notas_publicas[:top_k]
        else:
            scored = []
            for n in candidatas:
                sim = _similaridade_nota(n, emb_pergunta, emb_local_pergunta)
                if sim >= SIM_MIN_SEMANTICA:
                    scored.append((sim, n))
            scored.sort(key=lambda x: x[0], reverse=True)
            top = scored[:top_k]
            notas_publicas = [_limpar_nota_publica(n, incluir_similaridade=sim) for sim, n in top]
            notas_exib = notas_publicas

    contexto = _formatar_contexto_notas(notas_publicas)
    resposta = _gerar_resposta_llm(
        contexto,
        pergunta,
        "RAG Semântico (embeddings + similaridade de cosseno)",
        notas=notas_publicas,
    )

    return {
        "modo": "embeddings",
        "tokens_buscados": rec["tokens"],
        "total_encontrado": len(notas_publicas),
        "total_com_embedding": total_com_embedding or len(candidatas),
        "total_retornado": len(notas_exib),
        "notas": notas_exib,
        "resposta": resposta,
    }
