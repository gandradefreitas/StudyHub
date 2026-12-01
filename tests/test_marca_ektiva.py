from unittest.mock import Mock
from xml.etree import ElementTree

import pytest

from controllers.web import autenticacao_controller
from tests.app_de_teste import app


@pytest.mark.parametrize("host", ["ektiva.com.br", "studyhub-48md.onrender.com"])
def test_marca_publica_e_callback_por_dominio(host, monkeypatch):
    simular_google = Mock()
    simular_google.authorize_redirect.return_value = "redirecionamento"
    monkeypatch.setattr(autenticacao_controller, "google", simular_google)
    endereco = f"https://{host}"
    with app.test_client() as cliente:
        login = cliente.get("/login?origem=teste", base_url=endereco).get_data(as_text=True)
        assert "Login | Ektiva" in login
        assert 'content="Ektiva"' in login
        assert 'property="og:url" content="' + f"{endereco}/login" + '"' in login
        assert "/static/imagens/ektiva-og-image.png" in login
        assert "/static/imagens/ektiva-icon.svg" in login
        icone = cliente.get("/static/imagens/ektiva-icon.svg", base_url=endereco)
        assert icone.status_code == 200
        assert icone.mimetype == "image/svg+xml"

        assert cliente.get("/login/google", base_url=endereco).status_code == 200
        simular_google.authorize_redirect.assert_called_once_with(
            f"{endereco}/login/google/callback"
        )

        robots = cliente.get("/robots.txt", base_url=endereco).get_data(as_text=True)
        assert "Sitemap: https://ektiva.com.br/sitemap.xml" in robots
        sitemap = ElementTree.fromstring(cliente.get("/sitemap.xml", base_url=endereco).data)
        localizacoes = sitemap.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")
        assert {local.text for local in localizacoes} == {
            endereco + "/", endereco + "/login", endereco + "/cadastro",
        }
