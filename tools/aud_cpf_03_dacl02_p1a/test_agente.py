"""APIs Win32 simuladas em memória; não acessa arquivos nem tokens nativos."""
import ctypes as C
from dataclasses import replace
import json
from types import SimpleNamespace

import pytest
from . import _abi as A
from ._contratos import Bloqueio, executar_real
from ._modelo import BibliotecaModelo
from .agente import MotorModelo
from .exemplo import exemplo
from tools.aud_cpf_03_dacl02.coordenador import CONTEUDO

RUN = 'a'*32


@pytest.fixture
def caso():return exemplo(RUN)


def plano_alterado(plano, **changes):
    p = replace(plano, **changes)
    return p, BibliotecaModelo(p)


def conferir(caso, code, state='INCONCLUSIVO'):
    out = MotorModelo().executar(*caso)
    assert out['codigo'] == code and out['estado'] == state
    assert out['ambiente'] == 'MODELO'
    assert out['backend_real_ativado'] is out['DACL_efetiva_homologada'] is out['P1B_autorizado'] is False
    assert out['ensaio_real_AB_executado'] is False
    return out


def test_abertura_leitura_integral_antes_depois_e_fechamento(caso):
    out = conferir(caso, 'LEITURA_COERENTE_SOMENTE_NO_MODELO', 'NAO_VALIDADO')
    assert out['abertura_concedida_modelo'] and out['leitura_concluida_modelo']
    assert out['quantidade_bytes_lidos'] == len(CONTEUDO)
    assert out['identidade_no_handle_antes_observada_modelo'] and out['identidade_no_handle_depois_observada_modelo']
    assert caso[1].closed == [4, 3, 2, 1]
    opens = [a for name, a in caso[1].calls if name == 'CreateFileW']
    assert [a[1] for a in opens] == [0x80, 0x80, 0x80, 1]
    assert all(a[2] == 7 and a[4] == 3 and a[5] == 0x02200000 for a in opens)


@pytest.mark.parametrize('chunk', [1, 2, 7, 32])
def test_leituras_parciais_acumuladas_exigem_bytes_integrais(caso, chunk):
    caso[1].chunk = chunk
    out = conferir(caso, 'LEITURA_COERENTE_SOMENTE_NO_MODELO', 'NAO_VALIDADO')
    assert out['quantidade_bytes_lidos'] == len(CONTEUDO)


@pytest.mark.parametrize('field', ['eof_antecipado', 'reportar_excesso'])
def test_eof_prematuro_ou_contagem_excessiva_nao_sao_leitura_completa(caso, field):
    setattr(caso[1], field, True)
    out = conferir(caso, 'FALHA_API_OU_INTEGRIDADE_MODELO')
    assert not out['leitura_concluida_modelo'] and len(caso[1].closed) == 4


@pytest.mark.parametrize('error', [2, 3, 5, 32, 33, 87])
def test_falha_createfile_captura_erro_imediatamente_e_nao_inventa_handle(error):
    p, dll = exemplo(RUN, 'B');dll.erro_open_alvo = error
    code = ('NEGACAO_CONTEXTUALIZADA_SOMENTE_NO_MODELO' if error == 5 else
            'SHARING_OU_LOCK_NAO_COMPROVA_DACL' if error in (32, 33) else 'FALHA_API_OU_INTEGRIDADE_MODELO')
    out = conferir((p, dll), code, 'NAO_VALIDADO' if error == 5 else 'INCONCLUSIVO')
    assert out['erros_api_modelo'][0] == {'api': 'CreateFileW', 'win32': error}
    assert dll.calls[next(i for i, (n, a) in enumerate(dll.calls) if n == 'ERRO_CAPTURADO')-1][0] == 'CreateFileW'
    assert dll.closed == [3, 2, 1]
    assert not out['abertura_concedida_modelo'] and not out['identidade_no_handle_antes_observada_modelo']


@pytest.mark.parametrize('error', [5, 32, 33, 87])
def test_erro_readfile_preserva_falha_e_fecha_handle(caso, error):
    caso[1].falha = 'ReadFile';caso[1].erro_falha = error
    code = 'SHARING_OU_LOCK_NAO_COMPROVA_DACL' if error in (32, 33) else 'FALHA_API_OU_INTEGRIDADE_MODELO'
    out = conferir(caso, code)
    assert out['erros_api_modelo'][0] == {'api': 'ReadFile', 'win32': error}
    assert not out['leitura_concluida_modelo'] and caso[1].closed == [4, 3, 2, 1]


def test_fechamento_falho_invalida_resultado_sem_perder_erro_original():
    p, dll = exemplo(RUN, 'B');dll.erro_close = 6
    out = conferir((p, dll), 'FECHAMENTO_NAO_COMPROVADO', 'BLOQUEADO')
    assert out['erros_api_modelo'][0] == {'api': 'CreateFileW', 'win32': 5}
    assert out['erros_api_modelo'][1:] == [{'api': 'CloseHandle', 'win32': 6}]*3
    assert out['fechamentos_tentados_modelo'] == 3 and out['fechamentos_concluidos_modelo'] == 0
    for i, (name, args) in enumerate(dll.calls):
        if name == 'CloseHandle':assert dll.calls[i+1] == ('ERRO_CAPTURADO', 6)


def test_fechamento_falho_apos_leitura_coerente_nao_e_sucesso(caso):
    caso[1].erro_close = 6
    out = conferir(caso, 'FECHAMENTO_NAO_COMPROVADO', 'BLOQUEADO')
    assert out['leitura_concluida_modelo'] and out['fechamentos_tentados_modelo'] == 4


@pytest.mark.parametrize('change', [('file_id_128', b'OUTRO_FILE_ID_01'), ('volume', 999),
    ('escrita', 999), ('mudanca', 999), ('tamanho', 999)])
def test_metadados_substituidos_durante_leitura_sao_recusados(caso, change):
    caso[1].mudanca = change
    out = conferir(caso, 'FALHA_API_OU_INTEGRIDADE_MODELO')
    assert out['erros_api_modelo'][0]['api'] == 'OBJETO_SUBSTITUIDO_OU_ALTERADO'
    assert caso[1].closed == [4, 3, 2, 1]


def test_conteudo_alterado_com_mesmo_tamanho_nao_e_aceito(caso):
    caso[1].data = b'X'*len(CONTEUDO)
    out = conferir(caso, 'FALHA_API_OU_INTEGRIDADE_MODELO')
    assert out['erros_api_modelo'][0]['api'] == 'CONTEUDO_ALTERADO'


def test_b_com_file_read_data_concedido_e_contrario_a_politica():
    p, dll = exemplo(RUN, 'B');dll.erro_open_alvo = 0
    conferir((p, dll), 'ABERTURA_B_CONTRARIA_POLITICA_NO_MODELO', 'REPROVADO')


@pytest.mark.parametrize('error', [5, 32, 33, 87])
def test_abertura_b_concedida_nao_e_mascarada_por_falha_posterior_no_readfile(error):
    p, dll = exemplo(RUN, 'B');dll.erro_open_alvo = 0;dll.falha = 'ReadFile'
    dll.erro_falha = error
    out = conferir((p, dll), 'ABERTURA_B_CONTRARIA_POLITICA_NO_MODELO', 'REPROVADO')
    assert out['abertura_concedida_modelo'] and not out['leitura_concluida_modelo']


def test_erro_cinco_sem_contexto_e_inconclusivo():
    p, dll = exemplo(RUN, 'B');p, dll = plano_alterado(p, contexto_comprovado_somente_no_modelo=False)
    dll.erro_open_alvo = 5
    conferir((p, dll), 'FALHA_API_OU_INTEGRIDADE_MODELO')


@pytest.mark.parametrize('field', ['administrador', 'elevado', 'privilegios_especiais'])
def test_token_inelegivel_e_recusado_sem_api(caso, field):
    p, dll = caso;a, b = p.contexto.identidades
    a = replace(a, token=replace(a.token, **{field: True}))
    p, dll = plano_alterado(p, contexto=replace(p.contexto, identidades=(a, b)))
    conferir((p, dll), 'TOKEN_FORA_DO_CENARIO_PADRAO', 'BLOQUEADO')
    assert dll.calls == []


def test_identidade_nao_verificada_e_recusada(caso):
    p, dll = caso;a, b = p.contexto.identidades
    p, dll = plano_alterado(p, contexto=replace(p.contexto, identidades=(replace(a, verificado=False), b)))
    conferir((p, dll), 'TOKEN_MODELO_NAO_VERIFICADO', 'BLOQUEADO')


def test_contexto_com_mesmo_sid_preserva_recusa_p0(caso):
    p, dll = caso;a, b = p.contexto.identidades
    b = replace(b, token=replace(b.token, sid=a.token.sid))
    conferir(plano_alterado(p, contexto=replace(p.contexto, identidades=(a, b))),
             'IDENTIDADES_DISTINTAS_NAO_COMPROVADAS', 'BLOQUEADO')


def test_run_reutilizado_e_recusado(caso):
    motor = MotorModelo();p, dll = caso
    assert motor.executar(p, dll)['estado'] == 'NAO_VALIDADO'
    assert motor.executar(p, BibliotecaModelo(p))['codigo'] == 'EVIDENCIA_MODELO_REUTILIZADA'


def test_politica_modelada_nao_aprovada_preserva_bloqueio(caso):
    p, dll = caso;policy = replace(p.contexto.politica, aprovada_somente_no_modelo=False)
    conferir(plano_alterado(p, contexto=replace(p.contexto, politica=policy)), 'POLITICA_NAO_APROVADA', 'BLOQUEADO')


@pytest.mark.parametrize('changes', [{'politica_real_aprovada': True}, {'ambiente': 'NATIVO'}])
def test_alegacao_de_aprovacao_real_nao_ativa_agente(caso, changes):
    conferir(plano_alterado(caso[0], **changes), 'AGENTE_NATIVO_NAO_ATIVADO_P1A', 'BLOQUEADO')


def test_backend_real_nao_tem_loader_nem_aceita_dll_externa(caso):
    with pytest.raises(Bloqueio):executar_real('CAMINHO_PRIVADO', ativo=True, aprovado=True)
    with pytest.raises(Bloqueio):A.BindingsModelo(SimpleNamespace())
    conferir((caso[0], SimpleNamespace()), 'AGENTE_NATIVO_NAO_ATIVADO_P1A', 'BLOQUEADO')


def test_binding_nao_aceita_callback_externo_no_lugar_da_api(caso):
    caso[1].CreateFileW = lambda *a: pytest.fail('CALLBACK_EXTERNO_EXECUTADO')
    conferir(caso, 'AGENTE_NATIVO_NAO_ATIVADO_P1A', 'BLOQUEADO')


@pytest.mark.parametrize('change,code', [('extra', 'ARQUIVOS_EXTRAS_RECUSADOS'),
    ('externo', 'ESCOPO_SINTETICO_NAO_COMPROVADO'), ('sentinela', 'INTEGRIDADE_DIVERGENTE')])
def test_preserva_guardas_de_laboratorio_p0_antes_de_qualquer_api(caso, change, code):
    p, dll = caso;lab = p.contexto.laboratorio
    if change == 'extra':lab = replace(lab, arquivos=lab.arquivos+('EXTRA',))
    elif change == 'externo':lab = replace(lab, alvo='C:/EXTERNO/alvo.json')
    else:lab = replace(lab, sentinela_depois=b'ALTERADA')
    p, dll = plano_alterado(p, contexto=replace(p.contexto, laboratorio=lab))
    conferir((p, dll), code, 'BLOQUEADO')
    assert dll.calls == []


def test_eventos_de_outro_run_nao_sao_reutilizados(caso):
    p, dll = caso;events = list(p.eventos_contexto)
    events[0] = replace(events[0], pedido=replace(events[0].pedido, run_id='b'*32))
    conferir(plano_alterado(p, eventos_contexto=tuple(events)), 'EVIDENCIA_DE_OUTRA_EXECUCAO', 'BLOQUEADO')


def test_escopo_ancestral_nao_e_promovido_a_dacl_do_arquivo():
    p, dll = exemplo(RUN, 'B');dll.falha = 'CreateFileW';dll.erro_falha = 5
    out = conferir((p, dll), 'ATRIBUTOS_ANCESTRAL_NEGADOS_NAO_PROVAM_TRAVESSIA', 'INCONCLUSIVO')
    assert not out['abertura_concedida_modelo'] and not out['identidade_no_handle_antes_observada_modelo']
    assert not out['abertura_alvo_tentada_modelo']


def test_origem_ancestral_declarada_no_modelo_nao_vira_dacl_do_objeto():
    p, dll = exemplo(RUN, 'B');events = list(p.eventos_contexto)
    for i in (1, 3):events[i] = replace(events[i], origem_negacao='ANCESTRAL')
    p, dll = plano_alterado(p, eventos_contexto=tuple(events));dll.erro_open_alvo = 5
    out = conferir((p, dll), 'NEGACAO_CONTEXTUALIZADA_SOMENTE_NO_MODELO', 'NAO_VALIDADO')
    assert out['alcance_somente_do_contexto_modelado'] == 'CAMINHO_OBSERVADO'


@pytest.mark.parametrize('index', [0, 1, 2, 3])
def test_reparse_em_qualquer_handle_e_recusado(caso, index):
    caso[1].reparse_indice = index
    conferir(caso, 'FALHA_API_OU_INTEGRIDADE_MODELO')
    assert set(caso[1].closed) == set(caso[1].handles)


@pytest.mark.parametrize('field,value', [('links', 2), ('alvo_diretorio', True),
    ('file_type', 2), ('sistema', 'FAT32'), ('final_divergente', True)])
def test_tipo_links_volume_e_caminho_final_sao_conferidos(caso, field, value):
    setattr(caso[1], field, value)
    conferir(caso, 'FALHA_API_OU_INTEGRIDADE_MODELO')


def test_fileid_info_indisponivel_nao_usa_fallback_64_bits(caso):
    caso[1].classe_info_nao_suportada = 18
    out = conferir(caso, 'FALHA_API_OU_INTEGRIDADE_MODELO')
    assert out['erros_api_modelo'][0] == {'api': 'GetFileInformationByHandleEx', 'win32': 87}
    assert not any(n == 'ReadFile' for n, a in caso[1].calls)


def test_abi_larguras_assinaturas_e_enum_de_info_explicitos(caso):
    api = A.BindingsModelo(caso[1])
    assert C.sizeof(A.DWORD) == C.sizeof(A.BOOL) == 4
    assert C.sizeof(A.FILE_ID_128) == 16 and C.sizeof(A.FILE_ID_INFO) == 24
    assert C.sizeof(A.FILE_BASIC_INFO) == 40 and C.sizeof(A.FILE_STANDARD_INFO) == 24
    assert C.sizeof(A.TOKEN_STATISTICS) == 56
    assert api.open.argtypes == [C.c_wchar_p, A.DWORD, A.DWORD, A.HANDLE, A.DWORD, A.DWORD, A.HANDLE]
    assert api.info.argtypes[-1] == A.DWORD and api.close.restype == A.BOOL


@pytest.mark.parametrize('changes', [{'verificada_somente_no_modelo': False}, {'sessao': 999},
    {'authentication_id': (999, 0)}, {'momento': 99999}, {'privilegios': ((1, 0, 6),)},
    {'privilegios': ((1, 0, 2), (1, 0, 0))}])
def test_extensao_token_nao_e_inferida_ou_aceita_sem_contrato(caso, changes):
    p, dll = caso
    conferir(plano_alterado(p, extensao=replace(p.extensao, **changes)),
             'CONTRATO_OU_IDENTIDADE_MODELO_INVALIDO', 'BLOQUEADO')


def test_sem_vazamento_sid_auth_id_paths_conteudo_ou_descritores(caso):
    out = MotorModelo().executar(*caso);text = json.dumps(out);p, _ = caso
    for private in (p.contexto.laboratorio.alvo, p.contexto.identidades[0].token.sid.decode(), CONTEUDO.decode()):
        assert private not in text and private not in repr(p)
    assert all(word not in text for word in ('authentication_id', 'SDDL', 'senha'))


@pytest.mark.parametrize('field', ['erro_open_alvo', 'erro_close'])
def test_codigo_win32_de_tipo_invalido_nao_vaza_dado_privado(field):
    p, dll = exemplo(RUN, 'B');setattr(dll, field, 'SENTINELA_PRIVADA')
    out = MotorModelo().executar(p, dll)
    assert 'SENTINELA_PRIVADA' not in json.dumps(out)
    assert any(e['win32'] is None for e in out['erros_api_modelo'])
    assert out['estado'] in ('BLOQUEADO', 'INCONCLUSIVO')


def test_modelo_nao_carrega_dll_real_ou_coleta_token(caso, monkeypatch):
    import builtins
    import subprocess
    from tools.aud_cpf_03_dacl01 import tokens
    def negar(*args, **kwargs):raise AssertionError('ACESSO_REAL_PROIBIDO')
    monkeypatch.setattr(C, 'WinDLL', negar, raising=False)
    monkeypatch.setattr(builtins, 'open', negar)
    monkeypatch.setattr(tokens, 'atual', negar)
    monkeypatch.setattr(subprocess, 'Popen', negar)
    conferir(caso, 'LEITURA_COERENTE_SOMENTE_NO_MODELO', 'NAO_VALIDADO')


@pytest.mark.parametrize('argv,code', [([], 'AGENTE_NATIVO_NAO_ATIVADO_P1A'),
    (['--ativo'], 'ARGUMENTOS_INVALIDOS'), (['--caminho', 'SENTINELA_PRIVADA'], 'ARGUMENTOS_INVALIDOS'),
    (['--modelo-sintetico'], 'MODELOS_AVALIADOS_SEM_ATIVACAO_NATIVA')])
def test_cli_so_modelos_sem_flag_ativa(argv, code, capsys):
    from .__main__ import main
    assert main(argv) == 2
    r = capsys.readouterr();out = json.loads(r.out)
    assert r.err == '' and 'SENTINELA_PRIVADA' not in r.out
    assert out['codigo'] == code and out['P1B_autorizado'] is False
    assert out['DACL_efetiva_homologada'] is False
