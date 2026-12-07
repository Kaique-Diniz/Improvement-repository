"""Projeção do DTO de token DACL-01, exclusivamente em evidência de MODELO.

P0 não chama tokens.atual(). O futuro adaptador deverá usar esse coletor sem
alterá-lo e acrescentar sessão/AuthenticationId/flags de privilégios verificados.
"""
from tools.aud_cpf_03_dacl01.tokens import Identidade
from .contratos import Codigo, IdentidadeModelo, booleanos, exigir, inteiro


def projetar_identidade(registro, run_id, papel, inicio, fim):
    exigir(type(registro) is IdentidadeModelo)
    exigir(registro.run_id == run_id, Codigo.EXECUCAO)
    exigir(registro.papel == papel and papel in ('A', 'B'))
    booleanos(registro.verificado, registro.thread_impersonando,
              registro.privilegio_especial_habilitado)
    exigir(registro.verificado and not registro.thread_impersonando, Codigo.TOKEN)
    t = registro.token
    exigir(type(t) is Identidade, Codigo.TOKEN)
    booleanos(t.administrador, t.elevado, t.privilegios_especiais, t.primario,
              t.bypass_travessia, t.interativo, t.servico)
    exigir(type(t.sid) is bytes and 8 <= len(t.sid) <= 68, Codigo.TOKEN)
    exigir(t.primario and t.interativo and not (t.administrador or t.elevado
           or t.privilegios_especiais or t.servico or registro.privilegio_especial_habilitado), Codigo.PERFIL)
    inteiro(registro.sessao, 0, 0xFFFFFFFF)
    exigir(type(registro.authentication_id) is tuple and len(registro.authentication_id) == 2)
    for value in registro.authentication_id:
        inteiro(value, 0, 0xFFFFFFFF)
    inteiro(registro.momento)
    exigir(inicio <= registro.momento <= fim, Codigo.TEMPO)
    # Só booleanos e aliases. Nunca SID, nomes, PID, sessão ou AuthenticationId.
    return {'ambiente': 'MODELO', 'papel': papel, 'token_verificado_no_modelo': True,
            'primario': t.primario, 'interativo': t.interativo,
            'bypass_travessia_presente_no_modelo': t.bypass_travessia,
            'correlacao_temporal_somente_no_modelo': True,
            'identidade_real_verificada_por_P0': False}
