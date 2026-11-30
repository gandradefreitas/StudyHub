from collections import Counter
from pathlib import Path
from uuid import uuid4

import pytest

from controllers.prova_discursiva_controller import carregar_prova_ita_segunda_fase
from database.conexao import conectar
from services import correcao_por_resposta_final
from services.notas_service import avaliar_ita
from services.provas_service import obter_prova
from services.redacoes_service import TEMAS
from tests.test_notas import app_de_teste, concluir


TEMA = "responsabilidade-engenharia-ita-2024"
STATIC = Path(__file__).resolve().parents[1] / "static"


def figura_disponivel(caminho):
    return caminho.startswith("https://res.cloudinary.com/") or (STATIC / caminho).is_file()



def test_gabarito_oficial_ita_2024():
    prova = obter_prova(19)
    assert prova.creditos_por_area == {"Física": 1}
    assert prova.questoes_anuladas == (10,)
    assert prova.total_questoes == len(prova.questoes) == 59
    assert [q.numero for q in prova.questoes] == [n for n in range(1, 61) if n != 10]
    assert Counter(q.area for q in prova.questoes) == {
        "Física": 11, "Português": 12, "Inglês": 12, "Matemática": 12, "Química": 12,
    }
    assert "".join("ABCDE"[q.resposta] for q in prova.questoes) == (
        "DDCBBBEAECC" "EDDBBBDCDDDC" "BADCEDECDCAB" "BEABDCEDCDAC" "CCEEDAABCBDB"
    )
    assert all(q.enunciado and len(q.alternativas) == 5 and all(q.alternativas) for q in prova.questoes)
    assert all(figura_disponivel(q.imagem) for q in prova.questoes if q.imagem)


@pytest.mark.parametrize("disciplina", ["matematica", "fisica", "quimica"])
def test_discursivas_ita_2024_corrigem_gabarito_localmente(monkeypatch, disciplina):
    prova = carregar_prova_ita_segunda_fase(disciplina, ano=2024)
    assert [q.numero for q in prova.questoes] == list(range(1, 11))
    assert all(sum(i.valor for i in q.itens) == pytest.approx(10) for q in prova.questoes)
    assert all(figura_disponivel(q.imagem) for q in prova.questoes if q.imagem)
    assert all(q.enunciado and all(i.resposta_esperada and i.resolucao_referencia for i in q.itens) for q in prova.questoes)

    def sem_chamada_externa(_):
        pytest.fail("Gabarito idêntico e respostas em branco devem ser verificados localmente.")

    monkeypatch.setattr(correcao_por_resposta_final, "gerar_correcao", sem_chamada_externa)
    respostas = {(q.numero, i.letra): i.resposta_esperada for q in prova.questoes for i in q.itens}
    pacote = correcao_por_resposta_final.corrigir_tentativa_resposta_final(1, respostas, disciplina, ano=2024)
    assert pacote["status"] == "corrigida"
    assert pacote["nota"] == pytest.approx(100)


def test_portugues_classifica_e_ingles_exige_minimo_ita_2024():
    acertos = {"Matemática": 5, "Física": 7, "Química": 6, "Português": 6, "Inglês": 5}
    avaliacao = avaliar_ita(acertos, 2024)
    assert avaliacao["nota"] == 5
    assert not avaliacao["eliminado"]
    assert avaliar_ita({**acertos, "Português": 4}, 2024)["disciplinas_abaixo"] == ["Português"]
    assert avaliar_ita({**acertos, "Inglês": 4}, 2024)["disciplinas_abaixo"] == ["Inglês"]
    assert avaliar_ita({**acertos, "Inglês": 12}, 2024)["nota"] == 5


def test_notas_ita_2024_usa_cinco_etapas_e_cortes_por_vaga(app_de_teste, dados_discursivos):
    usuario, _ = dados_discursivos["usuarios"]
    with app_de_teste.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        try:
            pagina = cliente.get("/provas").get_data(as_text=True)
            assert 'href="/provas/19"' in pagina
            fase = cliente.get("/provas/ita/2024/segunda-fase")
            assert fase.status_code == 200
            html = fase.get_data(as_text=True)
            assert 'href="/redacoes/tema/' + TEMA + '"' in html
            assert "Português" not in html
            assert cliente.get("/provas/ita/2024/segunda-fase/portugues").status_code == 404
            for materia in ("matematica", "fisica", "quimica"):
                assert cliente.get(f"/provas/ita/2024/segunda-fase/{materia}").status_code == 200
            tema = cliente.get(f"/redacoes/tema/{TEMA}").get_data(as_text=True)
            assert "Item 1" in tema and "Item 2" in tema and "25 a 35" in tema
            concluir(cliente, 19, {"Matemática": 7, "Física": 5, "Química": 7, "Português": 8, "Inglês": 5})
            html = cliente.get("/notas").get_data(as_text=True)
            assert "1 de 5 etapas com nota" in html
            assert "28/48 acertos" in html
            assert "Física 6/12" in html
            assert "6,0416" in html and "6,1683" in html
            assert 'class="notas-ita-media-valor"' not in html
            with conectar() as conexao:
                conexao.execute("""
                    UPDATE tentativas_provas_discursivas
                    SET status = 'corrigida', nota_total = 70, nota_maxima = 100, data_finalizacao = CURRENT_TIMESTAMP
                    WHERE usuario_id = %s AND ano = 2024
                """, (usuario,))
                conexao.execute("""
                    INSERT INTO redacoes (usuario_id, instituicao, ano, tema, texto, nota, chave_envio)
                    VALUES (%s, 'ITA', 2024, %s, 'Dissertação de teste do ITA', 80, %s)
                """, (usuario, TEMAS[TEMA]["titulo"], uuid4()))
            html = cliente.get("/notas").get_data(as_text=True)
            assert "5 de 5 etapas com nota" in html
            assert 'class="notas-ita-media-valor">6,9666</strong>' in html
        finally:
            with conectar() as conexao:
                for tabela in ("respostas_provas", "resultados_provas", "redacoes", "tentativas_provas_discursivas"):
                    conexao.execute(f"DELETE FROM {tabela} WHERE usuario_id = %s", (usuario,))
