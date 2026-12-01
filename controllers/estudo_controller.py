from services.estudo_service import (
    iniciar_estudo_service,
    finalizar_estudo_service,
    obter_estudo_ativo_service,
    obter_horas_estudadas,
    iniciar_estudo_automatico_service,
    registrar_atividade_estudo_service,
    finalizar_estudo_automatico_service,
)


def obter_estudo_ativo_controller(usuario_id):
    return obter_estudo_ativo_service(usuario_id)


def iniciar_estudo_controller(usuario_id, *, com_estudo=False):
    resultado = iniciar_estudo_service(usuario_id)
    return resultado if com_estudo else resultado[:2]


def finalizar_estudo_controller(usuario_id):
    return finalizar_estudo_service(usuario_id)


def obter_horas_estudadas_controller(usuario_id):
    return obter_horas_estudadas(usuario_id)


def iniciar_estudo_automatico_controller(usuario_id):
    return iniciar_estudo_automatico_service(usuario_id)


def registrar_atividade_estudo_controller(usuario_id, tipo_evento):
    return registrar_atividade_estudo_service(
        usuario_id,
        tipo_evento,
    )


def finalizar_estudo_automatico_controller(usuario_id):
    return finalizar_estudo_automatico_service(usuario_id)