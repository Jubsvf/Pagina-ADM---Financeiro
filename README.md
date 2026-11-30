# AgroFinanceiro N2 - Sistema de Gestão Financeira & Leitor de Nota Fiscal com IA

Sistema web completo para gestão financeira e processamento inteligente de documentos fiscais em PDF, integrando Inteligência Artificial (Google Gemini) para leitura automática, classificação de despesas, consulta semântica via RAG e rotinas financeiras completas (Contas a Pagar e a Receber).

---

## 📌 Sobre o Projeto

O **AgroFinanceiro** une a administração financeira operacional ao poder da IA generativa. Além de permitir a extração e estruturação automática de dados de faturas/notas fiscais a partir de arquivos PDF, o sistema oferece um painel administrativo completo para controle de fornecedores, clientes, faturados, categorias orçamentárias e lançamentos parcelados. Na **3ª Etapa**, foi implementada a funcionalidade de **Consulta RAG** (Retrieval-Augmented Generation) com dois modos de busca inteligente sobre o banco de dados de notas fiscais.

---

## 👥 Criadores e Autores

- **Júlia Favieira** ([@Jubsvf](https://github.com/Jubsvf))
- **Felipe Martins** ([@felipemartinsgithub](https://github.com/felipemartinsgithub))

---

## 🚀 Principais Módulos e Funcionalidades

### 1. 🤖 Leitor de Nota Fiscal & Extração com IA
- Upload intuitivo com visualização de metadados do PDF (tamanho, formato e validações).
- Integração com **Google Gemini API** (`google-genai`) para reconhecimento de campos cruciais (Número da NF, CNPJ do Fornecedor, Data de Emissão, Valor Total, Itens/Produtos e Vencimentos).
- **Mecanismo de Fallback**: Parsing local estruturado com `pypdf` para contingência.
- **Classificação Automática de Despesas**: A IA deduz inteligentemente o centro/tipo de despesa de acordo com a descrição dos itens faturados.
- Integração em um clique para persistir diretamente em **Contas a Pagar**.

### 2. 👥 Cadastros Gerais (CRUDs Administrativos)
- **Manter Fornecedor**: Cadastro com Razão Social, Nome Fantasia, CNPJ e controle de status (Ativo/Inativo com exclusão lógica).
- **Manter Cliente**: Cadastro corporativo ou pessoa física com CPF/CNPJ e gerenciamento de status.
- **Manter Faturado**: Cadastro de Pessoa Física / Destinatário final com CPF e controle de atividade.
- **Classificação Orçamentária**:
  - **Tipos de Despesa**: Categorias macro (Insumos Agrícolas, Manutenção e Operação, Recursos Humanos, Serviços Operacionais, Infraestrutura, Administrativas, etc.) e subcategorias.
  - **Tipos de Receita**: Categorias de receitas operacionais e agrícolas com vinculação direta.

### 3. 💳 Gestão Financeira
- **Contas a Pagar**:
  - Vínculo com Fornecedor, Faturado, Documento/NF, Data de Emissão, Valor Total e Detalhamento de Itens.
  - Rateio e classificação de despesas por percentual/valor.
  - Parcelamento com identificador único de parcela, datas de vencimento customizadas e status (Pendente/Pago/Cancelado).
  - Validação estrita da integridade financeira (soma das parcelas vs valor total).
- **Contas a Receber**:
  - Vínculo com Cliente, Faturado, Documento, Emissão e Valor Total.
  - Rateio de receitas operacionais.
  - Gestão de parcelas a receber com vencimentos e status.

### 4. 🧠 Consulta com RAG — Agente Inteligente (3ª Etapa)
Acesse em: `/rag`

Dois modos de busca inteligente sobre as **200+ notas fiscais** no banco de dados:

#### RAG Simples (Busca por Palavras-chave)
- Extrai tokens relevantes da pergunta e faz busca `SQL ILIKE` no banco.
- Detecta intenções quantitativas e ordena o resultado via SQL direto.
- Rápido e funciona sem custo de API.

#### RAG Semântico (Busca por Embeddings)
- Gera vetor semântico da pergunta via `text-embedding-004` (Gemini API).
- Calcula similaridade de cosseno com os embeddings das notas armazenados no banco.
- **Fallback local**: se a API não estiver disponível, usa hashing de trigramas para manter o serviço.

#### Padrões de intenção detectados automaticamente:
| Tipo de pergunta | Exemplo |
|---|---|
| Menores valores | "as 3 menores notas fiscais" |
| Maiores valores | "as 5 maiores notas fiscais" |
| Total / Soma | "total gasto com fertilizantes" |
| Contagem | "quantas notas foram emitidas em 2025" |
| Por período | "notas de frete em janeiro de 2025" |
| Por produto/fornecedor | "notas de diesel e lubrificantes" |

#### Endpoints RAG
| Método | Rota | Descrição |
|---|---|---|
| `POST` | `/api/rag/simples` | Busca por palavras-chave + resposta do agente |
| `POST` | `/api/rag/embeddings` | Busca semântica por similaridade de cosseno |
| `POST` | `/api/rag/gerar-embeddings` | Gera embeddings para notas pendentes (batch 50) |

**Corpo das requisições de busca:**
```json
{ "pergunta": "Qual o total gasto com fertilizantes em 2025?" }
```

### 5. 📖 Documentação da API
- Documentação interativa **Swagger / OpenAPI** disponível via **Flasgger** na rota `/apidocs`.

---

## 🛠️ Tecnologias Utilizadas

- **Backend**: Python 3.11+, Flask, Flask-CORS, Flasgger
- **Banco de Dados**: SQLAlchemy ORM (PostgreSQL em produção via Neon.tech, SQLite em desenvolvimento local)
- **Driver de Conexão**: `psycopg` (v3) e `psycopg2-binary`
- **Inteligência Artificial**: Google Gemini API (`google-genai`), `pypdf`, embeddings `text-embedding-004`
- **RAG**: Busca por similaridade de cosseno com fallback local por hashing de trigramas
- **Frontend**: HTML5 Semântico, CSS3 Moderno, JavaScript Vanilla
- **Deploy**: Configurado para **Railway** / **Render** com banco **Neon PostgreSQL** (serverless)

---

## ⚙️ Como Executar Localmente

### 1. Clonar o repositório
```bash
git clone https://github.com/Jubsvf/Pagina-ADM---Financeiro.git
cd Pagina-ADM---Financeiro
```

### 2. Criar e ativar o ambiente virtual (opcional, recomendado)
```bash
# Windows
python -m venv venv
.\venv\Scripts\activate

# Linux/Mac
python3 -m venv venv
source venv/bin/activate
```

### 3. Instalar dependências
```bash
pip install -r requirements.txt
```

### 4. Configurar variáveis de ambiente
Crie um arquivo `.env` na raiz do projeto (baseando-se no `.env.example`):
```env
GEMINI_API_KEY=sua_chave_do_google_gemini_aqui
DATABASE_URL=postgresql://usuario:senha@host/banco?sslmode=require
SECRET_KEY=sua_chave_secreta
```

> **Dica:** Para obter uma chave Gemini gratuita, acesse https://aistudio.google.com/apikey

### 5. Inicializar o banco e popular dados de exemplo
```bash
# Criar tabelas e aplicar migrações
python init_db.py

# Popular com 200 notas fiscais de exemplo (3ª Etapa)
python seed_200.py
```

### 6. Iniciar o servidor
```bash
python app.py
```

O sistema ficará disponível em: 👉 **http://127.0.0.1:5000**

---

## 🔑 Credenciais Padrão de Acesso

- **URL de Login**: [http://127.0.0.1:5000/login](http://127.0.0.1:5000/login)
- **Usuário**: `admin`
- **Senha**: `fintrack2025`

---

## ☁️ Deploy (Railway / Render)

O projeto está configurado para deploy no **Railway** ou **Render** com banco de dados **Neon PostgreSQL** (serverless, gratuito):

1. Crie um banco gratuito em [Neon.tech](https://neon.tech) e copie a connection string.
2. Conecte este repositório no [Railway.app](https://railway.app) ou [Render.com](https://render.com).
3. O comando de inicialização é: `gunicorn --bind 0.0.0.0:$PORT server:app` (no Render, `gunicorn --chdir . server:app`).
4. Configure as variáveis de ambiente no painel:
   - `DATABASE_URL` — Connection string do Neon PostgreSQL
   - `GEMINI_API_KEY` — Chave da API do Google Gemini (opcional; há fallback local)
   - `SECRET_KEY` — Chave secreta para sessões Flask

---

## 📁 Rotas Principais

| Rota | Descrição |
| :--- | :--- |
| `/login` | Tela de autenticação |
| `/` ou `/dashboard` | Painel inicial e métricas |
| `/extracao` | Leitor de Nota Fiscal com IA |
| `/fornecedores` | Cadastro e gestão de Fornecedores |
| `/clientes` | Cadastro e gestão de Clientes |
| `/faturados` | Cadastro e gestão de Faturados |
| `/tipos-despesa` | Categorias e subcategorias de despesa |
| `/tipos-receita` | Categorias de receitas |
| `/contas-pagar` | Movimentação e parcelamento de Contas a Pagar |
| `/contas-receber` | Movimentação e parcelamento de Contas a Receber |
| `/rag` | **Consulta RAG — Agente Inteligente (3ª Etapa)** |
| `/apidocs` | Documentação interativa Swagger/OpenAPI |

