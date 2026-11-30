"""
rag.py — Módulo de Busca com RAG (Retrieval-Augmented Generation)

Implementa dois modos:
  1. RAG Simples    — busca por palavras-chave (SQL ILIKE) + resposta via Gemini
  2. RAG Embeddings — busca semântica por similaridade de cosseno + Gemini
"""

from __future__ import annotations
import os
import json
import math
import re
from dotenv import load_dotenv

load_dotenv(override=True)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")


# ─── HELPERS ──────────────────────────────────────────────────────────────────

def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Similaridade de cosseno entre dois vetores."""
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _gemini_client():
    from google import genai
    return genai.Client(api_key=GEMINI_API_KEY)


def _extrair_numero_pergunta(pergunta: str) -> int | None:
    """Extrai número explícito da pergunta (ex: 'as 3 menores', 'top 5')."""
    m = re.search(r'\b(\d+)\b', pergunta)
    return int(m.group(1)) if m else None


def _extrair_ano_mes(pergunta: str) -> tuple:
    """Extrai ano e/ou mês da pergunta (ex: 'em 2025', 'janeiro de 2024')."""
    meses = {
        'janeiro': 1, 'fevereiro': 2, 'marco': 3, 'marco': 3, 'abril': 4,
        'maio': 5, 'junho': 6, 'julho': 7, 'agosto': 8,
        'setembro': 9, 'outubro': 10, 'novembro': 11, 'dezembro': 12
    }
    p = pergunta.lower()
    ano_m = re.search(r'\b(202[0-9]|201[0-9])\b', p)
    ano = int(ano_m.group(1)) if ano_m else None
    mes = None
    for nome, num in meses.items():
        if nome in p:
            mes = num
            break
    return ano, mes


def _gerar_resposta_local(notas: list[dict], pergunta: str, modo: str) -> str:
    """Gera resposta estruturada local inteligente quando a API do Gemini nao esta disponivel."""
    if not notas:
        return f'Nenhuma nota fiscal encontrada para a consulta: "{pergunta}".'

    p = pergunta.lower()
    notas_resp = list(notas)
    n_pedido = _extrair_numero_pergunta(pergunta)
    ano, mes = _extrair_ano_mes(pergunta)

    # Intencao: quantas notas / contagem
    if any(w in p for w in ['quantas', 'quantos', 'quantidade', 'contar', 'conte']):
        cats = {}
        for n in notas_resp:
            cat = n.get('categoria') or 'Sem categoria'
            cats[cat] = cats.get(cat, 0) + 1
        linhas = [
            f'Contagem de notas para "{pergunta}":',
            f'• Total: {len(notas_resp)} nota(s) encontrada(s)',
            '• Por categoria:',
        ]
        for cat, cnt in sorted(cats.items(), key=lambda x: -x[1]):
            linhas.append(f'   - {cat}: {cnt} nota(s)')
        return '\n'.join(linhas)

    # Intencao: menores / mais baratas
    if any(w in p for w in ['menor', 'menore', 'mais barato', 'mais barata', 'menor valor', 'barato', 'barata', 'minimo']):
        notas_resp = sorted(notas_resp, key=lambda x: float(x.get('valor_total') or 0))
        qtd = n_pedido or 3
        notas_resp = notas_resp[:qtd]
        total = sum(float(n.get('valor_total') or 0) for n in notas_resp)
        linhas = [
            f'As {qtd} menor(es) nota(s) fiscal(is) para "{pergunta}":',
            f'• Soma das {qtd} menores: R$ {total:,.2f}',
            '',
        ]
        for i, n in enumerate(notas_resp, 1):
            linhas.append(
                f'{i}. NF {n.get("numero_nf","N/A")} — {n.get("fornecedor","N/A")} '
                f'-> R$ {float(n.get("valor_total") or 0):,.2f} (em {n.get("data_emissao","N/A")})'
            )
        return '\n'.join(linhas)

    # Intencao: maiores / mais caras
    if any(w in p for w in ['maior', 'maiore', 'mais caro', 'mais cara', 'maior valor', 'caro', 'cara', 'maximo']):
        notas_resp = sorted(notas_resp, key=lambda x: float(x.get('valor_total') or 0), reverse=True)
        qtd = n_pedido or 3
        notas_resp = notas_resp[:qtd]
        total = sum(float(n.get('valor_total') or 0) for n in notas_resp)
        linhas = [
            f'As {qtd} maior(es) nota(s) fiscal(is) para "{pergunta}":',
            f'• Soma das {qtd} maiores: R$ {total:,.2f}',
            '',
        ]
        for i, n in enumerate(notas_resp, 1):
            linhas.append(
                f'{i}. NF {n.get("numero_nf","N/A")} — {n.get("fornecedor","N/A")} '
                f'-> R$ {float(n.get("valor_total") or 0):,.2f} (em {n.get("data_emissao","N/A")})'
            )
        return '\n'.join(linhas)

    # Intencao: total / soma / quanto gastei
    if any(w in p for w in ['total', 'soma', 'somatorio', 'quanto gast', 'valor total', 'custo total', 'quanto foi', 'quanto cust']):
        total = sum(float(n.get('valor_total') or 0) for n in notas_resp)
        fornecedores = sorted({n.get('fornecedor') for n in notas_resp if n.get('fornecedor')})
        cats = sorted({n.get('categoria') for n in notas_resp if n.get('categoria')})
        linhas = [
            f'Total de gastos para "{pergunta}":',
            f'• {len(notas_resp)} nota(s) considerada(s)',
            f'• Valor total: R$ {total:,.2f}',
        ]
        if ano:
            linhas.append(f'• Periodo: {ano}')
        if cats:
            linhas.append(f'• Categorias: {", ".join(cats[:4])}')
        linhas.append(f'• Fornecedores: {", ".join(fornecedores[:5])}' + ('...' if len(fornecedores) > 5 else '.'))
        return '\n'.join(linhas)

    # Intencao: por periodo / data
    if ano:
        total = sum(float(n.get('valor_total') or 0) for n in notas_resp)
        fornecedores = sorted({n.get('fornecedor') for n in notas_resp if n.get('fornecedor')})
        periodo = f'{mes}/{ano}' if mes else str(ano)
        linhas = [
            f'Notas fiscais do periodo {periodo} para "{pergunta}":',
            f'• {len(notas_resp)} nota(s) encontrada(s)',
            f'• Total do periodo: R$ {total:,.2f}',
            f'• Fornecedores: {", ".join(fornecedores[:5])}' + ('...' if len(fornecedores) > 5 else '.'),
            '',
            f'Registros (top {min(5, len(notas_resp))}):'
        ]
        for i, n in enumerate(notas_resp[:5], 1):
            linhas.append(
                f'{i}. NF {n.get("numero_nf","N/A")} — {n.get("fornecedor","N/A")} '
                f'(R$ {float(n.get("valor_total") or 0):,.2f} em {n.get("data_emissao","N/A")})'
            )
        return '\n'.join(linhas)

    # Resposta padrao
    total = sum(float(n.get('valor_total') or 0) for n in notas_resp)
    fornecedores = sorted({n.get('fornecedor') for n in notas_resp if n.get('fornecedor')})
    qtd = n_pedido or 5
    linhas = [
        f'Resumo da busca ({modo}) para "{pergunta}":',
        f'• {len(notas_resp)} nota(s) fiscal(is) encontrada(s), totalizando R$ {total:,.2f}.',
        f'• Fornecedores envolvidos: {", ".join(fornecedores[:5])}' + ('...' if len(fornecedores) > 5 else '.'),
        '',
        f'Principais registros (top {min(qtd, len(notas_resp))}):'
    ]
    for i, n in enumerate(notas_resp[:qtd], 1):
        linhas.append(
            f'{i}. NF {n.get("numero_nf","N/A")} — {n.get("fornecedor","N/A")} '
            f'(R$ {float(n.get("valor_total") or 0):,.2f} em {n.get("data_emissao","N/A")})'
        )
    return '\n'.join(linhas)


def _gerar_resposta_llm(contexto: str, pergunta: str, modo: str, notas: list[dict] | None = None) -> str:
    """Envia contexto + pergunta para o Gemini e retorna resposta elaborada."""
    if not GEMINI_API_KEY:
        return _gerar_resposta_local(notas or [], pergunta, modo)

    prompt = f"""Você é um assistente financeiro especializado em agronegócio.
O usuário fez a seguinte pergunta sobre as notas fiscais registradas no sistema:

PERGUNTA: {pergunta}

MODO DE BUSCA UTILIZADO: {modo}

DADOS ENCONTRADOS NO BANCO DE DADOS:
{contexto}

Com base APENAS nos dados acima, responda a pergunta de forma clara, objetiva e bem estruturada.
Se os dados não forem suficientes para responder completamente, diga isso claramente.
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
        return _gerar_resposta_local(notas or [], pergunta, modo)
    except Exception:
        return _gerar_resposta_local(notas or [], pergunta, modo)


def _formatar_contexto_notas(notas: list[dict], limite: int = 15) -> str:
    """Formata lista de notas como texto para o LLM."""
    if not notas:
        return "Nenhuma nota encontrada."
    linhas = []
    for i, n in enumerate(notas[:limite], 1):
        linhas.append(
            f"{i}. NF {n.get('numero_nf', 'N/A')} | "
            f"Fornecedor: {n.get('fornecedor', 'N/A')} | "
            f"Data: {n.get('data_emissao', 'N/A')} | "
            f"Valor: R$ {n.get('valor_total', 0):,.2f} | "
            f"Descrição: {n.get('descricao_produtos', 'N/A')[:120]}"
        )
    if len(notas) > limite:
        linhas.append(f"... e mais {len(notas) - limite} nota(s) encontrada(s).")
    return "\n".join(linhas)


# ─── RAG SIMPLES ──────────────────────────────────────────────────────────────

def _detectar_intencao(pergunta: str) -> dict:
    """
    Detecta intenção quantitativa na pergunta.
    Retorna dict com 'tipo' (None | 'menor' | 'maior' | 'total') e 'quantidade'.
    """
    p = pergunta.lower()
    n = _extrair_numero_pergunta(pergunta)

    if any(w in p for w in ['menor', 'menore', 'mais barato', 'mais barata', 'menor valor', 'barato', 'barata', 'mínimo', 'minimo']):
        return {'tipo': 'menor', 'quantidade': n or 3}
    if any(w in p for w in ['maior', 'maiore', 'mais caro', 'mais cara', 'maior valor', 'caro', 'cara', 'máximo', 'maximo']):
        return {'tipo': 'maior', 'quantidade': n or 3}
    if any(w in p for w in ['total', 'soma', 'somatorio', 'somatório', 'quanto gast', 'valor total', 'custo total', 'quanto foi']):
        return {'tipo': 'total', 'quantidade': None}
    return {'tipo': None, 'quantidade': n}


def _busca_sql_ordenada(db, intencao: dict, filtro_tokens: list[str] | None = None) -> list[dict]:
    """Busca SQL ordenada por valor para intenções quantitativas."""
    from sqlalchemy import text as sql_text

    ordem = "ASC" if intencao['tipo'] == 'menor' else "DESC"
    limite = intencao['quantidade'] or 10

    if filtro_tokens:
        condicoes = " OR ".join(
            [f"LOWER(cp.descricao_produtos) LIKE LOWER('%{t}%') OR LOWER(f.razao_social) LIKE LOWER('%{t}%')"
             for t in filtro_tokens[:5]]
        )
        where_extra = f"AND ({condicoes})"
    else:
        where_extra = ""

    query = sql_text(f"""
        SELECT
            cp.numero_nf,
            f.razao_social AS fornecedor,
            cp.data_emissao,
            cp.valor_total,
            cp.descricao_produtos,
            td.categoria
        FROM contas_a_pagar cp
        JOIN fornecedores f ON f.id = cp.fornecedor_id
        LEFT JOIN classificacoes_conta_pagar ccp ON ccp.conta_pagar_id = cp.id
        LEFT JOIN tipos_despesa td ON td.id = ccp.tipo_despesa_id
        WHERE cp.ativo = TRUE {where_extra}
        ORDER BY cp.valor_total {ordem}
        LIMIT {limite}
    """)

    rows = db.execute(query).fetchall()
    if not rows and filtro_tokens:
        # Se o filtro por token não encontrou nada, busca sem filtro de texto
        return _busca_sql_ordenada(db, intencao, filtro_tokens=None)
    return [
        {
            "numero_nf": r[0],
            "fornecedor": r[1],
            "data_emissao": str(r[2]),
            "valor_total": float(r[3]) if r[3] else 0.0,
            "descricao_produtos": r[4] or "",
            "categoria": r[5] or "",
        }
        for r in rows
    ]


def busca_simples(pergunta: str, db) -> dict:
    """
    RAG Simples: extrai palavras da pergunta e faz busca ILIKE no banco.
    Para intenções quantitativas (menor/maior/total), usa SQL ordenado.
    """
    from sqlalchemy import text as sql_text

    intencao = _detectar_intencao(pergunta)

    # Extrai tokens de conteúdo (ignora stopwords e palavras quantitativas)
    stopwords = {"de", "da", "do", "das", "dos", "em", "no", "na", "nos", "nas",
                 "o", "a", "os", "as", "um", "uma", "e", "é", "que", "para",
                 "com", "por", "sobre", "quais", "qual", "quanto", "quantas",
                 "quantos", "me", "mostre", "liste", "busque", "encontre", "há",
                 "quero", "valor", "das", "menores", "maiores", "notas", "nota"}
    tokens = [t.lower() for t in re.findall(r'\b\w{3,}\b', pergunta)
              if t.lower() not in stopwords]

    # Se a intenção for quantitativa, usar SQL ordenado
    if intencao['tipo'] in ('menor', 'maior'):
        notas = _busca_sql_ordenada(db, intencao, filtro_tokens=tokens or None)
        contexto = _formatar_contexto_notas(notas)
        resposta = _gerar_resposta_llm(contexto, pergunta, "RAG Simples (busca por palavras-chave)", notas=notas)
        return {
            "modo": "simples",
            "tokens_buscados": tokens[:8],
            "total_encontrado": len(notas),
            "notas": notas,
            "resposta": resposta,
        }

    if intencao['tipo'] == 'total':
        # Busca todas as notas relevantes e soma
        notas = _busca_sql_ordenada(db, {'tipo': 'maior', 'quantidade': 50}, filtro_tokens=tokens or None)
        contexto = _formatar_contexto_notas(notas)
        resposta = _gerar_resposta_llm(contexto, pergunta, "RAG Simples (busca por palavras-chave)", notas=notas)
        return {
            "modo": "simples",
            "tokens_buscados": tokens[:8],
            "total_encontrado": len(notas),
            "notas": notas[:10],
            "resposta": resposta,
        }

    # Busca padrão por palavras-chave
    if not tokens:
        tokens = re.findall(r'\w+', pergunta.lower())

    condicoes = " OR ".join(
        [f"LOWER(cp.descricao_produtos) LIKE LOWER('%{t}%') OR LOWER(f.razao_social) LIKE LOWER('%{t}%')"
         for t in tokens[:8]]
    )

    query = sql_text(f"""
        SELECT
            cp.numero_nf,
            f.razao_social AS fornecedor,
            cp.data_emissao,
            cp.valor_total,
            cp.descricao_produtos,
            td.categoria
        FROM contas_a_pagar cp
        JOIN fornecedores f ON f.id = cp.fornecedor_id
        LEFT JOIN classificacoes_conta_pagar ccp ON ccp.conta_pagar_id = cp.id
        LEFT JOIN tipos_despesa td ON td.id = ccp.tipo_despesa_id
        WHERE cp.ativo = TRUE AND ({condicoes if condicoes else '1=1'})
        ORDER BY cp.data_emissao DESC
        LIMIT 30
    """)

    rows = db.execute(query).fetchall()
    notas = [
        {
            "numero_nf": r[0],
            "fornecedor": r[1],
            "data_emissao": str(r[2]),
            "valor_total": float(r[3]) if r[3] else 0.0,
            "descricao_produtos": r[4] or "",
            "categoria": r[5] or "",
        }
        for r in rows
    ]

    contexto = _formatar_contexto_notas(notas)
    resposta = _gerar_resposta_llm(contexto, pergunta, "RAG Simples (busca por palavras-chave)", notas=notas)

    return {
        "modo": "simples",
        "tokens_buscados": tokens[:8],
        "total_encontrado": len(notas),
        "notas": notas[:10],
        "resposta": resposta,
    }


# ─── RAG EMBEDDINGS ───────────────────────────────────────────────────────────

def _gerar_embedding_local(texto: str, dim: int = 256) -> list[float]:
    """Gera vetor semântico local (word + trigram hashing) normalizado como fallback."""
    import hashlib
    vec = [0.0] * dim
    clean = re.sub(r'[^\w\s]', ' ', texto.lower())
    palavras = clean.split()
    tokens = list(palavras)
    for p in palavras:
        if len(p) >= 3:
            for i in range(len(p) - 2):
                tokens.append(p[i:i+3])
    for tok in tokens:
        h = int(hashlib.md5(tok.encode('utf-8')).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if (h // dim) % 2 == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(x * x for x in vec))
    if norm > 0:
        vec = [round(x / norm, 6) for x in vec]
    return vec


def _gerar_embedding(texto: str) -> list[float] | None:
    """Gera embedding via API Gemini text-embedding-004, com fallback local."""
    if not texto.strip():
        return None
    if GEMINI_API_KEY:
        try:
            client = _gemini_client()
            resp = client.models.embed_content(
                model="text-embedding-004",
                contents=texto[:2000],
            )
            return resp.embeddings[0].values
        except Exception as e:
            print(f"[RAG] Erro ao gerar embedding Gemini (usando fallback local): {e}")
    return _gerar_embedding_local(texto)


def atualizar_embeddings_pendentes(db, limite: int = 50) -> int:
    """
    Gera e salva embeddings para notas que ainda não possuem.
    Chame periodicamente ou após seed.
    """
    from sqlalchemy import text as sql_text

    # Checar se coluna embedding existe; criar se não existir
    try:
        db.execute(sql_text("SELECT embedding FROM contas_a_pagar LIMIT 1"))
    except Exception:
        try:
            db.execute(sql_text("ALTER TABLE contas_a_pagar ADD COLUMN embedding TEXT"))
            db.commit()
        except Exception as e:
            print(f"[RAG] Erro ao criar coluna embedding: {e}")
            return 0

    rows = db.execute(sql_text(
        "SELECT id, descricao_produtos FROM contas_a_pagar "
        "WHERE (embedding IS NULL OR embedding = '') AND ativo = TRUE "
        f"LIMIT {limite}"
    )).fetchall()

    atualizadas = 0
    for row_id, desc in rows:
        if not desc:
            continue
        emb = _gerar_embedding(desc)
        if emb:
            db.execute(sql_text(
                "UPDATE contas_a_pagar SET embedding = :emb WHERE id = :id"
            ), {"emb": json.dumps(emb), "id": row_id})
            atualizadas += 1

    db.commit()
    return atualizadas


def busca_embeddings(pergunta: str, db, top_k: int = 10) -> dict:
    """
    RAG Semântico: gera embedding da pergunta, calcula similaridade de cosseno.
    Para intenções quantitativas (menor/maior/total), usa SQL ordenado.
    """
    from sqlalchemy import text as sql_text

    intencao = _detectar_intencao(pergunta)

    # Se for intenção quantitativa, SQL direto é mais correto do que vetor
    if intencao['tipo'] in ('menor', 'maior', 'total'):
        stopwords_q = {"de","da","do","das","dos","quero","valor","das","menores","maiores","menor","maior",
                       "notas","nota","fiscais","fiscal","mais","qual","quais","me","mostre","liste","é","o","a","os","as",
                       "barata","barato","cara","caro","total","soma","gasto","gastei","registrado","registrada"}
        tokens = [t.lower() for t in re.findall(r'\b\w{3,}\b', pergunta)
                  if t.lower() not in stopwords_q]
        busca_intencao = intencao if intencao['tipo'] != 'total' else {'tipo': 'maior', 'quantidade': 50}
        notas = _busca_sql_ordenada(db, busca_intencao, filtro_tokens=tokens or None)
        if intencao['tipo'] == 'total':
            notas_exib = notas[:10]
        else:
            notas_exib = notas
        contexto = _formatar_contexto_notas(notas)
        resposta = _gerar_resposta_llm(contexto, pergunta, "RAG Semântico (embeddings + similaridade de cosseno)", notas=notas)
        return {
            "modo": "embeddings",
            "total_com_embedding": len(notas),
            "total_retornado": len(notas_exib),
            "notas": notas_exib,
            "resposta": resposta,
        }

    # Garantir que coluna existe
    try:
        db.execute(sql_text("SELECT embedding FROM contas_a_pagar LIMIT 1"))
    except Exception:
        try:
            db.execute(sql_text("ALTER TABLE contas_a_pagar ADD COLUMN embedding TEXT"))
            db.commit()
        except Exception:
            pass

    # Embedding da pergunta
    emb_pergunta = _gerar_embedding(pergunta)
    if not emb_pergunta:
        # Fallback para busca simples se embedding falhar
        resultado = busca_simples(pergunta, db)
        resultado["modo"] = "embeddings_fallback_simples"
        resultado["aviso"] = "Embedding indisponível — usando busca por palavras-chave como fallback."
        return resultado

    # Buscar todas as notas que têm embedding
    rows = db.execute(sql_text("""
        SELECT
            cp.id,
            cp.numero_nf,
            f.razao_social AS fornecedor,
            cp.data_emissao,
            cp.valor_total,
            cp.descricao_produtos,
            td.categoria,
            cp.embedding
        FROM contas_a_pagar cp
        JOIN fornecedores f ON f.id = cp.fornecedor_id
        LEFT JOIN classificacoes_conta_pagar ccp ON ccp.conta_pagar_id = cp.id
        LEFT JOIN tipos_despesa td ON td.id = ccp.tipo_despesa_id
        WHERE cp.ativo = TRUE AND cp.embedding IS NOT NULL AND cp.embedding != ''
    """)).fetchall()

    if not rows:
        # Sem embeddings ainda — avisar e usar fallback
        resultado = busca_simples(pergunta, db)
        resultado["modo"] = "embeddings_sem_dados"
        resultado["aviso"] = "Nenhum embedding gerado ainda. Acesse /api/rag/gerar-embeddings primeiro."
        return resultado

    # Calcular similaridade de cosseno
    scored = []
    for row in rows:
        try:
            emb_nota = json.loads(row[7])
            sim = _cosine_similarity(emb_pergunta, emb_nota)
            scored.append((sim, row))
        except Exception:
            continue

    scored.sort(key=lambda x: x[0], reverse=True)
    top = scored[:top_k]

    notas = [
        {
            "numero_nf": r[1][1],
            "fornecedor": r[1][2],
            "data_emissao": str(r[1][3]),
            "valor_total": float(r[1][4]) if r[1][4] else 0.0,
            "descricao_produtos": r[1][5] or "",
            "categoria": r[1][6] or "",
            "similaridade": round(r[0], 4),
        }
        for r in top
    ]

    contexto = _formatar_contexto_notas(notas)
    resposta = _gerar_resposta_llm(contexto, pergunta, "RAG Semântico (embeddings + similaridade de cosseno)", notas=notas)

    return {
        "modo": "embeddings",
        "total_com_embedding": len(rows),
        "total_retornado": len(notas),
        "notas": notas,
        "resposta": resposta,
    }
