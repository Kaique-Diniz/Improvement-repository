"""ABI-02 em modelos; não executa Windows nem API operacional."""
import ast
from copy import deepcopy
import ctypes as C
from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace
import pytest

from . import layout, sonda
from .sonda import Ambiente, sondar

WIN = Ambiente('win32', 'cpython', (3, 12), True, True, (10, 0, 26100, 1))
FLAGS = ('interoperabilidade_API_comprovada', 'DACL_efetiva_homologada',
         'P1B_autorizado', 'ensaio_real_AB_executado')


def ctypes_windows_modelo(**changes):
    # Tipos/memória do host, wchar16 artificial. Não é ABI Windows executada.
    return SimpleNamespace(**({name: getattr(C, name) for name in
        ('c_uint32', 'c_int32', 'c_ubyte', 'c_uint16', 'c_void_p', 'c_uint64',
         'c_int64', 'Structure', 'POINTER', 'sizeof', 'alignment')} |
        {'c_wchar': C.c_uint16} | changes))


def executar(ctx=WIN, c=None):
    calls = []
    def importar(name):
        calls.append(name)
        return ctypes_windows_modelo() if c is None else c
    out = sondar(_ambiente=ctx, _importador=importar)
    assert out['origem'] == 'MODELO'
    assert all(out[k] is False for k in FLAGS)
    assert out['correspondencia_estrutural_na_plataforma'] is False
    return out, calls


def test_importacao_controlada_explicita_e_modelo_nao_e_windows():
    out, calls = executar()
    assert calls == ['ctypes']
    assert out['ctypes_importacao_solicitada'] and out['ctypes_importacao_concluida']
    assert out['layouts_modelados_correspondem'] is True
    assert out['estado'] == 'NAO_VALIDADO'
    assert out['inicializacao_padrao_ctypes_pode_referenciar_kernel32_GetLastError'] is True
    assert out['bindings_operacionais_criados_pela_sonda'] is False
    assert out['DLLs_adicionais_solicitadas_deliberadamente_pela_sonda'] is False


@pytest.mark.parametrize('changes,code', [
    ({'amd64_declarado_no_processo': False}, 'ARQUITETURA_PROCESSO_NAO_SUPORTADA'),
    ({'little_endian': False}, 'ARQUITETURA_PROCESSO_NAO_SUPORTADA'),
    ({'plataforma': 'linux'}, 'WINDOWS_NAO_DISPONIVEL'),
    ({'windows': (10, 0, 19045, 1)}, 'WINDOWS_WORKSTATION_ALVO_NAO_SUPORTADO'),
    ({'windows': (10, 0, 26100, 3)}, 'WINDOWS_WORKSTATION_ALVO_NAO_SUPORTADO'),
    ({'windows': (6, 3, 9600, 1)}, 'WINDOWS_WORKSTATION_ALVO_NAO_SUPORTADO'),
    ({'windows': None}, 'VERSAO_WINDOWS_NAO_VERIFICADA'),
    ({'windows': (10, 0, True, 1)}, 'VERSAO_WINDOWS_NAO_VERIFICADA'),
    ({'python': (3, 13)}, 'CPYTHON_312_OBRIGATORIO'),
    ({'implementacao': 'pypy'}, 'CPYTHON_312_OBRIGATORIO'),
    ({'amd64_declarado_no_processo': 1}, 'AMBIENTE_NAO_VERIFICADO'),
    ({'python': (True, 12)}, 'AMBIENTE_NAO_VERIFICADO'),
])
def test_perfil_incorreto_bloqueia_antes_de_importar_ctypes(changes, code):
    out, calls = executar(replace(WIN, **changes))
    assert out['estado'] == 'BLOQUEADO' and out['codigo'] == code
    assert calls == [] and not out['ctypes_importacao_solicitada']


@pytest.mark.parametrize('error', [ImportError('DADO_PRIVADO'), OSError('CAMINHO_PRIVADO'),
                                 RuntimeError('TOKEN_PRIVADO')])
def test_falha_de_importacao_nao_divulga_detalhes(error):
    def importar(name):
        assert name == 'ctypes'
        raise error
    out = sondar(_ambiente=WIN, _importador=importar)
    assert out['codigo'] == 'CTYPES_IMPORTACAO_FALHOU'
    assert out['ctypes_importacao_solicitada'] is True
    assert out['ctypes_importacao_concluida'] is False
    assert 'PRIVADO' not in json.dumps(out)
    assert all(out[k] is False for k in FLAGS)


def test_falha_de_ambiente_nao_tenta_importacao(monkeypatch):
    def falhar():raise OSError('CAMINHO_PRIVADO')
    monkeypatch.setattr(sonda, 'ambiente_atual', falhar)
    out = sondar(_importador=lambda n: pytest.fail('IMPORTACAO_INDEVIDA'))
    assert out['codigo'] == 'AMBIENTE_NAO_VERIFICADO'
    assert 'CAMINHO_PRIVADO' not in json.dumps(out)


def test_resultado_de_importacao_incompleto_e_recusado():
    out, calls = executar(c=SimpleNamespace())
    assert out['codigo'] == 'CTYPES_OBSERVACAO_ESTRUTURAL_FALHOU'
    assert 'medicoes' not in out and calls == ['ctypes']


def test_medicao_privada_de_tipo_errado_nao_e_publicada():
    c = ctypes_windows_modelo(sizeof=lambda t: 'SENTINELA_PRIVADA')
    out, _ = executar(c=c)
    assert out['codigo'] == 'CTYPES_OBSERVACAO_ESTRUTURAL_FALHOU'
    assert 'SENTINELA_PRIVADA' not in json.dumps(out)


@pytest.mark.parametrize('field,value', [('HANDLE', 4), ('DWORD', 8), ('BOOL', 1),
                                        ('BOOLEAN', 4), ('WCHAR_SDK', 4)])
def test_largura_de_tipo_divergente_nao_corresponde(field, value):
    data = layout.medir(C)
    assert layout.validar(data)
    data['larguras'][field] = value
    assert not layout.validar(data)


@pytest.mark.parametrize('name,field', [('FILE_ID_INFO', 'FileId'), ('FILE_STANDARD_INFO', 'Directory'),
                                      ('TOKEN_STATISTICS', 'AuthenticationId')])
def test_offset_divergente_e_detectado(name, field):
    data = layout.medir(C);data['estruturas'][name]['offsets'][field] += 1
    assert not layout.validar(data)


@pytest.mark.parametrize('name,key,value', [('FILE_ID_128', 'tamanho', 8),
    ('FILE_STANDARD_INFO', 'tamanho', 32), ('TOKEN_STATISTICS', 'alinhamento', 4),
    ('FILE_BASIC_INFO', 'tamanho', True)])
def test_tamanho_alinhamento_ou_tipo_incorreto_nao_e_aceito(name, key, value):
    data = layout.medir(C);data['estruturas'][name][key] = value
    assert not layout.validar(data)


def test_medicao_incorreta_pelo_backend_e_divergencia_nao_sucesso():
    def tamanho(t):
        return 8 if t.__name__ == 'FILE_ID_128' else C.sizeof(t)
    out, _ = executar(c=ctypes_windows_modelo(sizeof=tamanho))
    assert out['codigo'] == 'LAYOUT_ABI_DIVERGENTE'
    assert out['estado'] == 'DIVERGENCIA_ESTRUTURAL'


def test_wchar_do_host_precisa_ser_de_dois_bytes_no_perfil_windows_modelado():
    out, _ = executar(c=ctypes_windows_modelo(c_wchar=C.c_uint32))
    assert out['estado'] == 'DIVERGENCIA_ESTRUTURAL'
    assert out['medicoes']['wchar_ctypes_host_bytes'] == 4


@pytest.mark.parametrize('field', ['DWORD_sem_sinal', 'BOOL_com_sinal', 'LONG_com_sinal'])
def test_signedness_incompativel_nao_e_aceito(field):
    data = layout.medir(C);data[field] = False
    assert not layout.validar(data)


def test_larguras_alinhamentos_offsets_e_unicode_no_host_sao_apenas_modelo():
    data = layout.medir(C)
    assert layout.validar(data)
    assert data['larguras']['WCHAR_SDK'] == 2
    assert data['larguras']['PWSTR'] == data['larguras']['HANDLE'] == 8
    assert data['estruturas']['FILE_ID_INFO']['tamanho'] == 24
    assert data['estruturas']['FILE_STANDARD_INFO']['offsets']['DeletePending'] == 20
    assert data['estruturas']['FILE_STANDARD_INFO']['offsets']['Directory'] == 21
    assert data['estruturas']['TOKEN_STATISTICS']['tamanho'] == 56


def test_guarda_historica_p1pr_permanece_bloqueando_windows_sem_ctypes(monkeypatch):
    from tools.aud_cpf_03_dacl02_p1pr import sonda_estrutural as antiga
    monkeypatch.setattr(antiga, 'sys', SimpleNamespace(platform='win32', modules={}))
    old = antiga.relatorio()
    assert old['estado'] == 'BLOQUEADO'
    assert old['codigo'] == 'IMPORTACAO_CTYPES_WINDOWS_REQUER_REVISAO'
    new, calls = executar()
    assert new['ctypes_importacao_concluida'] is True and calls == ['ctypes']
    assert antiga.relatorio()['codigo'] == 'IMPORTACAO_CTYPES_WINDOWS_REQUER_REVISAO'


def test_nenhuma_operacao_extra_dll_funcao_file_token_ou_dacl_e_acessada(monkeypatch):
    import builtins, subprocess
    def negar(*a, **kw):raise AssertionError('OPERACAO_FORA_DO_ESCOPO')
    for name in ('WinDLL', 'CDLL', 'PyDLL', 'OleDLL'):
        monkeypatch.setattr(C, name, negar, raising=False)
    monkeypatch.setattr(C, 'windll', SimpleNamespace(__getattr__=negar), raising=False)
    monkeypatch.setattr(subprocess, 'Popen', negar)
    monkeypatch.setattr(builtins, 'open', negar)
    out, calls = executar(c=ctypes_windows_modelo())
    assert out['layouts_modelados_correspondem'] is True and calls == ['ctypes']
    with pytest.raises(RuntimeError, match='OPERACAO_FORA_DO_ESCOPO_ABI02'):
        sonda.operacao_real('C:/ALVO_PRIVADO', ativo=True, autorizar=True)


def test_ast_nao_contem_chamada_a_funcoes_operacionais_ou_resolvedores():
    forbidden = {'CreateFileW', 'ReadFile', 'GetTokenInformation', 'GetSecurityInfo',
                 'SetNamedSecurityInfoW', 'WinDLL', 'CDLL', 'OleDLL', 'PyDLL', 'LoadLibrary'}
    for name in ('layout.py', 'sonda.py', '__main__.py'):
        tree = ast.parse((Path(__file__).parent/name).read_text())
        calls = [n.func for n in ast.walk(tree) if isinstance(n, ast.Call)]
        assert not any((isinstance(f, ast.Name) and f.id in forbidden)
                       or (isinstance(f, ast.Attribute) and f.attr in forbidden) for f in calls)


@pytest.mark.parametrize('argv,code', [
    (['--ativo'], 'ARGUMENTOS_INVALIDOS'),
    (['--caminho', 'C:/PRIVADO'], 'ARGUMENTOS_INVALIDOS'),
    (['--dll', 'kernel32'], 'ARGUMENTOS_INVALIDOS'),
    (['--token'], 'ARGUMENTOS_INVALIDOS'),
    (['--modelo-estrutural'], 'MODELO_ESTRUTURAL_NAO_VALIDA_WINDOWS'),
    ([], 'WINDOWS_NAO_DISPONIVEL'),
])
def test_cli_apenas_estrutura_nunca_ativa_ensaio_real(argv, code, capsys, monkeypatch):
    from .__main__ import main
    monkeypatch.setattr(sonda, 'ambiente_atual', lambda: Ambiente('linux', 'cpython', (3, 12), False, True, None))
    assert main(argv) == 2
    r = capsys.readouterr();out = json.loads(r.out)
    assert r.err == '' and out['codigo'] == code
    assert 'C:/PRIVADO' not in r.out
    assert all(out[k] is False for k in FLAGS)


def test_toda_saida_modelada_mantem_os_quatro_bloqueios():
    scenarios = [executar()[0], executar(replace(WIN, amd64_declarado_no_processo=False))[0],
                 executar(c=SimpleNamespace())[0]]
    for out in scenarios:
        assert all(out[k] is False for k in FLAGS)
        assert out['correspondencia_estrutural_na_plataforma'] is False


def test_fluxo_windows_simulado_sucesso_so_estrutural_preserva_quatro_flags(monkeypatch, capsys):
    # Ambiente e importador substituídos no teste, sem observação Windows real.
    from .__main__ import main
    names = []
    def importar(name):
        names.append(name)
        return ctypes_windows_modelo()
    monkeypatch.setattr(sonda, 'ambiente_atual', lambda: WIN)
    monkeypatch.setattr(sonda, 'importlib', SimpleNamespace(import_module=importar))
    assert main([]) == 0
    out = json.loads(capsys.readouterr().out)
    assert names == ['ctypes'] and out['estado'] == 'CORRESPONDENCIA_ESTRUTURAL'
    assert out['correspondencia_estrutural_na_plataforma'] is True
    assert all(out[k] is False for k in FLAGS)


def test_default_modulo_sonda_nao_importa_ctypes_no_topo():
    tree = ast.parse((Path(__file__).parent/'sonda.py').read_text())
    assert not any(isinstance(n, ast.Import) and any(a.name == 'ctypes' for a in n.names) for n in tree.body)
    assert not any(isinstance(n, ast.ImportFrom) and n.module == 'ctypes' for n in tree.body)


def test_ler_ambiente_win_modelado_so_usa_metadados_basicos(monkeypatch):
    calls = []
    def versao():
        calls.append('versao')
        return SimpleNamespace(major=10, minor=0, build=26100, product_type=1)
    fake = SimpleNamespace(platform='win32', implementation=SimpleNamespace(name='cpython'),
        version_info=(3, 12, 10), version='MODELO 64 bit (AMD64)', byteorder='little', getwindowsversion=versao)
    monkeypatch.setattr(sonda, 'sys', fake)
    assert sonda.ambiente_atual() == WIN and calls == ['versao']
