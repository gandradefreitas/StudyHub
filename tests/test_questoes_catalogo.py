import re
from collections import Counter
from html import unescape
from urllib.parse import parse_qs, urlsplit

from database.conexao import conectar
from database.questoes_repository import obter_ordem_questoes, obter_questao, obter_questoes_filtradas
from tests.app_de_teste import app


def test_catalogo_inclui_900_questoes_autorais_classificadas():
    catalogo = obter_questoes_filtradas()
    assert [q["numero"] for q in catalogo[:1000]] == list(range(1, 1001))
    novas = catalogo[100:1000]
    assert Counter(q["area"] for q in novas) == {
        "Linguagens": 225,
        "Matemática": 225,
        "Ciências Humanas": 225,
        "Ciências da Natureza": 225,
    }
    assert len({q["caderno"] for q in novas}) == 900
    assert len({q["enunciado"] for q in novas}) == 900
    provas = {q["prova"] for q in novas}
    assert len(provas) == 58
    assert {"ENEM", "ITA", "FUVEST", "UECE", "UVA", "ESA", "IME", "URCA", "EsPCEx"} <= provas
    for questao in novas:
        assert questao["imagem"] is None
        assert questao["dificuldade"] in {"Fácil", "Média", "Difícil"}
        assert questao["competencia"] and questao["habilidade"]
        assert len(set(questao["alternativas"])) == 5
        assert questao["resposta"] in set("ABCDE")
        assert questao["comentario"]
    assert {q["lingua"] for q in novas if q["area"] == "Linguagens"} == {
        "portugues", "ingles", "espanhol"
    }


def test_questao_1000_resposta_e_revisao_com_filtro(dados_discursivos):
    usuario = dados_discursivos["usuarios"][0]
    questao = obter_questao(1000)
    prova = questao["prova"]
    endereco = "https://localhost"
    total = len(obter_questoes_filtradas())
    assert len(obter_ordem_questoes(usuario)) == total

    try:
        with app.test_client() as cliente:
            with cliente.session_transaction(base_url=endereco) as sessao:
                sessao["usuario_id"] = usuario

            pagina = cliente.get("/questoes/1000", base_url=endereco, query_string={"prova": prova})
            assert pagina.status_code == 200
            html = pagina.get_data(as_text=True)
            assert "Questão 1000" in html
            total_formatado = f"{total:,}".replace(",", ".")
            assert f"O banco tem {total_formatado} questões." in html
            assert "Caderno autoral Ektiva EK-1000" in html
            assert '<select id="filtro-prova" name="prova">' in html
            navegacao = re.findall(r'href="([^"\n]+)"\s+class="questoes-botao questoes-botao-(?:anterior|proxima)"', html)
            assert navegacao
            for url in map(unescape, navegacao):
                partes = urlsplit(url)
                assert parse_qs(partes.query)["prova"] == [prova]
                vizinha = obter_questao(int(partes.path.split("/")[-1]))
                assert vizinha["prova"] == prova

            token = re.search(r'<meta name="csrf-token" content="([^"]+)"', html).group(1)
            resposta = cliente.post(
                "/questoes/responder", base_url=endereco,
                json={"questao_numero": 1000, "resposta": questao["resposta"]},
                headers={"X-CSRFToken": token, "Referer": f"{endereco}/questoes/1000"},
            )
            assert resposta.status_code == 200
            assert resposta.get_json()["correta"] is True
            assert 1000 not in obter_ordem_questoes(usuario)

            with conectar() as banco:
                banco.execute("""
                    UPDATE respostas_questoes
                       SET proxima_tentativa = LOCALTIMESTAMP - INTERVAL '1 day'
                     WHERE usuario_id = %s AND questao_numero = 1000
                """, (usuario,))

            revisao = cliente.get(
                "/questoes/revisar", base_url=endereco, query_string={"prova": prova},
                follow_redirects=True,
            )
            assert revisao.status_code == 200
            assert "Questão 1000" in revisao.get_data(as_text=True)
            assert parse_qs(revisao.request.query_string.decode())["prova"] == [prova]

            vazio = cliente.get("/questoes/1000", base_url=endereco, query_string={"prova": "estilo inexistente"})
            assert vazio.status_code == 200
            assert "EK-1000" not in vazio.get_data(as_text=True)
    finally:
        with conectar() as banco:
            banco.execute("DELETE FROM respostas_questoes WHERE usuario_id = %s", (usuario,))


def test_filtros_unificam_areas_e_idiomas_das_questoes_antigas():
    from database.questoes_repository import obter_areas_questoes, obter_linguas_questoes

    assert set(obter_areas_questoes()) == {
        "Matemática", "Linguagens", "Ciências Humanas", "Ciências da Natureza",
    }
    assert obter_linguas_questoes() == ["Espanhol", "Inglês", "Português"]

    mat = obter_questoes_filtradas(area="Matemática")
    assert {q["area"] for q in mat} == {"Matemática", "Matemática e suas Tecnologias"}
    assert mat == obter_questoes_filtradas(area="Matemática e suas Tecnologias")
    linguagens = obter_questoes_filtradas(area="Linguagens")
    assert {q["area"] for q in linguagens} == {"Linguagens", "Linguagens, Códigos e suas Tecnologias"}

    for antigo, padrao in (("ingles", "Inglês"), ("espanhol", "Espanhol"), ("portugues", "Português")):
        itens = obter_questoes_filtradas(lingua=padrao)
        assert {q["lingua"] for q in itens} == {antigo, padrao}
        assert itens == obter_questoes_filtradas(lingua=antigo)


def test_filtros_da_matriz_distinguem_o_mesmo_codigo_por_area():
    from database.questoes_repository import obter_competencias_questoes, obter_habilidades_questoes

    competencias = dict(obter_competencias_questoes())
    habilidades = dict(obter_habilidades_questoes())
    assert dict(competencias["Matemática"])["matematica:C4"] == "Variação e proporcionalidade"
    assert dict(competencias["Linguagens"])["linguagens:C4"] == "Arte, cultura e identidade"
    assert dict(habilidades["Matemática"])["matematica:H16"] == "Proporcionalidade direta e inversa (regra de três)"
    assert dict(habilidades["Linguagens"])["linguagens:H16"] == "Recursos de construção do texto literário"

    matematica = obter_questoes_filtradas(competencia="matematica:C4", habilidade="matematica:H16")
    assert {2, 32} <= {q["numero"] for q in matematica}
    assert all(q["area"] == "Matemática" for q in matematica)
    assert matematica == obter_questoes_filtradas(area="Matemática", competencia="C4", habilidade="H16")

    codigos_antigos = obter_questoes_filtradas(habilidade="H16")
    assert len({q["area"] for q in codigos_antigos}) > 1
    assert obter_questoes_filtradas(habilidade="linguagens:H16") != matematica
    assert [q["numero"] for q in obter_questoes_filtradas(habilidade="Fato social em Durkheim")] == [17]


def test_pagina_mostra_rotulos_descritivos_e_seleciona_link_antigo(dados_discursivos):
    usuario = dados_discursivos["usuarios"][0]
    with app.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        resposta = cliente.get(
            "/questoes/2",
            query_string={"area": "Matemática e suas Tecnologias", "competencia": "C4", "habilidade": "H16"},
        )
        assert resposta.status_code == 200
        html = resposta.get_data(as_text=True)
        assert '<optgroup label="Matemática">' in html
        assert '<option value="matematica:C4" selected>Variação e proporcionalidade</option>' in html
        assert '<option value="matematica:H16" selected>Proporcionalidade direta e inversa (regra de três)</option>' in html
        assert '<span class="questoes-area">Matemática</span>' in html
        assert "Matemática e suas Tecnologias" not in html
        assert "Habilidade: Proporcionalidade direta e inversa (regra de três)" in html
        assert re.search(r'<option\s+value="Inglês"\s*>\s*Inglês\s*</option>', html)
        assert 'value="ingles"' not in html

        antiga = cliente.get("/questoes/2", query_string={"habilidade": "H16"})
        assert antiga.status_code == 200
        assert '<option value="H16" selected>Manter seleção em todas as áreas</option>' in antiga.get_data(as_text=True)
