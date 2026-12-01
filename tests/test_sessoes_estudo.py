from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier

import pytest

from database.conexao import conectar
from services.estudo_service import (
    finalizar_estudo_automatico_service,
    finalizar_estudo_service,
    iniciar_estudo_automatico_service,
    iniciar_estudo_service,
)


@pytest.fixture
def usuario_estudo(dados_discursivos):
    usuario_id = dados_discursivos["usuarios"][0]
    try:
        yield usuario_id
    finally:
        with conectar() as conexao:
            conexao.execute("DELETE FROM estudos WHERE usuario_id = %s", (usuario_id,))


def test_inicios_simultaneos_compartilham_uma_sessao(usuario_estudo):
    barreira = Barrier(4, timeout=10)

    def iniciar(servico):
        barreira.wait()
        return servico(usuario_estudo)

    inicios = [iniciar_estudo_service, iniciar_estudo_automatico_service] * 2
    with ThreadPoolExecutor(max_workers=len(inicios)) as executor:
        resultados = list(executor.map(iniciar, inicios))

    assert len({estudo["id"] for _, _, estudo in resultados}) == 1
    assert sum(mensagem == "Sessão de estudo iniciada." for _, mensagem, _ in resultados) == 1
    assert finalizar_estudo_service(usuario_estudo)[0]
    assert not finalizar_estudo_service(usuario_estudo)[0]


@pytest.mark.parametrize("finalizar", [finalizar_estudo_service, finalizar_estudo_automatico_service])
def test_finalizacao_preserva_tempo_acumulado_em_sessao_pausada(usuario_estudo, finalizar):
    _, _, estudo = iniciar_estudo_automatico_service(usuario_estudo)
    with conectar() as conexao:
        conexao.execute("""
            UPDATE estudos
            SET inicio = %s, duracao = 90, inicio_segmento = NULL
            WHERE id = %s
        """, (datetime.now() - timedelta(hours=1), estudo["id"]))

    assert finalizar(usuario_estudo)[0]
    with conectar() as conexao:
        salvo = conexao.execute(
            "SELECT ativa, duracao FROM estudos WHERE id = %s", (estudo["id"],)
        ).fetchone()
    assert salvo == {"ativa": 0, "duracao": 90}


def test_finalizacao_manual_preserva_tempo_corrido(usuario_estudo):
    _, _, estudo = iniciar_estudo_service(usuario_estudo)
    with conectar() as conexao:
        inicio = datetime.now() - timedelta(minutes=20)
        conexao.execute("""
            UPDATE estudos
            SET inicio = %s, inicio_segmento = %s, ultima_atividade = %s
            WHERE id = %s
        """, (inicio, inicio, inicio, estudo["id"]))

    assert finalizar_estudo_service(usuario_estudo)[0]
    with conectar() as conexao:
        salvo = conexao.execute(
            "SELECT ativa, duracao FROM estudos WHERE id = %s", (estudo["id"],)
        ).fetchone()
    assert salvo["ativa"] == 0
    assert salvo["duracao"] >= 20 * 60
