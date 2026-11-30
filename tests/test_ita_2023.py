from collections import Counter
from pathlib import Path
from uuid import uuid4

import pytest

from database.conexao import conectar
from services import correcao_por_resposta_final
from services.provas_discursivas_service import obter_prova_discursiva_ita
from services.provas_service import obter_prova
from services.redacoes_service import TEMAS
from tests.test_notas import app_de_teste, concluir


TEMA = "tecnofilia-riscos-ita-2023"
STATIC = Path(__file__).resolve().parents[1] / "static"


def figura_disponivel(caminho):
    return caminho.startswith("https://res.cloudinary.com/") or (STATIC / caminho).is_file()


def test_gabarito_oficial_ita_2023():
    prova = obter_prova(20)
    assert prova.questoes_anuladas == (6, 18)
    assert prova.creditos_por_area == {"Física": 1, "Português": 1}
    assert prova.total_questoes == len(prova.questoes) == 58
    assert Counter(q.area for q in prova.questoes) == {
        "Física": 11, "Português": 11, "Inglês": 12, "Matemática": 12, "Química": 12,
    }
    assert [q.numero for q in prova.questoes] == [n for n in range(1, 61) if n not in (6, 18)]
    assert "".join("ABCDE"[q.resposta] for q in prova.questoes) == (
        "DEECCBCEEBD" "EBBEABDBEAC" "ADDBBEDBBBDC" "CEBCBDDABEAC" "ECBDDAACEBAB"
    )
    assert all(q.enunciado and len(q.alternativas) == 5 and all(q.alternativas) for q in prova.questoes)
    assert all(figura_disponivel(q.imagem) for q in prova.questoes if q.imagem)
    questao = next(q for q in prova.questoes if q.numero == 8)
    assert all(figura_disponivel(alternativa) for alternativa in questao.alternativas)


@pytest.mark.parametrize("disciplina", ["matematica", "fisica", "quimica"])
def test_discursivas_ita_2023_corrigem_gabarito_localmente(monkeypatch, disciplina):
    prova = obter_prova_discursiva_ita(2023, disciplina)
    assert [q.numero for q in prova.questoes] == list(range(1, 11))
    assert all(sum(i.valor for i in q.itens) == pytest.approx(10) for q in prova.questoes)
    assert all(figura_disponivel(q.imagem) for q in prova.questoes if q.imagem)
    assert all(q.enunciado and all(i.resposta_esperada and i.resolucao_referencia for i in q.itens) for q in prova.questoes)

    def sem_chamada_externa(_):
        pytest.fail("O gabarito idêntico deve ser reconhecido localmente.")

    monkeypatch.setattr(correcao_por_resposta_final, "gerar_correcao", sem_chamada_externa)
    respostas = {(q.numero, i.letra): i.resposta_esperada for q in prova.questoes for i in q.itens}
    pacote = correcao_por_resposta_final.corrigir_tentativa_resposta_final(1, respostas, disciplina, ano=2023)
    assert pacote["status"] == "corrigida"
    assert pacote["nota"] == pytest.approx(100)


def test_notas_ita_2023_contam_dois_creditos_e_redacao(app_de_teste, dados_discursivos):
    usuario, _ = dados_discursivos["usuarios"]
    with app_de_teste.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        try:
            assert 'href="/provas/20"' in cliente.get("/provas").get_data(as_text=True)
            fase = cliente.get("/provas/ita/2023/segunda-fase")
            assert fase.status_code == 200
            assert f'href="/redacoes/tema/{TEMA}"' in fase.get_data(as_text=True)
            assert cliente.get("/provas/ita/2023/segunda-fase/portugues").status_code == 404
            for materia in ("matematica", "fisica", "quimica"):
                assert cliente.get(f"/provas/ita/2023/segunda-fase/{materia}").status_code == 200
            tema = cliente.get(f"/redacoes/tema/{TEMA}").get_data(as_text=True)
            assert "LaMDA" in tema and "Item 5" in tema and "25 a 35" in tema
            assert "ita-2023-fase2-redacao-item01.png" in tema
            assert "Título da dissertação (opcional)" in tema
            redacao = cliente.post(f"/redacoes/tema/{TEMA}", data={
                "chave_envio": str(uuid4()), "texto": "Dissertação de teste do ITA",
            })
            assert redacao.status_code == 303
            objetiva = cliente.get("/provas/20")
            assert "ita-2023-fase1-q08-c.png" in objetiva.get_data(as_text=True)
            assert "para as questões anuladas" in objetiva.get_data(as_text=True)
            concluir(cliente, 20, {"Matemática": 7, "Física": 7, "Química": 7, "Português": 8, "Inglês": 5})
            html = cliente.get("/notas").get_data(as_text=True)
            assert "1 de 5 etapas com nota" in html
            assert "31/48 acertos" in html
            assert "Física 8/12" in html and "Português 9/12" in html
            assert "5,2083" in html and "6,6883" in html
            assert 'class="notas-ita-media-valor"' not in html
            with conectar() as conexao:
                conexao.execute("""
                    UPDATE tentativas_provas_discursivas
                    SET status = 'corrigida', nota_total = 70, nota_maxima = 100, data_finalizacao = CURRENT_TIMESTAMP
                    WHERE usuario_id = %s AND ano = 2023
                """, (usuario,))
                conexao.execute("""
                    UPDATE redacoes SET nota = 80
                    WHERE usuario_id = %s AND instituicao = 'ITA' AND ano = 2023 AND tema = %s
                """, (usuario, TEMAS[TEMA]["titulo"]))
            html = cliente.get("/notas").get_data(as_text=True)
            assert "5 de 5 etapas com nota" in html
            assert 'class="notas-ita-media-valor">7,0916</strong>' in html
        finally:
            with conectar() as conexao:
                for tabela in ("respostas_provas", "resultados_provas", "redacoes", "tentativas_provas_discursivas"):
                    conexao.execute(f"DELETE FROM {tabela} WHERE usuario_id = %s", (usuario,))
