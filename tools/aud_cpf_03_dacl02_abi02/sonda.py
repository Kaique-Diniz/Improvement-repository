"""Importação explícita de ctypes só para sizeof/alignment/offsets.

A inicialização padrão CPython pode referenciar kernel32.GetLastError. A sonda
não resolve funções Win32 nem solicita DLL adicional ou handle operacional.
"""
from dataclasses import dataclass
import importlib
import sys
from .layout import medir, validar


@dataclass(frozen=True, repr=False)
class Ambiente:
    plataforma: str
    implementacao: str
    python: tuple
    amd64_declarado_no_processo: bool
    little_endian: bool
    windows: tuple | None  # major, minor, build, product_type (metadado do processo).


def ambiente_atual():
    win = None
    if sys.platform == 'win32':
        v = sys.getwindowsversion()
        win = (v.major, v.minor, v.build, v.product_type)
    return Ambiente(sys.platform, sys.implementation.name, tuple(sys.version_info[:2]),
                    'AMD64' in sys.version.upper(), sys.byteorder == 'little', win)


def saida(codigo, estado='BLOQUEADO', origem='OBSERVACAO_LOCAL'):
    return {'schema': 'DACL02_ABI02@1', 'perfil_alvo': 'CPYTHON312_WINDOWS11_AMD64',
            'estado': estado, 'codigo': codigo, 'origem': origem,
            'correspondencia_estrutural_na_plataforma': False,
            'interoperabilidade_API_comprovada': False, 'DACL_efetiva_homologada': False,
            'P1B_autorizado': False, 'ensaio_real_AB_executado': False,
            'bindings_operacionais_criados_pela_sonda': False,
            'DLLs_adicionais_solicitadas_deliberadamente_pela_sonda': False,
            'DLLs_do_processo_inventariadas': False, 'ctypes_importacao_solicitada': False,
            'ctypes_importacao_concluida': False}


def _perfil(ctx, modelo_host):
    if type(ctx) is not Ambiente:return 'AMBIENTE_NAO_VERIFICADO'
    if (type(ctx.plataforma) is not str or type(ctx.implementacao) is not str
            or type(ctx.python) is not tuple or len(ctx.python) != 2
            or any(type(v) is not int for v in ctx.python)
            or type(ctx.amd64_declarado_no_processo) is not bool or type(ctx.little_endian) is not bool):
        return 'AMBIENTE_NAO_VERIFICADO'
    if ctx.implementacao != 'cpython' or ctx.python != (3, 12):return 'CPYTHON_312_OBRIGATORIO'
    if modelo_host:return None
    if ctx.plataforma != 'win32':return 'WINDOWS_NAO_DISPONIVEL'
    if not ctx.amd64_declarado_no_processo or not ctx.little_endian:return 'ARQUITETURA_PROCESSO_NAO_SUPORTADA'
    w = ctx.windows
    if type(w) is not tuple or len(w) != 4 or any(type(v) is not int or v < 0 for v in w):return 'VERSAO_WINDOWS_NAO_VERIFICADA'
    if w[0:2] != (10, 0) or w[2] < 22000 or w[3] != 1:return 'WINDOWS_WORKSTATION_ALVO_NAO_SUPORTADO'
    return None


def sondar(*, modelo_estrutural=False, _ambiente=None, _importador=None):
    # Qualquer dependência injetada é explicitamente MODELO, nunca observação real.
    simulado = modelo_estrutural or _ambiente is not None or _importador is not None
    out = saida('AMBIENTE_NAO_VERIFICADO', origem='MODELO' if simulado else 'OBSERVACAO_LOCAL')
    try:
        if type(modelo_estrutural) is not bool:return out
        ctx = ambiente_atual() if _ambiente is None else _ambiente
        erro = _perfil(ctx, modelo_estrutural)
        if erro:
            out['codigo'] = erro
            return out
    except Exception:
        return out
    out['ctypes_preexistente_no_processo'] = 'ctypes' in sys.modules
    out['ctypes_importacao_solicitada'] = True
    out['inicializacao_padrao_ctypes_pode_referenciar_kernel32_GetLastError'] = ctx.plataforma == 'win32'
    try:
        # Único nome importável nesta etapa. Nenhum WinDLL/CDLL/LoadLibrary manual.
        c = importlib.import_module('ctypes') if _importador is None else _importador('ctypes')
        out['ctypes_importacao_concluida'] = True
    except Exception:
        out['codigo'] = 'CTYPES_IMPORTACAO_FALHOU'
        return out
    try:
        d = medir(c)
        match = validar(d)
        out.update(medicoes=d, layouts_modelados_correspondem=match)
        if not match or (ctx.plataforma == 'win32' and d['wchar_ctypes_host_bytes'] != 2):
            out.update(estado='DIVERGENCIA_ESTRUTURAL', codigo='LAYOUT_ABI_DIVERGENTE')
        elif simulado:
            out.update(estado='NAO_VALIDADO', codigo='MODELO_ESTRUTURAL_NAO_VALIDA_WINDOWS')
        elif match and d['wchar_ctypes_host_bytes'] == 2:
            out.update(estado='CORRESPONDENCIA_ESTRUTURAL', codigo='ABI_WINDOWS_X64_CORRESPONDENTE',
                       correspondencia_estrutural_na_plataforma=True,
                       Windows_build_relatado=ctx.windows[2], produto_relatado_workstation=True)
        else:
            out.update(estado='DIVERGENCIA_ESTRUTURAL', codigo='LAYOUT_ABI_DIVERGENTE')
    except Exception:
        out['codigo'] = 'CTYPES_OBSERVACAO_ESTRUTURAL_FALHOU'
    return out


def operacao_real(*args, **kwargs):
    raise RuntimeError('OPERACAO_FORA_DO_ESCOPO_ABI02')
