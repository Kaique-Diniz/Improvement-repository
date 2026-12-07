"""Contratos estruturais e direitos em MODELO; não resolve interoperabilidade real."""
from copy import deepcopy
from dataclasses import replace
import ctypes as C
import pytest

from . import abi
from .direitos import ObservadorModelo, ProvaModelo, avaliar_separacao, metadata_basic_modelo
from tools.aud_cpf_03_dacl02.coordenador import CONTEUDO


def test_layouts_modelados_e_offsets_explicitos_correspondem_no_host():
    assert abi.validar_estrutura(abi.medir())
    assert C.sizeof(abi.BOOLEAN) == 1 and C.sizeof(abi.BOOL) == 4
    assert abi.PWSTR._type_ is abi.WCHAR and C.sizeof(abi.PWSTR._type_) == 2
    assert abi.P_DWORD._type_ is abi.DWORD
    assert abi.ENUMS == {'FileBasicInfo': 0, 'FileStandardInfo': 1, 'FileIdInfo': 18,
                        'TokenUser': 1, 'TokenPrivileges': 3, 'TokenStatistics': 10, 'TokenSessionId': 12}


@pytest.mark.parametrize('name,value', [('DWORD', 8), ('BOOL', 1), ('BOOLEAN', 4),
    ('HANDLE', 4), ('WCHAR_SDK', 4), ('BOOL', True)])
def test_larguras_incompativeis_sao_recusadas(name, value):
    data = abi.medir();data['larguras'][name] = value
    assert not abi.validar_estrutura(data)


@pytest.mark.parametrize('name,index,value', [('FILE_ID_128', 0, 8), ('FILE_ID_INFO', 1, 4),
    ('FILE_STANDARD_INFO', 0, 32), ('LUID', 0, 16), ('TOKEN_STATISTICS', 1, 1)])
def test_tamanho_alinhamento_e_boolean_como_bool_divergentes(name, index, value):
    data = abi.medir();row = list(data['estruturas'][name]);row[index] = value
    data['estruturas'][name] = tuple(row)
    assert not abi.validar_estrutura(data)


@pytest.mark.parametrize('name,field', [('FILE_ID_INFO', 'FileId'), ('FILE_STANDARD_INFO', 'Directory'),
                                      ('TOKEN_STATISTICS', 'AuthenticationId')])
def test_offset_divergente_e_detectado(name, field):
    data = abi.medir();data['estruturas'][name][2][field] += 4
    assert not abi.validar_estrutura(data)


@pytest.mark.parametrize('name', list(abi.ASSINATURAS))
def test_assinatura_ou_convencao_incorreta_nao_e_aceita(name):
    sigs = deepcopy(abi.ASSINATURAS);conv, result, args = sigs[name]
    sigs[name] = ('CDECL', result, args)
    assert not abi.validar_assinaturas(sigs)
    sigs[name] = (conv, 'DWORD64', args)
    assert not abi.validar_assinaturas(sigs)


def test_unicode_ponteiro_de_saida_constante_errado_e_recusado():
    sigs = deepcopy(abi.ASSINATURAS)
    sigs['GetFinalPathNameByHandleW'] = ('WINAPI', 'DWORD', ('HANDLE', 'PCSTR', 'DWORD', 'DWORD'))
    assert not abi.validar_assinaturas(sigs)


@pytest.mark.parametrize('value', [0, -1, 2**64-1, 2**64, None, True, 'HANDLE_PRIVADO'])
def test_handles_invalidos_ou_truncados_nao_sao_validos(value):
    assert not abi.handle_modelo_valido(value)


def test_saida_modelada_completa_e_alinhada_nao_dereferencia_memoria():
    assert abi.validar_saida(abi.SaidaModelo(0x1000, 24, 8, True, 24), 24, 8)


@pytest.mark.parametrize('changes', [{'endereco': 0}, {'endereco': 0x1001}, {'endereco': 2**64-8},
    {'capacidade': 23}, {'capacidade': 8192}, {'alinhamento': 4}, {'gravavel': False},
    {'preenchidos_somente_modelo': 23}, {'preenchidos_somente_modelo': 25}, {'endereco': True}])
def test_ponteiro_invalido_resultado_incompleto_ou_overflow_nao_e_aceito(changes):
    ptr = replace(abi.SaidaModelo(0x1000, 24, 8, True, 24), **changes)
    assert not abi.validar_saida(ptr, 24, 8)


@pytest.fixture
def cenario():
    obs = ObservadorModelo('A', 0x80, 10, b'P1PR_FILE_ID_001', 10, b'P1PR_FILE_ID_001', True)
    proof = ProvaModelo('B', 1, 7, 3, True, False, b'', 5, False)
    return proof, obs


def avaliar(cenario):
    return avaliar_separacao(*cenario, contexto_somente_modelo=True, positivo_A=True,
                            politica_somente_modelo=True)


def test_basic_metadata_indisponivel_em_prova_minima_nao_significa_conteudo_negado(cenario):
    assert metadata_basic_modelo(1)['disponivel_no_modelo'] is False
    assert metadata_basic_modelo(0x80)['disponivel_no_modelo'] is True
    out = avaliar(cenario)
    assert out['estado'] == 'REPROVADO' and out['codigo'] == 'FILE_READ_DATA_B_CONCEDIDO_NO_MODELO'
    assert out['DACL_efetiva_homologada'] is False


@pytest.mark.parametrize('right', [0x81, 0x80, 0x80000000])
def test_nao_amplia_direito_de_b_para_obter_metadata(cenario, right):
    p, o = cenario
    out = avaliar((replace(p, direito=right), o))
    assert out['codigo'] == 'DIREITO_DE_PROVA_DEVE_SER_FILE_READ_DATA'
    assert out['estado'] == 'BLOQUEADO'


def test_observador_autorizado_separado_e_prova_a_le_com_direito_exato(cenario):
    p, o = cenario;p = replace(p, papel='A', abriu=True, leu=True, erro=0, conteudo=CONTEUDO)
    out = avaliar((p, o))
    assert out['codigo'] == 'POSITIVO_A_COHERENTE_SOMENTE_NO_MODELO'
    assert out['estado'] == 'NAO_VALIDADO'


@pytest.mark.parametrize('error', [2, 3, 32, 33, 87])
def test_falhas_de_caminho_e_compartilhamento_nao_sao_dacl(cenario, error):
    p, o = cenario
    out = avaliar((replace(p, abriu=False, erro=error), o))
    assert out['estado'] == 'INCONCLUSIVO' and not out['DACL_efetiva_homologada']


def test_observador_sem_metadata_nao_e_tratado_como_prova_de_negacao(cenario):
    p, o = cenario
    out = avaliar((replace(p, abriu=False), replace(o, metadados_disponiveis=False)))
    assert out['estado'] == 'INCONCLUSIVO'


@pytest.mark.parametrize('changes', [{'volume_depois': 99}, {'file_id_depois': b'OUTRO_FILE_ID_01'}])
def test_fileid_volume_da_janela_divergente_bloqueia(cenario, changes):
    p, o = cenario
    assert avaliar((p, replace(o, **changes)))['codigo'] == 'IDENTIDADE_FISICA_DIVERGENTE'


def test_sonda_estrutural_host_nao_carrega_dll_ou_api_operacional(monkeypatch):
    from .sonda_estrutural import relatorio
    def negar(*a, **kw):raise AssertionError('DLL_OPERACIONAL_PROIBIDA')
    monkeypatch.setattr(C, 'WinDLL', negar, raising=False)
    monkeypatch.setattr(C, 'CDLL', negar)
    out = relatorio()
    assert out['bindings_operacionais_criados_pela_sonda'] is out['interoperabilidade_API_comprovada'] is False
    assert out['DACL_efetiva_homologada'] is out['P1B_autorizado'] is False
    assert out['estado'] == 'NAO_VALIDADO'


def test_sonda_bloqueia_importacao_ctypes_em_windows_novo(monkeypatch):
    from types import SimpleNamespace
    from . import sonda_estrutural as sonda
    monkeypatch.setattr(sonda, 'sys', SimpleNamespace(platform='win32', modules={}))
    out = sonda.relatorio()
    assert out['estado'] == 'BLOQUEADO' and out['codigo'] == 'IMPORTACAO_CTYPES_WINDOWS_REQUER_REVISAO'
    assert out['ctypes_preexistente'] is False
    assert out['bindings_operacionais_criados_pela_sonda'] is False
