from fractions import Fraction

import pytest

from database.conexao import conectar
from services.notas_ita_service import comparar_cortes, formatar_nota, resumir_edicao
from services.redacoes_service import TEMAS
from tests.test_notas import app_de_teste, concluir


PROPOSTA_2025 = "engenharia-sustentabilidade-ita-2025"


@pytest.mark.parametrize(("ano", "redacao", "aviso"), [
    (2025, 0, "A redação exige nota superior a zero."),
    (2025, 3, None),
    (2026, 3, "A redação ficou abaixo de 4,0000."),
    (2026, 4, None),
])
def test_media_respeita_minimo_da_redacao_por_edicao(ano, redacao, aviso):
    primeira = {"nota": Fraction(8), "tentativa": {"avaliacao": {"disciplinas_abaixo": []}}}
    disciplinas = [{"nome": nome, "nota": Fraction(8)} for nome in ("Matemática", "Física", "Química")]
    objetiva = {"nota": Fraction(8), "tentativa": {"acertos": 12}}
    resultado = resumir_edicao(ano, primeira, disciplinas, objetiva, {"nota": Fraction(redacao)})
    assert resultado["concluidas"] == 6
    assert resultado["portugues"] == formatar_nota(Fraction(8 + redacao, 2))
    assert resultado["media"] == formatar_nota(Fraction(72 + redacao, 10))
    assert resultado["avisos"] == ([aviso] if aviso else [])


def test_nota_do_ita_usa_quatro_casas_e_compara_cortes_no_limite():
    nota = Fraction(36 * 10, 36)
    assert formatar_nota(nota) == "10,0000"
    nota = Fraction(2 * 10, 3)
    assert formatar_nota(nota) == "6,6666"
    cortes = comparar_cortes(nota, ("6,6667", "6,6666"), True)
    assert [corte["atingiu"] for corte in cortes] == [False, True]


def test_notas_consolida_mesma_edicao_apos_correcoes(app_de_teste, dados_discursivos):
    usuario, outro = dados_discursivos["usuarios"]
    titulo = TEMAS[PROPOSTA_2025]["titulo"]
    with app_de_teste.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        try:
            caderno = cliente.get(f"/redacoes/tema/{PROPOSTA_2025}")
            assert caderno.status_code == 200
            assert titulo in caderno.get_data(as_text=True)
            assert "portugues_2025_2f.pdf#page=16" in caderno.get_data(as_text=True)
            concluir(cliente, 3, {"Matemática": 9, "Física": 9, "Química": 9, "Inglês": 5})
            concluir(cliente, 4, {"Linguagens": 12})
            with conectar() as conexao:
                for dono, ano, disciplina, nota, situacao in (
                    (usuario, 2025, "Matemática", 80, "corrigida"),
                    (usuario, 2025, "Química", 90, "corrigida"),
                    (usuario, 2025, "Física", None, "finalizada"),
                    (usuario, 2026, "Física", 100, "corrigida"),
                    (outro, 2025, "Física", 100, "corrigida"),
                ):
                    conexao.execute("""
                        INSERT INTO tentativas_provas_discursivas
                            (usuario_id, instituicao, ano, fase, disciplina, status, nota_total, nota_maxima, data_finalizacao)
                        VALUES (%s, 'ITA', %s, 'Segunda Fase', %s, %s, %s, 100, CURRENT_TIMESTAMP)
                    """, (dono, ano, disciplina, situacao, nota))
                for tema in ("Tema autoral", titulo):
                    conexao.execute("""
                        INSERT INTO redacoes (usuario_id, instituicao, ano, tema, texto, nota)
                        VALUES (%s, 'ITA', 2025, %s, 'Texto de teste', %s)
                    """, (usuario, tema, 100 if tema != titulo else 80))
            resposta = cliente.get("/notas")
            assert resposta.status_code == 200
            html = resposta.get_data(as_text=True)
            assert "5 de 6 etapas com nota" in html
            assert "Aguardando correção" in html
            assert "notas-ita-media-valor" not in html

            with conectar() as conexao:
                conexao.execute("""
                    UPDATE tentativas_provas_discursivas SET status = 'corrigida', nota_total = 70
                    WHERE usuario_id = %s AND ano = 2025 AND disciplina = 'Física'
                """, (usuario,))
                conexao.execute("""
                    INSERT INTO redacoes (usuario_id, instituicao, ano, tema, texto, criado_em)
                    VALUES (%s, 'ITA', 2025, %s, 'Reenvio pendente', CURRENT_TIMESTAMP + INTERVAL '1 minute')
                """, (usuario, titulo))
            html = cliente.get("/notas").get_data(as_text=True)
            assert "6 de 6 etapas com nota" in html
            assert 'class="notas-ita-media-valor">7,9000</strong>' in html
            assert "1 de 6 etapas com nota" in html
            assert "Corte para avançar à 2ª fase" in html
            assert "7,2955" in html and "6,2966" in html
            assert "6,3888" in html and "Atingiu o corte" in html
            with cliente.session_transaction() as sessao:
                sessao["usuario_id"] = outro
            assert "7,9000" not in cliente.get("/notas").get_data(as_text=True)
        finally:
            with conectar() as conexao:
                for tabela in ("respostas_provas", "resultados_provas", "redacoes", "tentativas_provas_discursivas"):
                    conexao.execute(f"DELETE FROM {tabela} WHERE usuario_id IN (%s, %s)", (usuario, outro))
