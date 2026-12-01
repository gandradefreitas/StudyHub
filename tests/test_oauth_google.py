from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from uuid import uuid4

import pytest
from authlib.integrations.base_client import OAuthError

from controllers.web import autenticacao_controller as autenticacao
from database.conexao import conectar
from database.usuario_repository import buscar_por_google_id, salvar_usuario_google, vincular_google
from tests.app_de_teste import app


HOST = "https://ektiva.com.br"
CALLBACK = "/login/google/callback"
VINCULO = "/login/google/vincular"


def retorno_google(monkeypatch, **campos):
    dados = {"sub": "identidade-google", "email": "aluna@example.invalid", "email_verified": True}
    monkeypatch.setattr(autenticacao.google, "authorize_access_token", lambda: {"userinfo": dados | campos})


@pytest.mark.parametrize("exclusao", [False, True])
def test_cancelamento_google_preserva_sessao_e_destino(monkeypatch, exclusao):
    def cancelar():
        raise OAuthError(error="access_denied")

    monkeypatch.setattr(autenticacao.google, "authorize_access_token", cancelar)
    with app.test_client() as cliente:
        with cliente.session_transaction(base_url=HOST) as sessao:
            sessao["usuario_id"] = 19
            if exclusao:
                sessao["google_exclusao"] = {"estado": "sessao-de-teste"}
        resposta = cliente.get(f"{CALLBACK}?state=sessao-de-teste", base_url=HOST)
        assert resposta.location == ("/configuracoes" if exclusao else "/login")
        with cliente.session_transaction(base_url=HOST) as sessao:
            assert sessao["usuario_id"] == 19
            assert "google_exclusao" not in sessao


def test_google_cadastra_usando_email_quando_nome_ausente(monkeypatch):
    retorno_google(monkeypatch)
    monkeypatch.setattr(autenticacao, "buscar_por_google_id", lambda _: None)
    monkeypatch.setattr(autenticacao, "buscar_por_email", lambda _: None)

    def cadastrar(nome, email, identidade):
        assert (nome, email, identidade) == ("aluna", "aluna@example.invalid", "identidade-google")
        return 19

    monkeypatch.setattr(autenticacao, "salvar_usuario_google", cadastrar)
    with app.test_client() as cliente:
        assert cliente.get(CALLBACK, base_url=HOST).location == "/dashboard"
        with cliente.session_transaction(base_url=HOST) as sessao:
            assert sessao["usuario_id"] == 19
            assert sessao["nome"] == "aluna"


def test_google_conflito_de_cadastro_reconsulta_identidade(monkeypatch):
    retorno_google(monkeypatch)
    resultados = iter([None, {"id": 19, "nome": "Aluna"}])
    monkeypatch.setattr(autenticacao, "buscar_por_google_id", lambda _: next(resultados))
    monkeypatch.setattr(autenticacao, "buscar_por_email", lambda _: None)
    monkeypatch.setattr(autenticacao, "salvar_usuario_google", lambda *_: None)
    with app.test_client() as cliente:
        assert cliente.get(CALLBACK, base_url=HOST).location == "/dashboard"


class TokenDoFormulario(HTMLParser):
    token = None

    def handle_starttag(self, tag, attrs):
        atributos = dict(attrs)
        if tag == "input" and atributos.get("name") == "csrf_token":
            self.token = atributos.get("value")


@pytest.mark.parametrize("vinculado", [False, True])
def test_vinculo_google_respeita_csrf_e_resultado_da_gravacao(monkeypatch, vinculado):
    monkeypatch.setitem(app.config, "WTF_CSRF_ENABLED", True)
    retorno_google(monkeypatch)
    usuario = {"id": 19, "nome": "Aluna", "google_id": None, "senha": "hash-de-teste"}
    monkeypatch.setattr(autenticacao, "buscar_por_google_id", lambda _: None)
    monkeypatch.setattr(autenticacao, "buscar_por_email", lambda _: usuario)
    monkeypatch.setattr(autenticacao, "reservar_tentativa", lambda _: True)
    monkeypatch.setattr(autenticacao, "autenticar", lambda *_: usuario)
    monkeypatch.setattr(autenticacao, "limpar_tentativas", lambda _: None)
    chamadas = []

    def vincular(usuario_id, identidade, *, email, senha):
        chamadas.append((usuario_id, identidade, email, senha))
        return vinculado

    monkeypatch.setattr(autenticacao, "vincular_google", vincular)
    with app.test_client() as cliente:
        assert cliente.get(CALLBACK, base_url=HOST).location == VINCULO
        pagina = cliente.get(VINCULO, base_url=HOST)
        formulario = TokenDoFormulario()
        formulario.feed(pagina.get_data(as_text=True))
        assert formulario.token
        sem_token = cliente.post(VINCULO, base_url=HOST, data={"senha": "senha-de-teste"})
        assert sem_token.status_code == 400
        assert not chamadas
        resposta = cliente.post(
            VINCULO, base_url=HOST, headers={"Referer": HOST + VINCULO},
            data={"csrf_token": formulario.token, "senha": "senha-de-teste"},
        )
        assert resposta.location == ("/dashboard" if vinculado else "/login")
        assert chamadas == [(19, "identidade-google", "aluna@example.invalid", "hash-de-teste")]
        with cliente.session_transaction(base_url=HOST) as sessao:
            assert sessao.get("usuario_id") == (19 if vinculado else None)


def test_cadastro_google_concorrente_cria_uma_conta_e_suas_configuracoes(dados_discursivos):
    identidade = uuid4().hex
    email = f"{identidade}@example.invalid"

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            chamadas = [executor.submit(salvar_usuario_google, "Aluna", email, identidade) for _ in range(2)]
        resultados = [chamada.result() for chamada in chamadas]
        ids = [usuario_id for usuario_id in resultados if usuario_id is not None]
        assert len(ids) == 1
        assert buscar_por_google_id(identidade)["id"] == ids[0]
        with conectar() as conexao:
            assert conexao.execute(
                "SELECT COUNT(*) AS total FROM configuracoes_usuario WHERE usuario_id = %s", (ids[0],)
            ).fetchone()["total"] == 1
    finally:
        with conectar() as conexao:
            conexao.execute("DELETE FROM usuarios WHERE google_id = %s", (identidade,))


def test_vinculo_google_nao_substitui_identidade_ou_senha_alterada(dados_discursivos):
    usuario_id = dados_discursivos["usuarios"][0]
    identidade = uuid4().hex
    with conectar() as conexao:
        usuario = conexao.execute(
            "UPDATE usuarios SET senha = %s WHERE id = %s RETURNING email, senha",
            ("hash-atualizado", usuario_id),
        ).fetchone()
    assert not vincular_google(usuario_id, identidade, email=usuario["email"], senha="hash-anterior")
    assert vincular_google(usuario_id, identidade, email=usuario["email"], senha=usuario["senha"])
    assert not vincular_google(usuario_id, uuid4().hex, email=usuario["email"], senha=usuario["senha"])
    assert buscar_por_google_id(identidade)["id"] == usuario_id
