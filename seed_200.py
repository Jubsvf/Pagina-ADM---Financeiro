"""
seed_200.py — Popula o banco com 200 notas fiscais realistas para fins acadêmicos.
Cria fornecedores, clientes, faturados, tipos de despesa/receita e contas a pagar.
"""
import os, sys, random, datetime
sys.path.insert(0, os.path.dirname(__file__))
os.chdir(os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv(override=True)

from database import SessionLocal, engine, Base
import models  # noqa
Base.metadata.create_all(bind=engine)

from models import (
    Fornecedor, Cliente, Faturado, TipoDespesa, TipoReceita,
    ContaPagar, ParcelaPagar, ClassificacaoContaPagar,
    ContaReceber, ParcelaReceber, ClassificacaoContaReceber
)

db = SessionLocal()

# ─── DADOS MESTRES ────────────────────────────────────────────────────────────

FORNECEDORES = [
    ("Agro Sementes Brasil Ltda",     "Sementes do Oeste",     "12.345.678/0001-01"),
    ("Fertilagro Distribuidora S.A.", "FertiAgro",             "23.456.789/0001-02"),
    ("Defensivos Verde Campo Ltda",   "Verde Campo",           "34.567.890/0001-03"),
    ("Lubrificantes Central S.A.",    "LubriCentral",          "45.678.901/0001-04"),
    ("Peças & Máquinas Agrícolas",    "PMA",                   "56.789.012/0001-05"),
    ("Combustíveis Triângulo S.A.",   "Triângulo Diesel",      "67.890.123/0001-06"),
    ("Energia Solar do Cerrado Ltda", "EnergiaCerrado",        "78.901.234/0001-07"),
    ("Frete & Logística Agro Ltda",   "FretAgro",              "89.012.345/0001-08"),
    ("Seguros Rurais do Brasil S.A.", "SeguroRural",           "90.123.456/0001-09"),
    ("Consultoria Contábil Agro Ltda","ContáAgro",             "01.234.567/0001-10"),
    ("Calcário Minas Gerais S.A.",    "CalMinas",              "11.223.344/0001-11"),
    ("Herbicidas do Sul Ltda",        "HerbiSul",              "22.334.455/0001-12"),
    ("Manutenção Mecânica Rural Ltda","MecRural",              "33.445.566/0001-13"),
    ("Armazenagem e Secagem Ltda",    "AgroStore",             "44.556.677/0001-14"),
    ("Pulverização Aérea Brasil S.A.","AeroPulv",              "55.667.788/0001-15"),
    ("Material de Construção Rural",  "ConstruRural",          "66.778.899/0001-16"),
    ("Pneus e Rodas Agrícolas Ltda",  "AgriPneus",             "77.889.900/0001-17"),
    ("Software Agro Gestão S.A.",     "AgroSoft",              "88.990.011/0001-18"),
    ("Inoculantes Biotec Ltda",       "BioTec",                "99.001.122/0001-19"),
    ("Correias e Filtros Sul Ltda",   "CorreiaSul",            "10.102.233/0001-20"),
]

CLIENTES = [
    ("Cooperativa Agropecuária Sul",  "CoopSul",   "11.111.111/0001-01"),
    ("Fazenda São João S.A.",         "FazSJ",     "22.222.222/0001-02"),
    ("Grãos do Cerrado Ltda",        "GrãosCerrado","33.333.333/0001-03"),
    ("Exportadora Agro Brasil S.A.", "ExportAgro", "44.444.444/0001-04"),
    ("Frigorífico Vale Verde Ltda",  "FrigoVerde", "55.555.555/0001-05"),
]

FATURADOS = [
    ("João Carlos Menezes",   "111.222.333-01"),
    ("Maria Aparecida Silva", "222.333.444-02"),
    ("Pedro Henrique Costa",  "333.444.555-03"),
    ("Ana Paula Ferreira",    "444.555.666-04"),
]

TIPOS_DESPESA = [
    ("INSUMOS AGRÍCOLAS",        "Sementes, Fertilizantes, Defensivos"),
    ("MANUTENÇÃO E OPERAÇÃO",    "Combustíveis, Peças, Lubrificantes"),
    ("RECURSOS HUMANOS",         "Mão de Obra, Diárias, Encargos"),
    ("SERVIÇOS OPERACIONAIS",    "Frete, Colheita, Armazenagem"),
    ("INFRAESTRUTURA E UTILIDADES","Energia, Construção, Cercas"),
    ("ADMINISTRATIVAS",          "Contabilidade, Software, Telefone"),
    ("SEGUROS E PROTEÇÃO",       "Seguro Agrícola, Apólice"),
    ("IMPOSTOS E TAXAS",         "ITR, IPTU, DARF"),
    ("INVESTIMENTOS",            "Máquinas, Tratores, Implementos"),
]

TIPOS_RECEITA = [
    ("VENDA DE GRÃOS",     "Soja, Milho, Trigo"),
    ("VENDA DE SERVIÇOS",  "Frete, Armazenagem"),
    ("OUTRAS RECEITAS",    "Aluguel, Juros"),
]

NOTAS_TEMPLATE = [
    # (descricao_produtos, categoria_idx, fornecedor_idx, valor_min, valor_max)
    ("SEMENTE DE SOJA VARIEDADE M8372 IPRO, SEMENTE DE MILHO P3862H",       0, 0,  8000, 45000),
    ("FERTILIZANTE NPK 05-20-20, ADUBO FOLIAR NITROGÊNIO LÍQUIDO",          0, 1,  5000, 30000),
    ("HERBICIDA GLIFOSATO 480 SL, FUNGICIDA AZOXISTROBINA, INSETICIDA",      0, 2,  3000, 20000),
    ("CALCÁRIO DOLOMÍTICO FILLER, GESSO AGRÍCOLA 50KG",                      0, 10,  2000, 15000),
    ("INOCULANTE LIQUIDO BRADYRHIZOBIUM, COBALTO E MOLIBDÊNIO",              0, 18, 1000,  8000),
    ("ÓLEO DIESEL S-10, LUBRIFICANTE SHELL RIMULA R4 20W50",                 1,  5, 4000, 25000),
    ("GRAXA LITHIUM COMPLEX, ÓLEO HIDRÁULICO TELLUS 68",                     1,  3, 1500, 10000),
    ("PEÇA ROLO DESTORROADOR, DISCO DE CORTE PLANTADEIRA",                   1,  4, 2000, 18000),
    ("FILTRO DE AR, FILTRO DE COMBUSTÍVEL, CORREIA DENTADA",                 1, 19, 1000,  8000),
    ("PNEU AGRÍCOLA 18.4-30, PNEU TRATOR 12.4-28",                          1, 16, 3000, 22000),
    ("SERVIÇO DE MANUTENÇÃO TRATOR JOHN DEERE 6110J",                        1, 12, 2500, 15000),
    ("FRETE TRANSPORTE SOJA SAFRA 2025/2026, TRANSBORDO",                    3,  7, 5000, 35000),
    ("SERVIÇO DE COLHEITA MECANIZADA SOJA, DESLOCAMENTO",                    3,  7, 8000, 50000),
    ("SECAGEM E ARMAZENAGEM GRÃOS MILHO, TAXA RECEPÇÃO",                     3, 13, 3000, 20000),
    ("PULVERIZAÇÃO AÉREA HERBICIDA, APLICAÇÃO FUNGICIDA",                    3, 14, 4000, 28000),
    ("ENERGIA ELÉTRICA RURAL, TARIFA IRRIGAÇÃO PIVÔ CENTRAL",                4,  6, 1500, 12000),
    ("MATERIAL DE CONSTRUÇÃO, CIMENTO CP-II, TIJOLO CERÂMICO, AREIA",        4, 15, 2000, 20000),
    ("ARAME FARPADO GALVANIZADO, MOURÃO DE EUCALIPTO, CERCA ELÉTRICA",       4, 15, 1000,  8000),
    ("HONORÁRIOS CONTÁBEIS MENSAIS, ASSESSORIA FISCAL",                      5,  9, 1500,  6000),
    ("LICENÇA SOFTWARE GESTÃO AGRÍCOLA, SUPORTE TÉCNICO ANUAL",              5, 17, 1200,  5000),
    ("SEGURO AGRÍCOLA SUBVENCIONADO SOJA, APÓLICE 2025/2026",                6,  8,10000, 60000),
    ("SEGURO DE MÁQUINAS E IMPLEMENTOS, TRATOR JOHN DEERE",                  6,  8, 3000, 15000),
    ("ITR IMPOSTO TERRITORIAL RURAL, GUIA INCRA",                            7,  9,  500,  5000),
    ("DARF IRPJ ESTIMATIVA MENSAL, PIS/COFINS",                              7,  9,  800,  8000),
    ("AQUISIÇÃO IMPLEMENTO GRADE ARADORA BALDAN, ENTREGA E MONTAGEM",        8,  4,15000, 80000),
]

def gerar_cnpj_fake(i):
    return f"{i:02d}.{i*3:03d}.{i*7:03d}/0001-{i:02d}"

def gerar_data(ano_min=2023, ano_max=2026):
    ano  = random.randint(ano_min, ano_max)
    mes  = random.randint(1, 12)
    dia  = random.randint(1, 28)
    return datetime.date(ano, mes, dia)

# ─── INSERIR MESTRES ──────────────────────────────────────────────────────────

def get_or_create(db, model, filter_field, filter_val, **kwargs):
    obj = db.query(model).filter(getattr(model, filter_field) == filter_val).first()
    if not obj:
        obj = model(**{filter_field: filter_val}, **kwargs)
        db.add(obj)
        db.flush()
    return obj

print("Inserindo fornecedores...")
forns = []
for razao, fantasia, cnpj in FORNECEDORES:
    f = get_or_create(db, Fornecedor, "cnpj", cnpj, razao_social=razao, nome_fantasia=fantasia)
    forns.append(f)

print("Inserindo clientes...")
clis = []
for razao, fantasia, cpf_cnpj in CLIENTES:
    c = get_or_create(db, Cliente, "cpf_cnpj", cpf_cnpj, razao_social=razao, nome_fantasia=fantasia)
    clis.append(c)

print("Inserindo faturados...")
fats = []
for nome, cpf in FATURADOS:
    f = get_or_create(db, Faturado, "cpf", cpf, nome_completo=nome)
    fats.append(f)

print("Inserindo tipos de despesa...")
tipos_d = []
for cat, desc in TIPOS_DESPESA:
    t = get_or_create(db, TipoDespesa, "descricao", desc, categoria=cat)
    tipos_d.append(t)

print("Inserindo tipos de receita...")
tipos_r = []
for desc, obs in TIPOS_RECEITA:
    t = get_or_create(db, TipoReceita, "descricao", desc)
    tipos_r.append(t)

db.commit()

# ─── INSERIR 200 CONTAS A PAGAR ───────────────────────────────────────────────

print("Inserindo 200 notas fiscais (contas a pagar)...")

nf_usadas = set()
# Checar NFs já existentes
existentes = {r[0] for r in db.query(ContaPagar.numero_nf).all()}
nf_usadas.update(existentes)
inseridas = 0

for i in range(1, 300):  # loop maior para garantir 200 únicas
    if inseridas >= 200:
        break

    tmpl = NOTAS_TEMPLATE[i % len(NOTAS_TEMPLATE)]
    desc, cat_idx, forn_idx, vmin, vmax = tmpl

    # Número NF único
    nf_num = str(random.randint(100000, 999999))
    if nf_num in nf_usadas:
        nf_num = f"{nf_num}-{i}"
    nf_usadas.add(nf_num)

    dt_emissao = gerar_data()
    valor = round(random.uniform(vmin, vmax), 2)
    parcelas_qtd = random.choice([1, 1, 1, 2, 3])

    forn = forns[forn_idx % len(forns)]
    fat  = random.choice(fats)
    tipo_d = tipos_d[cat_idx % len(tipos_d)]

    conta = ContaPagar(
        fornecedor_id=forn.id,
        faturado_id=fat.id,
        numero_nf=nf_num,
        data_emissao=dt_emissao,
        descricao_produtos=desc,
        valor_total=valor,
        quantidade_parcelas=parcelas_qtd,
    )
    db.add(conta)
    db.flush()

    # Parcelas
    valor_parc = round(valor / parcelas_qtd, 2)
    for p in range(1, parcelas_qtd + 1):
        dt_venc = dt_emissao + datetime.timedelta(days=30 * p)
        identificacao = f"PARC-{conta.id}-{p}-{nf_num}"
        parc = ParcelaPagar(
            conta_pagar_id=conta.id,
            numero_parcela=p,
            identificacao=identificacao,
            data_vencimento=dt_venc,
            valor=valor_parc,
            status=random.choice(["PENDENTE", "PENDENTE", "PAGO", "VENCIDO"]),
        )
        db.add(parc)

    # Classificação
    classif = ClassificacaoContaPagar(
        conta_pagar_id=conta.id,
        tipo_despesa_id=tipo_d.id,
        percentual=100.0,
        valor=valor,
    )
    db.add(classif)
    inseridas += 1

db.commit()
print(f"[OK] {inseridas} contas a pagar inseridas!")

# ─── INSERIR 30 CONTAS A RECEBER ──────────────────────────────────────────────

print("Inserindo 30 contas a receber...")
docs_usados = set()
for i in range(30):
    num_doc = f"REC-{random.randint(10000, 99999)}"
    while num_doc in docs_usados:
        num_doc = f"REC-{random.randint(10000, 99999)}"
    docs_usados.add(num_doc)

    cli = random.choice(clis)
    fat = random.choice(fats)
    tipo_r = random.choice(tipos_r)
    dt_emissao = gerar_data()
    valor = round(random.uniform(5000, 100000), 2)

    receita = ContaReceber(
        cliente_id=cli.id,
        faturado_id=fat.id,
        numero_documento=num_doc,
        data_emissao=dt_emissao,
        descricao=f"VENDA DE GRÃOS - {random.choice(['SOJA', 'MILHO', 'TRIGO'])} - SAFRA {random.choice([2024, 2025, 2026])}",
        valor_total=valor,
        quantidade_parcelas=1,
    )
    db.add(receita)
    db.flush()

    parc = ParcelaReceber(
        conta_receber_id=receita.id,
        numero_parcela=1,
        identificacao=f"PARC-REC-{receita.id}-1",
        data_vencimento=dt_emissao + datetime.timedelta(days=30),
        valor=valor,
        status=random.choice(["PENDENTE", "RECEBIDO"]),
    )
    db.add(parc)

    classif = ClassificacaoContaReceber(
        conta_receber_id=receita.id,
        tipo_receita_id=tipo_r.id,
        percentual=100.0,
        valor=valor,
    )
    db.add(classif)

db.commit()

# ─── RESUMO ───────────────────────────────────────────────────────────────────

total_cp = db.query(ContaPagar).count()
total_cr = db.query(ContaReceber).count()
print(f"\n=== SEED CONCLUIDO ===")
print(f"Contas a Pagar : {total_cp}")
print(f"Contas a Receber: {total_cr}")
print(f"Fornecedores   : {db.query(Fornecedor).count()}")
print(f"Clientes       : {db.query(Cliente).count()}")
print(f"Faturados      : {db.query(Faturado).count()}")
db.close()
