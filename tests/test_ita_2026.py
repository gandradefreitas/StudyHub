from pathlib import Path

from database.conexao import conectar
from services.provas_service import obter_prova
from tests.test_notas import AREAS_ITA, app_de_teste, concluir


def test_cadernos_objetivos_ita_2026():
    fase1 = obter_prova(17)
    portugues = obter_prova(18)
    assert fase1.total_questoes == len(fase1.questoes) == 47
    assert portugues.total_questoes == len(portugues.questoes) == 15
    assert fase1.questoes_anuladas == (6,)
    assert fase1.creditos_por_area == {"Matemática": 1}
    assert [q.numero for q in fase1.questoes] == [n for n in range(1, 49) if n != 6]
    assert [q.numero for q in portugues.questoes] == list(range(1, 16))
    assert "".join("ABCDE"[q.resposta] for q in fase1.questoes) == (
        "DBECDABDEAB" "BADCAEBCDECC" "AEDBEBEABAAC" "DCCBADCBBBDC"
    )
    assert "".join("ABCDE"[q.resposta] for q in portugues.questoes) == "BBAECCABEEDDBCB"
    static = Path(__file__).resolve().parents[1] / "static"
    assert [q.numero for q in fase1.questoes if q.imagem] == [16, 17, 18, 21, 22, 24]
    assert not any(q.imagem for q in portugues.questoes)
    for questao in fase1.questoes + portugues.questoes:
        assert questao.enunciado
        assert "toque para ampliar" not in questao.enunciado
        assert len(questao.alternativas) == 5 and all(questao.alternativas)
        figuras = [questao.imagem] if questao.imagem else []
        if questao is portugues.questoes[12]:
            figuras.extend(questao.alternativas)
        for figura in figuras:
            assert figura.startswith("https://res.cloudinary.com/") or (static / figura).is_file()
    assert "‹enriquece›" in portugues.questoes[5].alternativas[2]


def test_navegacao_e_credito_ita_2026(app_de_teste, dados_discursivos):
    usuario, _ = dados_discursivos["usuarios"]
    with app_de_teste.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        html = cliente.get("/provas").get_data(as_text=True)
        assert 'href="/provas/ita/2025/segunda-fase"' in html
        assert 'href="/provas/ita/2026/segunda-fase"' in html
        assert 'href="/provas/17"' in html

        segunda_fase = cliente.get("/provas/ita/2026/segunda-fase").get_data(as_text=True)
        assert 'href="/provas/18"' in segunda_fase
        for materia in ("matematica", "fisica", "quimica"):
            assert f'href="/provas/ita/2026/segunda-fase/{materia}"' in segunda_fase
        assert cliente.get("/provas/ita/2022/segunda-fase").status_code == 404

        try:
            concluir(cliente, 17, dict(zip(AREAS_ITA, (4, 7, 6, 5))))
            nota = cliente.get("/notas").get_data(as_text=True)
            assert ">5</strong>" in nota
            assert "inclui o crédito oficial da questão anulada" in nota
            assert "Eliminado" not in nota

            concluir(cliente, 18, {"Linguagens": 15})
            tema = cliente.get("/redacoes/tema/apodrecimento-cerebral-ita-2026")
            assert tema.status_code == 200
            assert "Texto VI" in tema.get_data(as_text=True)
        finally:
            with conectar() as conexao:
                conexao.execute("DELETE FROM respostas_provas WHERE usuario_id = %s", (usuario,))
                conexao.execute("DELETE FROM resultados_provas WHERE usuario_id = %s", (usuario,))
