"""Contratos de modelo, sem autenticar relatos nem abrir arquivos sob conta B."""
ESTADOS = {'APROVADO', 'REPROVADO', 'NAO_VALIDADO', 'BLOQUEADO', 'INCONCLUSIVO'}
CAMPOS = {'ambiente', 'identidades_verificadas', 'identidades_distintas', 'objeto_existente',
          'controle_A_positivo', 'tentativa_B_real', 'erro_win32', 'acesso_B',
          'causas_alternativas_excluidas', 'bytes_preservados', 'correlacao_objeto', 'repetivel'}


class ContratoInvalido(Exception):
    def __init__(self):
        super().__init__('CONTRATO_MODELO_INVALIDO')


def avaliar_modelo(obj):
    if (type(obj) is not dict or set(obj) != CAMPOS or obj['ambiente'] != 'MODELO'
            or type(obj['erro_win32']) is not int or obj['erro_win32'] < 0
            or any(type(v) is not bool for k, v in obj.items() if k not in ('ambiente', 'erro_win32'))):
        raise ContratoInvalido()
    if not obj['identidades_verificadas'] or not obj['identidades_distintas']:
        code = 'IDENTIDADES_DISTINTAS_NAO_COMPROVADAS'
    elif not obj['objeto_existente'] or not obj['controle_A_positivo'] or not obj['correlacao_objeto']:
        code = 'OBJETO_OU_CONTROLE_POSITIVO_INSUFICIENTE'
    elif not obj['tentativa_B_real']:
        code = 'TENTATIVA_REAL_B_AUSENTE'
    elif obj['acesso_B']:
        code = 'ACESSO_B_CONTRARIA_POLITICA_PROPOSTA'
    elif obj['erro_win32'] != 5 or not obj['causas_alternativas_excluidas']:
        code = 'NEGACAO_NAO_DISTINGUIDA_DE_OUTRAS_CAUSAS'
    elif not obj['bytes_preservados'] or not obj['repetivel']:
        code = 'INTEGRIDADE_OU_REPETIBILIDADE_INSUFICIENTE'
    else:
        code = 'CRITERIOS_COERENTES_SOMENTE_NO_MODELO'
    return {'schema': 'DACL01_MODELO@1', 'estado': 'NAO_VALIDADO', 'codigo': code,
            'ambiente': 'MODELO', 'comprova_isolamento': False, 'portao_B_autorizado': False}


def comparar_sids_no_modelo(a, b):
    if any(type(value) is not bytes or not 8 <= len(value) <= 68 for value in (a, b)):
        raise ContratoInvalido()
    return {'ambiente': 'MODELO', 'identidades_distintas': a != b,
            'comprova_isolamento': False, 'portao_B_autorizado': False}
