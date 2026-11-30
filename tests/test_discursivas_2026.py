from html import escape
from pathlib import Path
import re

import pytest

from controllers.prova_discursiva_controller import carregar_prova_ita_segunda_fase
from database.respostas_discursivas_repository import (
    obter_tentativa_discursiva_por_id,
    reivindicar_correcao_discursiva,
)
from services import correcao_por_resposta_final
from tests.test_notas import app_de_teste
from worker_correcao_discursiva import processar_discursiva


@pytest.mark.parametrize("disciplina,nota_primeiro_item", [
    ("matematica", 10),
    ("fisica", 3.33),
    ("quimica", 3.33),
])
def test_gabarito_ita_2026_e_fluxo_da_correcao(
    app_de_teste, dados_discursivos, monkeypatch, disciplina, nota_primeiro_item,
):
    usuario, outro = dados_discursivos["usuarios"]
    prova = carregar_prova_ita_segunda_fase(disciplina, ano=2026)
    assert [q.numero for q in prova.questoes] == list(range(1, 11))
    assert sum(i.valor for q in prova.questoes for i in q.itens) == pytest.approx(100)
    static = Path(__file__).resolve().parents[1] / "static"
    for questao in prova.questoes:
        assert questao.enunciado and "recorte" not in questao.enunciado
        if questao.imagem:
            assert questao.imagem.startswith("https://res.cloudinary.com/") or (static / questao.imagem).is_file()
        assert all(i.resposta_esperada and i.resolucao_referencia for i in questao.itens)

    def sem_chamada_externa(_):
        pytest.fail("Respostas idênticas ao gabarito ou em branco são corrigidas localmente.")

    monkeypatch.setattr(correcao_por_resposta_final, "gerar_correcao", sem_chamada_externa)
    gabarito = {(q.numero, i.letra): i.resposta_esperada for q in prova.questoes for i in q.itens}
    pacote = correcao_por_resposta_final.corrigir_tentativa_resposta_final(
        1, gabarito, disciplina, ano=2026,
    )
    assert pacote["status"] == "corrigida"
    assert pacote["nota"] == pytest.approx(100)

    resposta = next(iter(gabarito.values()))
    campo = {"resposta_1_1": resposta}
    base = f"/provas/ita/2026/segunda-fase/{disciplina}"
    with app_de_teste.test_client() as cliente:
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = usuario
        primeira = cliente.get(base).get_data(as_text=True)
        assert f'action="{base}/salvar"' in primeira
        assert f'formaction="{base}/finalizar"' in primeira
        assert "Enunciado original e figuras" not in primeira
        assert escape(prova.questoes[0].enunciado).replace("&#x27;", "&#39;").replace("&quot;", "&#34;") in primeira
        assert escape(resposta) not in primeira
        tentativa = int(re.search(r'name="tentativa_id"\s+value="(\d+)"', primeira).group(1))
        assert cliente.post(base + "/salvar", data={"tentativa_id": tentativa, **campo},
                            headers={"X-Requested-With":"XMLHttpRequest"}).json == {"status":"ok"}
        revisita = cliente.get(base).get_data(as_text=True)
        assert escape(resposta) in revisita
        cruzada = cliente.post(base.replace("/2026/", "/2025/") + "/salvar",
                               data={"tentativa_id": tentativa, **campo},
                               headers={"X-Requested-With":"XMLHttpRequest"})
        assert cruzada.status_code == 400
        fim = cliente.post(base + "/finalizar", data={"tentativa_id": tentativa})
        assert fim.status_code == 302
        assert fim.location.endswith(f"/provas/ita/2026/segunda-fase/resultado/{tentativa}")
        assert cliente.get(fim.location.replace("/2026/", "/2025/")).status_code == 404
        reserva = reivindicar_correcao_discursiva(tentativa, usuario)
        assert reserva["ano"] == 2026
        processar_discursiva(reserva)
        salva = obter_tentativa_discursiva_por_id(tentativa, usuario)
        assert salva["status"] == "corrigida"
        assert salva["nota_total"] == pytest.approx(nota_primeiro_item)
        assert salva["nota_maxima"] == pytest.approx(100)
        resultado = cliente.get(fim.location).get_data(as_text=True)
        assert escape(resposta) in resultado
        assert "Resposta final correta." in resultado
        assert "Resposta final incorreta." in resultado
        assert 'href="/provas/ita/2026/segunda-fase"' in resultado
        assert "ITA 2026" in cliente.get("/provas/historico").get_data(as_text=True)
        assert "ITA 2026" in cliente.get("/notas").get_data(as_text=True)
        with cliente.session_transaction() as sessao:
            sessao["usuario_id"] = outro
        assert cliente.get(fim.location).status_code == 404
