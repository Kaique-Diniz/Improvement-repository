"""Inventário nativo separado de autorização; não altera ACLs nem políticas."""
import os

from tools.exp04_win import ntfs_native


class EvidenciaInsuficiente(Exception):
    pass


def inventariar(arquivo):
    if os.name != 'nt':
        raise EvidenciaInsuficiente('WINDOWS_REAL_NAO_DISPONIVEL')
    try:
        obj = ntfs_native.coletar(arquivo)
    except ntfs_native.FalhaNativa as error:
        raise EvidenciaInsuficiente(str(error)) from None
    except Exception:
        raise EvidenciaInsuficiente('SONDA_NTFS_INDISPONIVEL') from None
    keys = {'schema', 'sistema_arquivos', 'arquivo_herda_dacl', 'pasta_herda_dacl',
            'quantidade_regras', 'regras_amplas_permitindo_leitura', 'regras_nao_resolvidas',
            'acesso_outro_usuario_testado', 'dacl_efetiva_homologada',
            'politica_integrada_ao_escritor', 'codigo'}
    bools = ('arquivo_herda_dacl', 'pasta_herda_dacl', 'acesso_outro_usuario_testado',
             'dacl_efetiva_homologada', 'politica_integrada_ao_escritor')
    nums = ('quantidade_regras', 'regras_amplas_permitindo_leitura', 'regras_nao_resolvidas')
    if (not isinstance(obj, dict) or set(obj) != keys or obj['schema'] != 'EXP04_WIN_NTFS@1'
            or obj['codigo'] != 'DACL_WINDOWS_NAO_VALIDADA'
            or obj['sistema_arquivos'] not in ('NTFS', 'ReFS', 'FAT', 'FAT32', 'exFAT')
            or any(type(obj[k]) is not bool for k in bools)
            or any(type(obj[k]) is not int or obj[k] < 0 for k in nums)
            or any(obj[k] for k in ('acesso_outro_usuario_testado', 'dacl_efetiva_homologada',
                                    'politica_integrada_ao_escritor'))):
        raise EvidenciaInsuficiente('SONDA_RESULTADO_INVALIDO')
    return obj
