"""Sonda estrutural futura: sizeof/alignment/offsets, sem DLL ou API operacional."""
import json
import sys


def relatorio():
    # CPython 3.12 importa kernel32.GetLastError ao inicializar ctypes em Windows.
    # Não iniciar essa importação nesta entrada; registrar limite, sem contorná-lo.
    if sys.platform == 'win32' and 'ctypes' not in sys.modules:
        return {'schema': 'P1PR_ESTRUTURAL@1', 'estado': 'BLOQUEADO',
                'codigo': 'IMPORTACAO_CTYPES_WINDOWS_REQUER_REVISAO',
                'perfil_Windows_observado': False, 'estruturas_correspondem_ao_perfil': False,
                'ctypes_preexistente': False, 'bindings_operacionais_criados_pela_sonda': False,
                'DLLs_do_processo_inventariadas': False, 'interoperabilidade_API_comprovada': False,
                'DACL_efetiva_homologada': False, 'P1B_autorizado': False}
    from .abi import medir, validar_estrutura
    C = sys.modules['ctypes']
    data = medir()
    windows_perfil = (sys.platform == 'win32' and sys.implementation.name == 'cpython'
                      and 'AMD64' in sys.version.upper()
                      and sys.byteorder == 'little' and sys.version_info[:2] == (3, 12)
                      and C.sizeof(C.c_wchar) == 2 and C.sizeof(C.c_void_p) == 8
                      and hasattr(C, 'WINFUNCTYPE'))
    match = validar_estrutura(data)
    return {'schema': 'P1PR_ESTRUTURAL@1', 'perfil': 'WIN64_AMD64',
            'origem': 'MEDICAO_ESTRUTURAL_LOCAL', 'perfil_Windows_observado': windows_perfil,
            'estruturas_correspondem_ao_perfil': match, 'medicoes': data,
            'estado': 'NAO_VALIDADO',
            'codigo': 'ESTRUTURA_WINDOWS_CONFERIDA_SEM_INTEROPERABILIDADE' if windows_perfil and match else 'PERFIL_WINDOWS_NAO_VALIDADO',
            'ctypes_preexistente': sys.platform == 'win32',
            'bindings_operacionais_criados_pela_sonda': False,
            'DLLs_do_processo_inventariadas': False, 'interoperabilidade_API_comprovada': False,
            'DACL_efetiva_homologada': False, 'P1B_autorizado': False}


def main():
    out = relatorio()
    print(json.dumps(out, sort_keys=True))
    # 0 só para correspondência estrutural na plataforma declarada, nunca DACL/API.
    return 0 if out['perfil_Windows_observado'] and out['estruturas_correspondem_ao_perfil'] else 2


if __name__ == '__main__':raise SystemExit(main())
