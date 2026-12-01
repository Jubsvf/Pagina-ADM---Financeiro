import datetime
import json
from tests.base import BaseTestCase
from models import Fornecedor, Faturado, TipoDespesa, ContaPagar, ClassificacaoContaPagar
import rag


class TestRagConsultas(BaseTestCase):
    """Testes para garantir consistência e precisão entre RAG Simples e RAG Semântico."""

    def setUp(self):
        super().setUp()
        self.seed_initial_data()
        db = self.get_db()
        try:
            forn_fert = Fornecedor(
                razao_social="Fertilagro Distribuidora S.A.",
                nome_fantasia="FertiAgro",
                cnpj="23.456.789/0001-02",
                ativo=True,
            )
            forn_comb = Fornecedor(
                razao_social="Combustíveis Triângulo S.A.",
                nome_fantasia="Triângulo Diesel",
                cnpj="67.890.123/0001-06",
                ativo=True,
            )
            forn_lub = Fornecedor(
                razao_social="Lubrificantes Central S.A.",
                nome_fantasia="LubriCentral",
                cnpj="45.678.901/0001-04",
                ativo=True,
            )
            forn_seg = Fornecedor(
                razao_social="Seguros Rurais do Brasil S.A.",
                nome_fantasia="SeguroRural",
                cnpj="90.123.456/0001-09",
                ativo=True,
            )
            db.add_all([forn_fert, forn_comb, forn_lub, forn_seg])
            db.flush()

            fat = db.query(Faturado).first()
            td_insumos = TipoDespesa(categoria="INSUMOS AGRÍCOLAS", descricao="Fertilizantes e Sementes", ativo=True)
            td_manut = TipoDespesa(categoria="MANUTENÇÃO E OPERAÇÃO", descricao="Combustíveis e Lubrificantes", ativo=True)
            td_seg = TipoDespesa(categoria="SEGUROS E PROTEÇÃO", descricao="Seguro Agrícola", ativo=True)
            db.add_all([td_insumos, td_manut, td_seg])
            db.flush()

            notas = [
                (forn_fert, td_insumos, "NF-101", datetime.date(2024, 5, 10), 10000.00, "FERTILIZANTE NPK 05-20-20, ADUBO FOLIAR"),
                (forn_fert, td_insumos, "NF-102", datetime.date(2025, 3, 15), 15000.00, "FERTILIZANTE UREIA GRANULADA"),
                (forn_fert, td_insumos, "NF-103", datetime.date(2024, 8, 20), 8000.00, "SEMENTE DE SOJA M8372 IPRO"),
                (forn_fert, td_insumos, "NF-104", datetime.date(2025, 8, 20), 9000.00, "SEMENTE DE SOJA M8372 IPRO"),
                (forn_comb, td_manut,   "NF-201", datetime.date(2025, 1, 10), 5000.00, "ÓLEO DIESEL S-10, LUBRIFICANTE SHELL"),
                (forn_lub,  td_manut,   "NF-202", datetime.date(2025, 2, 12), 2500.00, "GRAXA LITHIUM COMPLEX, ÓLEO HIDRÁULICO"),
                (forn_seg,  td_seg,     "NF-301", datetime.date(2025, 4, 1),  20000.00, "SEGURO AGRÍCOLA SUBVENCIONADO SOJA, APÓLICE 2025/2026"),
            ]
            for forn, td, num, dt, val, desc in notas:
                cp = ContaPagar(
                    fornecedor_id=forn.id,
                    faturado_id=fat.id,
                    numero_nf=num,
                    data_emissao=dt,
                    descricao_produtos=desc,
                    valor_total=val,
                    quantidade_parcelas=1,
                    ativo=True,
                )
                db.add(cp)
                db.flush()
                db.add(ClassificacaoContaPagar(conta_pagar_id=cp.id, tipo_despesa_id=td.id, percentual=100.0, valor=val))
            db.commit()
        finally:
            db.close()

        self._orig_key = rag.os.environ.get("GEMINI_API_KEY")
        rag.os.environ["GEMINI_API_KEY"] = ""

    def tearDown(self):
        if self._orig_key is None:
            rag.os.environ.pop("GEMINI_API_KEY", None)
        else:
            rag.os.environ["GEMINI_API_KEY"] = self._orig_key
        super().tearDown()

    def test_consistencia_total_fertilizantes(self):
        """Busca simples e semântica devem retornar exatamente as mesmas 2 notas de fertilizantes (R$ 25.000,00)."""
        db = self.get_db()
        try:
            rag.atualizar_embeddings_pendentes(db, limite=50)
            r1 = rag.busca_simples("Total gasto com fertilizantes", db)
            r2 = rag.busca_embeddings("Total gasto com fertilizantes", db)

            self.assertEqual(r1["total_encontrado"], 2)
            self.assertEqual(r2["total_encontrado"], 2)
            self.assertIn("25,000.00", r1["resposta"])
            self.assertIn("25,000.00", r2["resposta"])
            self.assertEqual({n["numero_nf"] for n in r1["notas"]}, {"NF-101", "NF-102"})
            self.assertEqual({n["numero_nf"] for n in r2["notas"]}, {"NF-101", "NF-102"})
        finally:
            db.close()

    def test_consistencia_periodo_e_contagem(self):
        """Consultas por ano e contagem devem filtrar por data_emissao em ambos os modos."""
        db = self.get_db()
        try:
            r1 = rag.busca_simples("Quantas notas foram emitidas em 2025", db)
            r2 = rag.busca_embeddings("Quantas notas foram emitidas em 2025", db)
            self.assertEqual(r1["total_encontrado"], 5)
            self.assertEqual(r2["total_encontrado"], 5)

            s1 = rag.busca_simples("Sementes de soja compradas em 2024", db)
            s2 = rag.busca_embeddings("Sementes de soja compradas em 2024", db)
            self.assertEqual(s1["total_encontrado"], 1)
            self.assertEqual(s2["total_encontrado"], 1)
            self.assertEqual(s1["notas"][0]["numero_nf"], "NF-103")
            self.assertEqual(s2["notas"][0]["numero_nf"], "NF-103")
        finally:
            db.close()

    def test_consistencia_diesel_lubrificantes_e_seguros(self):
        """Consultas com 'e' e sem acento/plural devem bater nos dois modos."""
        db = self.get_db()
        try:
            d1 = rag.busca_simples("Notas de diesel e lubrificantes", db)
            d2 = rag.busca_embeddings("Notas de diesel e lubrificantes", db)
            self.assertEqual(d1["total_encontrado"], 2)
            self.assertEqual(d2["total_encontrado"], 2)

            g1 = rag.busca_simples("Notas de seguros agrícolas", db)
            g2 = rag.busca_embeddings("Notas de seguros agrícolas", db)
            self.assertEqual(g1["total_encontrado"], 1)
            self.assertEqual(g2["total_encontrado"], 1)
            self.assertEqual(g1["notas"][0]["numero_nf"], "NF-301")
            self.assertEqual(g2["notas"][0]["numero_nf"], "NF-301")
        finally:
            db.close()

