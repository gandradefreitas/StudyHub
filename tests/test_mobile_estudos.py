import re
from datetime import datetime, timezone

from database.conexao import conectar
from database.questoes_repository import obter_ordem_questoes, obter_questoes_filtradas
from tests.app_de_teste import app
from utils.classificacao_questoes import normalizar_lingua
from utils.horario import horario_studyhub


def test_horarios_render_e_locais(monkeypatch):
    monkeypatch.delenv("STUDYHUB_FUSO_REGISTROS", raising=False)
    monkeypatch.setenv("RENDER", "true")
    assert horario_studyhub(datetime(2026, 11, 24, 10)).hour == 7
    assert horario_studyhub(datetime(2026, 11, 24, 2, tzinfo=timezone.utc)).day == 23
    monkeypatch.delenv("RENDER")
    assert horario_studyhub(datetime(2026, 11, 24, 10)).hour == 10


def test_formularios_cronometro_estudo_com_csrf(dados_discursivos):
    usuario = dados_discursivos["usuarios"][0]
    endereco = "https://localhost"

    def token(pagina):
        return re.search(
            r'name="csrf_token"\s+value="([^"]+)"', pagina
        ).group(1)

    with app.test_client() as cliente:
        with cliente.session_transaction(base_url=endereco) as sessao:
            sessao["usuario_id"] = usuario

        pagina = cliente.get("/estudos", base_url=endereco)
        assert pagina.status_code == 200
        html = pagina.get_data(as_text=True)
        assert 'action="/estudos/iniciar"' in html
        cabecalhos = {"Referer": f"{endereco}/estudos"}
        sem_csrf = cliente.post("/estudos/iniciar", base_url=endereco, headers=cabecalhos)
        assert sem_csrf.status_code == 400

        inicio = cliente.post(
            "/estudos/iniciar", base_url=endereco, headers=cabecalhos,
            data={"csrf_token": token(html)}, follow_redirects=True,
        )
        assert inicio.status_code == 200
        assert inicio.request.path == "/estudos"
        html = inicio.get_data(as_text=True)
        assert 'action="/estudos/finalizar"' in html
        assert re.search(r'data-inicio="[^"]+[-+]\d{2}:\d{2}"', html)

        fim = cliente.post(
            "/estudos/finalizar", base_url=endereco, headers=cabecalhos,
            data={"csrf_token": token(html)}, follow_redirects=True,
        )
        assert fim.status_code == 200
        assert 'action="/estudos/iniciar"' in fim.get_data(as_text=True)


def test_mes_estatisticas_e_exportacao_usam_fuso_sao_paulo(monkeypatch):
    from controllers.web import estatisticas_controller
    from services import exportacao_dados

    class InicioDoMesEmUTC(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 1, 2, tzinfo=timezone.utc).astimezone(tz)

    for modulo in (estatisticas_controller, exportacao_dados):
        monkeypatch.setattr(modulo, "datetime", InicioDoMesEmUTC)

    def intervalo(usuario_id, inicio, fim):
        return [inicio.isoformat(), fim.isoformat()]

    monkeypatch.setattr(estatisticas_controller, "obter_evolucao_estudos", intervalo)
    with app.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = 1
        resposta = cliente.get("/estatisticas/evolucao")
        assert resposta.get_json() == ["2026-11-01", "2026-11-30"]

    monkeypatch.setattr(
        exportacao_dados, "preparar_exportacao",
        lambda _: {"resultados_provas": [], "respostas_provas": []},
    )
    monkeypatch.setattr(exportacao_dados, "listar_provas", lambda: [])
    monkeypatch.setattr(exportacao_dados, "obter_desempenho_por_area", lambda *a, **kw: {})
    monkeypatch.setattr(exportacao_dados, "obter_resumo_usuario", lambda _: {})
    monkeypatch.setattr(exportacao_dados, "obter_tempo_total_estudado", lambda _: 0)
    monkeypatch.setattr(exportacao_dados, "obter_evolucao_estudos", intervalo)
    monkeypatch.setattr(exportacao_dados, "obter_desempenho_questoes_por_area", lambda _: {})
    monkeypatch.setattr(exportacao_dados, "obter_desempenho_questoes", lambda *_: {})
    estatisticas = exportacao_dados.obter_dados_relatorio(1)["estatisticas"]
    assert estatisticas["evolucao_mensal"] == ["2026-11-01", "2026-11-30"]


def test_questoes_bloqueadas_dao_lugar_a_conclusao(dados_discursivos):
    usuario = dados_discursivos["usuarios"][0]
    try:
        with conectar() as banco:
            banco.execute("""
                INSERT INTO respostas_questoes (usuario_id, questao_numero, resposta, correta, proxima_tentativa)
                SELECT %s, numero, 'A', 1, LOCALTIMESTAMP + INTERVAL '3 days'
                FROM unnest(%s::int[]) AS numero
            """, (usuario, [item["numero"] for item in obter_questoes_filtradas()]))
        assert obter_ordem_questoes(usuario) == []
        with app.test_client() as cliente:
            with cliente.session_transaction() as sessao:
                sessao["usuario_id"] = usuario
            resposta = cliente.get("/questoes", follow_redirects=True)
        assert resposta.status_code == 200
        assert "você chegou ao fim" in resposta.get_data(as_text=True)
        assert "https://res.cloudinary.com" in resposta.headers["Content-Security-Policy"].split("img-src", 1)[1].split(";")[0]
    finally:
        with conectar() as banco:
            banco.execute("DELETE FROM respostas_questoes WHERE usuario_id = %s", (usuario,))


def test_ordem_aleatoria_nao_muda_ao_responder(monkeypatch):
    import app as modulo

    disponiveis = list(range(1, 11))
    monkeypatch.setattr(modulo, "obter_ordem_questoes", lambda _: list(disponiveis))
    with app.test_request_context("/questoes"):
        primeira = modulo.questoes_em_ordem_aleatoria(1)
        assert sorted(primeira) == list(range(1, 11))
        assert primeira == modulo.questoes_em_ordem_aleatoria(1)
        escolhida = primeira[3]
        disponiveis.remove(escolhida)
        assert modulo.questoes_em_ordem_aleatoria(1) == [
            numero for numero in primeira if numero != escolhida
        ]


def test_revisao_abre_primeira_questao_filtrada_e_oculta_idioma_inexistente(dados_discursivos, monkeypatch):
    import app as modulo

    catalogo = modulo.obter_questoes_filtradas()
    sem_idioma = next(q for q in catalogo if not q.get("lingua") and q["area"] != "Linguagens")
    com_idioma = next(q for q in catalogo if q.get("lingua") and q["area"] != sem_idioma["area"])
    pendentes = [{"questao_numero": com_idioma["numero"]}, {"questao_numero": sem_idioma["numero"]}]
    monkeypatch.setattr(modulo, "obter_questoes_para_revisao", lambda _: pendentes)
    with app.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = dados_discursivos["usuarios"][0]
        acesso = cliente.get("/questoes/revisar", query_string={"area": sem_idioma["area"]}, follow_redirects=True)
        assert acesso.status_code == 200
        assert len(acesso.history) == 1
        assert acesso.request.path == f"/questoes/{sem_idioma['numero']}"
        assert acesso.request.args["revisao"] == "1"
        assert acesso.request.args["area"] == sem_idioma["area"]
        html = acesso.get_data(as_text=True)
        assert '<span class="questoes-tag">None</span>' not in html
        assert "Voltar para questões" in html

        html = cliente.get("/questoes/revisar", follow_redirects=True).get_data(as_text=True)
        assert f'<span class="questoes-tag">{normalizar_lingua(com_idioma["lingua"])}</span>' in html

        pendentes.clear()
        vazia = cliente.get("/questoes/revisar")
        assert vazia.status_code == 200
        assert "Todas as suas questões estão em dia." in vazia.get_data(as_text=True)
        assert "Começar revisão" not in vazia.get_data(as_text=True)
