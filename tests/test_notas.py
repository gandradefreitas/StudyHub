from collections import Counter

import pytest
from tests.app_de_teste import app
from database.conexao import conectar
from services.notas_service import AREAS_ITA, avaliar_ita, faixa_enem
from services.provas_service import obter_prova


@pytest.mark.parametrize(("quantidades", "eliminado", "disciplinas", "acertos"), [
    ((6, 6, 6, 5), False, [], 18),
    ((9, 9, 9, 4), True, ["Inglês"], 27),
    ((5, 5, 5, 5), True, [], 15),
    ((4, 5, 5, 4), True, ["Matemática", "Inglês"], 14),
    ((12, 12, 12, 12), False, [], 36),
])
def test_ita_minimos(quantidades, eliminado, disciplinas, acertos):
    avaliacao = avaliar_ita(dict(zip(AREAS_ITA, quantidades)))
    assert avaliacao["eliminado"] is eliminado
    assert avaliacao["disciplinas_abaixo"] == disciplinas
    assert avaliacao["ciencias"] == acertos
    assert avaliacao["nota"] == pytest.approx(acertos * 10 / 36)


@pytest.mark.parametrize(("area", "total", "maximo"), [
    ("Linguagens", 47, 45), ("Ciências Humanas", 43, 45),
    ("Ciências da Natureza", 45, 43), ("Matemática", 45, 44),
])
def test_enem_faixas(area, total, maximo):
    for acertos in range(total + 1):
        (p10, mediana, p90), equivalente, referencia = faixa_enem(area, acertos, total)
        assert 0 <= equivalente <= maximo == referencia
        assert 0 <= p10 <= mediana <= p90
    assert faixa_enem(area, total, total)[1] == maximo


def concluir(cliente, prova_id, limites, idioma=None):
    prova = obter_prova(prova_id)
    from tests.test_protecao_contas import identificar_tentativa

    pagina = cliente.get(f"/provas/{prova_id}")
    assert pagina.status_code == 200
    tentativa_id = identificar_tentativa(pagina)
    questoes = [q for q in prova.questoes if idioma is None or not q.lingua or q.lingua == idioma]
    acertos = Counter()
    respostas = {}
    for questao in questoes:
        if acertos[questao.area] < limites[questao.area]:
            respostas[str(questao.numero)] = questao.resposta
            acertos[questao.area] += 1

    resposta = cliente.post("/provas/resultado", json={
        "prova_id": prova_id, "tentativa_id": tentativa_id, "questoes": [{"numero": q.numero} for q in questoes],
        "respostas": respostas, "lingua": idioma,
    })
    assert resposta.status_code == 200, resposta.json
    assert cliente.get("/provas/resultado").status_code == 200


def test_pagina_notas_usa_tentativas_proprias(app_de_teste, dados_discursivos):
    usuario, outro = dados_discursivos["usuarios"]
    tentativa = dados_discursivos["tentativas"][0]
    with conectar() as conexao:
        conexao.execute("""
            UPDATE tentativas_provas_discursivas
            SET status = 'corrigida', nota_total = 87, nota_maxima = 100,
                data_finalizacao = CURRENT_TIMESTAMP
            WHERE id = %s
            """, (tentativa,))
    with app.test_client() as cliente:
        assert cliente.get("/notas").status_code == 302
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        try:
            concluir(cliente, 1, {"Linguagens": 35, "Humanas": 30}, "ingles")
            concluir(cliente, 2, {"Natureza": 31, "Matematica": 32})
            concluir(cliente, 3, dict(zip(AREAS_ITA, (6, 6, 6, 5))))
            concluir(cliente, 3, dict(zip(AREAS_ITA, (4, 5, 5, 4))))
            resposta = cliente.get("/notas")
            assert resposta.status_code == 200
            html = resposta.get_data(as_text=True)
            for trecho in ("35/47", "30/43", "31/45", "32/45", "Nota da redação",
                           ">5</strong>", "Eliminado", "Matemática, Inglês",
                           "de 18 necessários", "87/100", 'aria-current="page"'):
                assert trecho in html
            with cliente.session_transaction() as sessao:
                sessao["usuario_id"] = outro
            html = cliente.get("/notas").get_data(as_text=True)
            assert "35/47" not in html
            assert "87/100" not in html
        finally:
            with conectar() as conexao:
                conexao.execute("DELETE FROM respostas_provas WHERE usuario_id = %s", (usuario,))
                conexao.execute("DELETE FROM resultados_provas WHERE usuario_id = %s", (usuario,))


@pytest.fixture
def app_de_teste(monkeypatch):
    monkeypatch.setitem(app.config, "TESTING", True)
    monkeypatch.setitem(app.config, "WTF_CSRF_ENABLED", False)
    return app



def test_enem_2026_carrega_imagens_e_corrige_gabarito_em_letras(app_de_teste, dados_discursivos):
    from tests.test_protecao_contas import identificar_tentativa

    usuario, _ = dados_discursivos["usuarios"]
    prova = obter_prova(5)
    assert prova.total_questoes == 90
    assert len(prova.questoes) == 95
    for idioma, gabarito in (("ingles", "BAEDC"), ("espanhol", "AACBD")):
        selecionadas = [q for q in prova.questoes if not q.lingua or q.lingua == idioma]
        assert [q.numero for q in selecionadas] == list(range(1, 91))
        assert "".join("ABCDE"[q.resposta] for q in selecionadas[:5]) == gabarito

    with app.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        try:
            html = cliente.get("/provas").get_data(as_text=True)
            assert "ENEM 2026" in html
            assert 'href="/provas/5"' in html
            pagina = cliente.get("/provas/5")
            assert pagina.status_code == 200
            assert "ENEM 2026" in pagina.get_data(as_text=True)
            assert '"resposta"' not in pagina.get_data(as_text=True)
            resposta = cliente.post("/provas/resultado", json={
                "prova_id": 5, "tentativa_id": identificar_tentativa(pagina), "lingua": "espanhol",
                "questoes": [{"numero": numero} for numero in range(1, 91)],
                "respostas": {"1": 1, "2": 0},
            })
            assert resposta.status_code == 200, resposta.json
            imagem = "https://res.cloudinary.com/nwfhf2sc/image/upload/v1795785082/q01-espanhol.png"
            assert imagem in pagina.get_data(as_text=True)
            html = cliente.get("/provas/resultado").get_data(as_text=True)
            assert f'src="{imagem}"' in html
            assert "DZWONIK" in html
            with conectar() as banco:
                resultado = banco.execute("""
                    SELECT acertos, erros, nao_respondidas FROM resultados_provas
                    WHERE usuario_id = %s AND prova_id = 5
                """, (usuario,)).fetchone()
                assert resultado == {"acertos": 1, "erros": 1, "nao_respondidas": 88}
        finally:
            with conectar() as banco:
                banco.execute("DELETE FROM respostas_provas WHERE usuario_id = %s", (usuario,))
                banco.execute("DELETE FROM resultados_provas WHERE usuario_id = %s", (usuario,))



def test_enem_2026_dia2_classifica_e_exclui_a_anulada(app_de_teste, dados_discursivos):
    from services.provas_service import carregar_questoes
    from tests.test_protecao_contas import identificar_tentativa

    usuario, _ = dados_discursivos["usuarios"]
    dados = carregar_questoes("enem/2026_dia2.json")
    prova = obter_prova(6)
    assert [q["numero"] for q in dados] == list(range(91, 181))
    assert dados[159 - 91]["resposta"] is None
    assert all(q["habilidade"] and q["competencia"] and q["dificuldade"] for q in dados)
    assert prova.questoes_anuladas == (159,)
    assert prova.total_questoes == len(prova.questoes) == 89
    assert Counter(q.area for q in prova.questoes) == {"Natureza": 45, "Matematica": 44}
    assert 159 not in {q.numero for q in prova.questoes}

    with app.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        try:
            catalogo = cliente.get("/provas").get_data(as_text=True)
            assert 'href="/provas/6"' in catalogo
            pagina = cliente.get("/provas/6")
            assert pagina.status_code == 200
            assert "159 foi anulada" in pagina.get_data(as_text=True)
            resposta = cliente.post("/provas/resultado", json={
                "prova_id": 6, "tentativa_id": identificar_tentativa(pagina),
                "questoes": [{"numero": q.numero} for q in prova.questoes],
                "respostas": {"91": 2, "97": 0, "180": 4},
            })
            assert resposta.status_code == 200, resposta.json
            revisao = cliente.get("/provas/resultado").get_data(as_text=True)
            imagem = "https://res.cloudinary.com/nwfhf2sc/image/upload/q97-d.png"
            assert imagem in pagina.get_data(as_text=True)
            assert f'src="{imagem}"' in revisao
            with conectar() as banco:
                resultado = banco.execute("""
                    SELECT acertos, erros, nao_respondidas, total FROM resultados_provas
                    WHERE usuario_id = %s AND prova_id = 6
                """, (usuario,)).fetchone()
                assert resultado == {"acertos": 2, "erros": 1, "nao_respondidas": 86, "total": 89}
        finally:
            with conectar() as banco:
                banco.execute("DELETE FROM respostas_provas WHERE usuario_id = %s", (usuario,))
                banco.execute("DELETE FROM resultados_provas WHERE usuario_id = %s", (usuario,))



def test_enem_2024_dia1_carrega_os_dois_idiomas_e_corrige(app_de_teste, dados_discursivos):
    from tests.test_protecao_contas import identificar_tentativa

    usuario, _ = dados_discursivos["usuarios"]
    prova = obter_prova(7)
    assert prova.total_questoes == 90
    assert len(prova.questoes) == 95
    assert all(q.habilidade and q.competencia and q.dificuldade for q in prova.questoes)
    for idioma, gabarito in (("ingles", "CAAAE"), ("espanhol", "CDDDA")):
        questoes = [q for q in prova.questoes if not q.lingua or q.lingua == idioma]
        assert [q.numero for q in questoes] == list(range(1, 91))
        assert "".join("ABCDE"[q.resposta] for q in questoes[:5]) == gabarito

    with app.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        try:
            assert 'href="/provas/7"' in cliente.get("/provas").get_data(as_text=True)
            pagina = cliente.get("/provas/7")
            assert pagina.status_code == 200
            assert "ENEM 2024" in pagina.get_data(as_text=True)
            resposta = cliente.post("/provas/resultado", json={
                "prova_id": 7, "tentativa_id": identificar_tentativa(pagina), "lingua": "ingles",
                "questoes": [{"numero": numero} for numero in range(1, 91)],
                "respostas": {"1": 1, "2": 0, "90": 2},
            })
            assert resposta.status_code == 200, resposta.json
            html = cliente.get("/provas/resultado").get_data(as_text=True)
            imagem = "https://res.cloudinary.com/nwfhf2sc/image/upload/enem2024-d1-q01-ingles.png"
            assert f'src="{imagem}"' in html
            with conectar() as banco:
                registro = banco.execute("""
                    SELECT acertos, erros, nao_respondidas, total FROM resultados_provas
                    WHERE usuario_id = %s AND prova_id = 7
                """, (usuario,)).fetchone()
                assert registro == {"acertos": 2, "erros": 1, "nao_respondidas": 87, "total": 90}
        finally:
            with conectar() as banco:
                banco.execute("DELETE FROM respostas_provas WHERE usuario_id = %s", (usuario,))
                banco.execute("DELETE FROM resultados_provas WHERE usuario_id = %s", (usuario,))


def test_enem_2024_dia2_classifica_e_exclui_a_anulada(app_de_teste, dados_discursivos):
    from services.provas_service import carregar_questoes
    from tests.test_protecao_contas import identificar_tentativa

    usuario, _ = dados_discursivos["usuarios"]
    dados = carregar_questoes("enem/2024_dia2.json")
    prova = obter_prova(8)
    assert [q["numero"] for q in dados] == list(range(91, 181))
    assert dados[129 - 91]["resposta"] is None
    assert all(q["habilidade"] and q["competencia"] and q["dificuldade"] for q in dados)
    assert prova.questoes_anuladas == (129,)
    assert prova.total_questoes == len(prova.questoes) == 89
    assert Counter(q.area for q in prova.questoes) == {"Natureza": 44, "Matematica": 45}
    assert 129 not in {q.numero for q in prova.questoes}

    with app.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        try:
            catalogo = cliente.get("/provas").get_data(as_text=True)
            assert 'href="/provas/8"' in catalogo
            pagina = cliente.get("/provas/8")
            assert pagina.status_code == 200
            assert "129 foi anulada" in pagina.get_data(as_text=True)
            resposta = cliente.post("/provas/resultado", json={
                "prova_id": 8, "tentativa_id": identificar_tentativa(pagina),
                "questoes": [{"numero": q.numero} for q in prova.questoes],
                "respostas": {"91": 1, "127": 0, "180": 4},
            })
            assert resposta.status_code == 200, resposta.json
            revisao = cliente.get("/provas/resultado").get_data(as_text=True)
            imagem = "https://res.cloudinary.com/nwfhf2sc/image/upload/enem2024-d2-q127-e.png"
            assert imagem in pagina.get_data(as_text=True)
            assert f'src="{imagem}"' in revisao
            with conectar() as banco:
                resultado = banco.execute("""
                    SELECT acertos, erros, nao_respondidas, total FROM resultados_provas
                    WHERE usuario_id = %s AND prova_id = 8
                """, (usuario,)).fetchone()
                assert resultado == {"acertos": 2, "erros": 1, "nao_respondidas": 86, "total": 89}
        finally:
            with conectar() as banco:
                banco.execute("DELETE FROM respostas_provas WHERE usuario_id = %s", (usuario,))
                banco.execute("DELETE FROM resultados_provas WHERE usuario_id = %s", (usuario,))



def test_enem_2023_dia1_carrega_os_dois_idiomas_e_corrige(app_de_teste, dados_discursivos):
    from tests.test_protecao_contas import identificar_tentativa

    usuario, _ = dados_discursivos["usuarios"]
    prova = obter_prova(9)
    assert prova.total_questoes == 90
    assert len(prova.questoes) == 95
    assert all(q.habilidade and q.competencia and q.dificuldade for q in prova.questoes)
    for idioma, gabarito in (("ingles", "BBDAB"), ("espanhol", "AAEBA")):
        questoes = [q for q in prova.questoes if not q.lingua or q.lingua == idioma]
        assert [q.numero for q in questoes] == list(range(1, 91))
        assert "".join("ABCDE"[q.resposta] for q in questoes[:5]) == gabarito

    with app.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        try:
            assert 'href="/provas/9"' in cliente.get("/provas").get_data(as_text=True)
            pagina = cliente.get("/provas/9")
            assert pagina.status_code == 200
            assert "ENEM 2023" in pagina.get_data(as_text=True)
            resposta = cliente.post("/provas/resultado", json={
                "prova_id": 9, "tentativa_id": identificar_tentativa(pagina), "lingua": "ingles",
                "questoes": [{"numero": numero} for numero in range(1, 91)],
                "respostas": {"1": 0, "2": 1, "90": 1},
            })
            assert resposta.status_code == 200, resposta.json
            html = cliente.get("/provas/resultado").get_data(as_text=True)
            imagem = "https://res.cloudinary.com/nwfhf2sc/image/upload/enem2023-d1-q01-ingles.png"
            assert f'src="{imagem}"' in html
            with conectar() as banco:
                registro = banco.execute("""
                    SELECT acertos, erros, nao_respondidas, total FROM resultados_provas
                    WHERE usuario_id = %s AND prova_id = 9
                """, (usuario,)).fetchone()
                assert registro == {"acertos": 2, "erros": 1, "nao_respondidas": 87, "total": 90}
        finally:
            with conectar() as banco:
                banco.execute("DELETE FROM respostas_provas WHERE usuario_id = %s", (usuario,))
                banco.execute("DELETE FROM resultados_provas WHERE usuario_id = %s", (usuario,))


def test_enem_2023_dia2_classifica_e_exclui_a_anulada(app_de_teste, dados_discursivos):
    from services.provas_service import carregar_questoes
    from tests.test_protecao_contas import identificar_tentativa

    usuario, _ = dados_discursivos["usuarios"]
    dados = carregar_questoes("enem/2023_dia2.json")
    prova = obter_prova(10)
    assert [q["numero"] for q in dados] == list(range(91, 181))
    assert dados[164 - 91]["resposta"] is None
    assert all(q["habilidade"] and q["competencia"] and q["dificuldade"] for q in dados)
    assert prova.questoes_anuladas == (164,)
    assert prova.total_questoes == len(prova.questoes) == 89
    assert Counter(q.area for q in prova.questoes) == {"Natureza": 45, "Matematica": 44}
    assert 164 not in {q.numero for q in prova.questoes}

    with app.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        try:
            catalogo = cliente.get("/provas").get_data(as_text=True)
            assert 'href="/provas/10"' in catalogo
            pagina = cliente.get("/provas/10")
            assert pagina.status_code == 200
            assert "164 foi anulada" in pagina.get_data(as_text=True)
            resposta = cliente.post("/provas/resultado", json={
                "prova_id": 10, "tentativa_id": identificar_tentativa(pagina),
                "questoes": [{"numero": q.numero} for q in prova.questoes],
                "respostas": {"91": 3, "110": 0, "180": 2},
            })
            assert resposta.status_code == 200, resposta.json
            revisao = cliente.get("/provas/resultado").get_data(as_text=True)
            imagem = "https://res.cloudinary.com/nwfhf2sc/image/upload/enem2023-d2-q110-b.png"
            assert imagem in pagina.get_data(as_text=True)
            assert f'src="{imagem}"' in revisao
            with conectar() as banco:
                resultado = banco.execute("""
                    SELECT acertos, erros, nao_respondidas, total FROM resultados_provas
                    WHERE usuario_id = %s AND prova_id = 10
                """, (usuario,)).fetchone()
                assert resultado == {"acertos": 2, "erros": 1, "nao_respondidas": 86, "total": 89}
        finally:
            with conectar() as banco:
                banco.execute("DELETE FROM respostas_provas WHERE usuario_id = %s", (usuario,))
                banco.execute("DELETE FROM resultados_provas WHERE usuario_id = %s", (usuario,))


def test_enem_2022_carrega_gabaritos_e_renderiza_imagens(app_de_teste, dados_discursivos):
    from services.provas_service import carregar_questoes
    from tests.test_protecao_contas import identificar_tentativa

    dia1 = obter_prova(11)
    assert dia1.total_questoes == 90
    assert len(dia1.questoes) == 95
    for idioma, gabarito in (("ingles", "DCBDE"), ("espanhol", "EDCAA")):
        questoes = [q for q in dia1.questoes if not q.lingua or q.lingua == idioma]
        assert [q.numero for q in questoes] == list(range(1, 91))
        assert "".join("ABCDE"[q.resposta] for q in questoes[:5]) == gabarito

    dia2 = obter_prova(12)
    dados = carregar_questoes("enem/2022_dia2.json")
    assert [q["numero"] for q in dados] == list(range(91, 181))
    assert dados[157 - 91]["resposta"] is None
    assert dia2.questoes_anuladas == (157,)
    assert dia2.total_questoes == len(dia2.questoes) == 89
    assert Counter(q.area for q in dia2.questoes) == {"Natureza": 45, "Matematica": 44}
    assert all(q.habilidade and q.competencia and q.dificuldade for q in (*dia1.questoes, *dia2.questoes))

    usuario = dados_discursivos["usuarios"][0]
    base = "https://res.cloudinary.com/nwfhf2sc/image/upload/"
    with app.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        try:
            catalogo = cliente.get("/provas").get_data(as_text=True)
            assert all(f'href="/provas/{prova_id}"' in catalogo for prova_id in (11, 12))
            for prova_id, numeros, respostas, extras, imagem, esperado in (
                (11, range(1, 91), {"1": 3, "3": 0, "90": 0}, {"lingua": "ingles"}, "enem2022-d1-q03-ingles.png", (2, 1, 87, 90)),
                (12, [q.numero for q in dia2.questoes], {"91": 0, "95": 0, "180": 4}, {}, "enem2022-d2-q95-b.png", (2, 1, 86, 89)),
            ):
                pagina = cliente.get(f"/provas/{prova_id}")
                assert pagina.status_code == 200
                if prova_id == 12:
                    assert "157 foi anulada" in pagina.get_data(as_text=True)
                resposta = cliente.post("/provas/resultado", json={
                    "prova_id": prova_id, "tentativa_id": identificar_tentativa(pagina),
                    "questoes": [{"numero": numero} for numero in numeros],
                    "respostas": respostas, **extras,
                })
                assert resposta.status_code == 200, resposta.json
                revisao = cliente.get("/provas/resultado").get_data(as_text=True)
                assert f'src="{base}{imagem}"' in revisao
                with conectar() as banco:
                    registro = banco.execute("""
                        SELECT acertos, erros, nao_respondidas, total FROM resultados_provas
                        WHERE usuario_id = %s AND prova_id = %s
                    """, (usuario, prova_id)).fetchone()
                assert registro == dict(zip(("acertos", "erros", "nao_respondidas", "total"), esperado, strict=True))
        finally:
            with conectar() as banco:
                banco.execute("DELETE FROM respostas_provas WHERE usuario_id = %s", (usuario,))
                banco.execute("DELETE FROM resultados_provas WHERE usuario_id = %s", (usuario,))


def test_enem_2021_carrega_gabaritos_e_renderiza_imagens(app_de_teste, dados_discursivos):
    from services.provas_service import carregar_questoes
    from tests.test_protecao_contas import identificar_tentativa

    dia1 = obter_prova(13)
    assert dia1.total_questoes == 90
    assert len(dia1.questoes) == 95
    for idioma, gabarito in (("ingles", "CAABB"), ("espanhol", "CAEAA")):
        questoes = [q for q in dia1.questoes if not q.lingua or q.lingua == idioma]
        assert [q.numero for q in questoes] == list(range(1, 91))
        assert "".join("ABCDE"[q.resposta] for q in questoes[:5]) == gabarito

    dia2 = obter_prova(14)
    dados = carregar_questoes("enem/2021_dia2.json")
    assert [q["numero"] for q in dados] == list(range(91, 181))
    assert dados[138 - 91]["resposta"] is None
    assert dia2.questoes_anuladas == (138,)
    assert dia2.total_questoes == len(dia2.questoes) == 89
    assert Counter(q.area for q in dia2.questoes) == {"Natureza": 45, "Matematica": 44}
    assert all(q.habilidade and q.competencia and q.dificuldade for q in (*dia1.questoes, *dia2.questoes))

    usuario = dados_discursivos["usuarios"][0]
    base = "https://res.cloudinary.com/nwfhf2sc/image/upload/"
    with app.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        try:
            catalogo = cliente.get("/provas").get_data(as_text=True)
            assert all(f'href="/provas/{prova_id}"' in catalogo for prova_id in (13, 14))
            for prova_id, numeros, respostas, extras, imagem, esperado in (
                (13, range(1, 91), {"1": 2, "4": 0, "90": 1}, {"lingua": "ingles"}, "enem2021-d1-q04-ingles.png", (2, 1, 87, 90)),
                (14, [q.numero for q in dia2.questoes], {"91": 4, "102": 0, "180": 1}, {}, "enem2021-d2-q102-b.png", (2, 1, 86, 89)),
            ):
                pagina = cliente.get(f"/provas/{prova_id}")
                assert pagina.status_code == 200
                if prova_id == 14:
                    assert "138 foi anulada" in pagina.get_data(as_text=True)
                resposta = cliente.post("/provas/resultado", json={
                    "prova_id": prova_id, "tentativa_id": identificar_tentativa(pagina),
                    "questoes": [{"numero": numero} for numero in numeros],
                    "respostas": respostas, **extras,
                })
                assert resposta.status_code == 200, resposta.json
                revisao = cliente.get("/provas/resultado").get_data(as_text=True)
                assert f'src="{base}{imagem}"' in revisao
                with conectar() as banco:
                    registro = banco.execute("""
                        SELECT acertos, erros, nao_respondidas, total FROM resultados_provas
                        WHERE usuario_id = %s AND prova_id = %s
                    """, (usuario, prova_id)).fetchone()
                assert registro == dict(zip(("acertos", "erros", "nao_respondidas", "total"), esperado, strict=True))
        finally:
            with conectar() as banco:
                banco.execute("DELETE FROM respostas_provas WHERE usuario_id = %s", (usuario,))
                banco.execute("DELETE FROM resultados_provas WHERE usuario_id = %s", (usuario,))


def test_enem_2020_carrega_cadernos_e_corrige_questoes_validas(app_de_teste, dados_discursivos):
    from services.provas_service import carregar_questoes
    from tests.test_protecao_contas import identificar_tentativa

    dia1, dia2 = obter_prova(15), obter_prova(16)
    assert dia1.total_questoes == 90
    assert len(dia1.questoes) == 95
    for idioma, gabarito in (("ingles", "AAEDC"), ("espanhol", "ACEEE")):
        questoes = [q for q in dia1.questoes if not q.lingua or q.lingua == idioma]
        assert [q.numero for q in questoes] == list(range(1, 91))
        assert "".join("ABCDE"[q.resposta] for q in questoes[:5]) == gabarito

    dados = carregar_questoes("enem/2020_dia2.json")
    assert [q["numero"] for q in dados] == list(range(91, 181))
    assert [q["numero"] for q in dados if q["resposta"] is None] == [135, 157]
    assert dia2.questoes_anuladas == (135, 157)
    assert dia2.total_questoes == len(dia2.questoes) == 88
    assert Counter(q.area for q in dia2.questoes) == {"Natureza": 44, "Matematica": 44}
    assert all(q.habilidade and q.competencia and q.dificuldade for q in (*dia1.questoes, *dia2.questoes))

    usuario = dados_discursivos["usuarios"][0]
    imagem_dia1 = next(q.imagem for q in dia1.questoes if q.numero == 2 and q.lingua == "ingles")
    imagem_dia2 = next(q.alternativas[1] for q in dia2.questoes if q.numero == 93)
    with app.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        try:
            catalogo = cliente.get("/provas").get_data(as_text=True)
            assert all(f'href="/provas/{prova_id}"' in catalogo for prova_id in (15, 16))
            for prova_id, numeros, respostas, extras, imagem, total in (
                (15, range(1, 91), {"1": 0, "2": 1, "90": 3}, {"lingua": "ingles"}, imagem_dia1, 90),
                (16, [q.numero for q in dia2.questoes], {"91": 3, "93": 0, "180": 2}, {}, imagem_dia2, 88),
            ):
                pagina = cliente.get(f"/provas/{prova_id}")
                assert pagina.status_code == 200
                if prova_id == 16:
                    assert "135, 157 foram anuladas" in pagina.get_data(as_text=True)
                resposta = cliente.post("/provas/resultado", json={
                    "prova_id": prova_id, "tentativa_id": identificar_tentativa(pagina),
                    "questoes": [{"numero": numero} for numero in numeros],
                    "respostas": respostas, **extras,
                })
                assert resposta.status_code == 200, resposta.json
                if not imagem.startswith("https://"):
                    imagem = f"/static/{imagem}"
                    assert cliente.get(imagem).content_type == "image/png"
                revisao = cliente.get("/provas/resultado").get_data(as_text=True)
                assert f'src="{imagem}"' in revisao
                with conectar() as banco:
                    registro = banco.execute("""
                        SELECT acertos, erros, nao_respondidas, total FROM resultados_provas
                        WHERE usuario_id = %s AND prova_id = %s
                    """, (usuario, prova_id)).fetchone()
                assert registro == {"acertos": 2, "erros": 1, "nao_respondidas": total - 3, "total": total}
        finally:
            with conectar() as banco:
                banco.execute("DELETE FROM respostas_provas WHERE usuario_id = %s", (usuario,))
                banco.execute("DELETE FROM resultados_provas WHERE usuario_id = %s", (usuario,))
