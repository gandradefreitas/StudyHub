from database.resultados_repository import obter_segundos_provas

from database.estudos_repository import (
    obter_total_segundos,
    obter_ou_iniciar_estudo,
    obter_estudo_ativo,
    finalizar_estudo,
    registrar_atividade_estudo,
)

def iniciar_estudo_service(usuario_id):
    estudo, iniciado = obter_ou_iniciar_estudo(usuario_id)
    if not iniciado:
        return False, "Já existe uma sessão de estudo ativa.", estudo
    return True, "Sessão de estudo iniciada.", estudo


def obter_estudo_ativo_service(usuario_id):

    return obter_estudo_ativo(usuario_id)


def obter_horas_estudadas(usuario_id):

    segundos_estudos = obter_total_segundos(
        usuario_id
    )

    segundos_provas = obter_segundos_provas(
        usuario_id
    )

    segundos = (
        segundos_estudos +
        segundos_provas
    )

    horas = segundos // 3600

    minutos = (
        segundos % 3600
    ) // 60

    return f"{horas}h {minutos}min"


def finalizar_estudo_service(usuario_id, *, manual=True):
    if not finalizar_estudo(usuario_id, manual=manual):
        return False, "Nenhuma sessão de estudo ativa encontrada."
    return True, "Sessão de estudo finalizada."


def formatar_duracao(segundos):

    segundos = int(
        segundos or 0
    )

    horas = segundos // 3600

    minutos = (
        segundos % 3600
    ) // 60

    if horas > 0 and minutos > 0:

        return f"{horas}h {minutos}min"

    if horas > 0:

        return f"{horas}h"

    return f"{minutos}min"

def iniciar_estudo_automatico_service(usuario_id):
    """Inicia uma sessão automática ou recupera uma já existente."""
    estudo, iniciado = obter_ou_iniciar_estudo(usuario_id)
    mensagem = "Sessão de estudo iniciada." if iniciado else "Sessão de estudo recuperada."
    return True, mensagem, estudo


def registrar_atividade_estudo_service(usuario_id, tipo_evento):
    """
    Registra uma interação ou um heartbeat do cronômetro.
    """

    return registrar_atividade_estudo(
        usuario_id,
        tipo_evento,
    )


def finalizar_estudo_automatico_service(usuario_id):
    return finalizar_estudo_service(usuario_id, manual=False)
