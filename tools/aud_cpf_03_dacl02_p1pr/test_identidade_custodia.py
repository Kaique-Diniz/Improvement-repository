"""Casos adversariais de identidade e custódia SOMENTE em modelo."""
from dataclasses import replace
import json
from types import SimpleNamespace
import pytest
from .custodia import SessaoModelo, digest_modelo
from .exemplo import exemplo, atestar_somente_modelo
from .identidade import GrupoModelo, PrivilegioModelo, Recusa, projetar

RUN = 'a'*32


@pytest.fixture
def caso():return exemplo(RUN)


def avaliar(caso, code, state='BLOQUEADO'):
    out = SessaoModelo().avaliar(*caso)
    assert out['codigo'] == code and out['estado'] == state
    for key in ('P1B_autorizado', 'DACL_efetiva_homologada', 'backend_real_ativado',
                'autenticidade_real_comprovada', 'antirreplay_duravel_implementado',
                'interoperabilidade_Win32_comprovada'):
        assert out[key] is False
    return out


def evento_alterado(caso, index=0, **changes):
    ctx, events, auth = caso;items = list(events);items[index] = replace(items[index], **changes)
    return ctx, tuple(items), auth


def test_integridade_origem_e_frescor_em_modelo_nao_sao_homologacao(caso):
    out = avaliar(caso, 'INTEGRIDADE_ORIGEM_FRESCOR_COERENTES_SOMENTE_MODELO', 'NAO_VALIDADO')
    assert out['eventos_modelo_validados'] == 4


def test_sid_igual_com_sessao_e_authentication_id_diferentes_nao_vira_duas_contas(caso):
    ctx, events, auth = caso;b = replace(ctx.identidade_B, sid=ctx.identidade_A.sid, sessao=999)
    avaliar((replace(ctx, identidade_B=b), events, auth), 'SID_A_IGUAL_A_B')


def test_authentication_id_das_duas_contas_inconsistente(caso):
    ctx, events, auth = caso;b = replace(ctx.identidade_B, authentication_id=ctx.identidade_A.authentication_id)
    avaliar((replace(ctx, identidade_B=b), events, auth), 'AUTHENTICATION_ID_INCONSISTENTE')


@pytest.mark.parametrize('changes,code', [({'elevado': True}, 'TOKEN_FORA_DA_POLITICA'),
    ({'primario': False}, 'TOKEN_FORA_DA_POLITICA'), ({'verificado_somente_modelo': False}, 'TOKEN_NAO_VERIFICADO'),
    ({'impersonando': True}, 'IMPERSONACAO_RECUSADA'), ({'token_thread_presente': True}, 'IMPERSONACAO_RECUSADA'),
    ({'servico': True}, 'TOKEN_FORA_DA_POLITICA'),
    ({'grupos': (GrupoModelo(b'GRUPO_ADMIN_MODELO', 0x10, True),)}, 'GRUPO_ADMINISTRATIVO_RECUSADO'),
    ({'privilegios': (PrivilegioModelo((99, 0), 2, True),)}, 'PRIVILEGIO_ESPECIAL_RECUSADO')])
def test_perfil_de_token_nao_e_relaxado(caso, changes, code):
    ctx, events, auth = caso
    avaliar((replace(ctx, identidade_A=replace(ctx.identidade_A, **changes)), events, auth), code)


@pytest.mark.parametrize('field,value', [('modified_id', (999, 0)), ('authentication_id', (99, 0)),
    ('sessao', 999), ('privilegios', (PrivilegioModelo((1, 0), 0, False),))])
def test_token_modificado_entre_observacoes_e_recusado(caso, field, value):
    e = caso[1][0]
    avaliar(evento_alterado(caso, token_depois=replace(e.token_depois, **{field: value})), 'TOKEN_MODIFICADO_ENTRE_OBSERVACOES')


def test_token_novo_estavel_mas_de_outro_agente_nao_e_aceito(caso):
    e = caso[1][0];a = replace(e.token_antes, token_id=(999, 0));b = replace(e.token_depois, token_id=(999, 0))
    avaliar(evento_alterado(caso, token_antes=a, token_depois=b), 'TOKEN_NAO_CORRESPONDE_AO_AGENTE')


def test_token_fora_da_janela_nao_comprova_evento(caso):
    e = caso[1][0]
    avaliar(evento_alterado(caso, token_antes=replace(e.token_antes, adquirido=99)), 'JANELA_TOKEN_INCOMPATIVEL')


@pytest.mark.parametrize('changes', [{'authentication_id': (True, 0)}, {'sessao': 'SESSAO_PRIVADA'},
    {'sid': 'SID_TEXTUAL'}, {'grupos': None}, {'primario': 1}])
def test_dados_de_identidade_ausentes_ou_tipos_invalidos_sao_recusados(caso, changes):
    ctx, events, auth = caso
    out = SessaoModelo().avaliar(replace(ctx, identidade_A=replace(ctx.identidade_A, **changes)), events, auth)
    assert out['estado'] == 'BLOQUEADO' and 'SESSAO_PRIVADA' not in json.dumps(out)


def test_privilegios_presentes_habilitados_removidos_sao_distintos(caso):
    public = projetar(caso[0].identidade_A, 'A')
    assert public['privilegios_presentes_modelo'] == 1
    assert public['privilegios_habilitados_modelo'] == 1
    assert public['privilegios_removidos_modelo'] == 1


def test_run_reutilizado_bloqueia_mas_memoria_nao_e_antirreplay_duravel(caso):
    sessao = SessaoModelo()
    assert sessao.avaliar(*caso)['estado'] == 'NAO_VALIDADO'
    assert sessao.avaliar(*caso)['codigo'] == 'RUN_OU_NONCE_REUTILIZADO'
    novo = SessaoModelo().avaliar(*caso)
    assert novo['estado'] == 'NAO_VALIDADO' and novo['antirreplay_duravel_implementado'] is False


@pytest.mark.parametrize('changes', [{'run': 'b'*32}, {'nonce_execucao': 'f'*32}])
def test_evento_de_outra_execucao_nao_e_aceito(caso, changes):
    avaliar(evento_alterado(caso, **changes), 'EVENTO_DE_OUTRA_EXECUCAO')


def test_nonce_evento_repetido_e_recusado(caso):
    avaliar(evento_alterado(caso, 1, nonce_evento=caso[1][0].nonce_evento), 'NONCE_EVENTO_REPETIDO')


def test_nonce_de_execucao_repetido_e_detectado_mesmo_com_run_diferente(caso):
    sessao = SessaoModelo()
    assert sessao.avaliar(*caso)['estado'] == 'NAO_VALIDADO'
    ctx, events, auth = caso
    out = sessao.avaliar(replace(ctx, run='b'*32), events, auth)
    assert out['codigo'] == 'RUN_OU_NONCE_REUTILIZADO'


def test_evento_duplicado_e_recusado(caso):
    ctx, events, auth = caso
    avaliar((ctx, (events[0], events[0], events[2], events[3]), auth), 'EVENTO_DUPLICADO')


@pytest.mark.parametrize('changes', [{'sequencia': 2}, {'momento': 101}])
def test_evento_fora_de_ordem_ou_janela_e_recusado(caso, changes):
    avaliar(evento_alterado(caso, **changes), 'EVENTO_FORA_DE_ORDEM')


def test_hash_declarado_divergente_nao_prova_integridade(caso):
    avaliar(evento_alterado(caso, hash_declarado='0'*64), 'HASH_EVENTO_DIVERGENTE')


def test_recalcular_hash_nao_prova_autoria(caso):
    ctx, events, auth = evento_alterado(caso, atestado_modelo_id='f'*32)
    e = replace(events[0], hash_declarado=digest_modelo(events[0]))
    avaliar((ctx, (e, *events[1:]), auth), 'ORIGEM_NAO_ATESTADA_NEM_NO_MODELO')


def test_atestado_antigo_nao_autentica_payload_alterado(caso):
    ctx, events, auth = evento_alterado(caso, evento_id='d'*32)
    e = replace(events[0], hash_declarado=digest_modelo(events[0]))
    avaliar((ctx, (e, *events[1:]), auth), 'ATESTADO_MODELO_NAO_CORRESPONDE_A_ORIGEM')


@pytest.mark.parametrize('changes,code', [({'alega_autenticidade_real': True}, 'AUTENTICIDADE_REAL_ALEGADA_SEM_PROVA'),
    ({'origem': 'NATIVO'}, 'MODELO_NAO_PODE_SER_NATIVO')])
def test_modelo_ou_alegacao_nao_se_promove_a_evidencia_real(caso, changes, code):
    avaliar(evento_alterado(caso, **changes), code)


@pytest.mark.parametrize('changes,code', [({'volume': 99}, 'OBJETO_FISICO_DIVERGENTE'),
    ({'file_id': b'OUTRO_FILE_ID_01'}, 'OBJETO_FISICO_DIVERGENTE'),
    ({'artefato_sha': 'f'*64}, 'HASH_ARTEFATO_OU_SENTINELA_DIVERGENTE'),
    ({'sentinela_sha': 'f'*64}, 'HASH_ARTEFATO_OU_SENTINELA_DIVERGENTE')])
def test_fileid_volume_e_hashes_sao_correlacionados(caso, changes, code):
    avaliar(evento_alterado(caso, **changes), code)


def test_eventos_contraditorios_nao_sao_consolidados(caso):
    ctx, events, auth = evento_alterado(caso, 3, resultado='PERMITIDO', erro_win32=0)
    events, auth = atestar_somente_modelo(events)
    avaliar((ctx, events, auth), 'EVENTOS_CONTRADITORIOS')


def test_b_com_acesso_permitido_e_contrario_a_politica_somente_no_modelo(caso):
    ctx, events, auth = caso;events = list(events)
    for i in (1, 3):events[i] = replace(events[i], resultado='PERMITIDO', erro_win32=0)
    events, auth = atestar_somente_modelo(tuple(events))
    avaliar((ctx, events, auth), 'ACESSO_B_CONTRARIO_SOMENTE_NO_MODELO', 'REPROVADO')


@pytest.mark.parametrize('events', [(), (None,), None])
def test_evidencia_incompleta_nao_recebe_defaults(caso, events):
    avaliar((caso[0], events, caso[2]), 'EVIDENCIA_INCOMPLETA')


def test_politica_nao_aprovada_nem_no_modelo_bloqueia(caso):
    avaliar((replace(caso[0], politica_aprovada_somente_modelo=False), *caso[1:]), 'POLITICA_MODELO_NAO_APROVADA')


def test_identidade_por_pid_nome_e_verdade_autenticada_sem_origem_sao_recusadas(caso):
    out = SessaoModelo().avaliar({'pid_A': 10, 'pid_B': 20, 'nome': 'CONTAS_REAIS'}, caso[1],
                                SimpleNamespace(assinatura_valida=True))
    assert out['estado'] == 'BLOQUEADO' and 'CONTAS_REAIS' not in json.dumps(out)


def test_projecao_publica_nao_vaza_sid_authid_hash_privado_ou_conteudo(caso):
    out = SessaoModelo().avaliar(*caso);text = json.dumps(out)
    assert caso[0].identidade_A.sid.decode() not in text
    assert caso[0].identidade_A.sid.hex() not in text
    assert caso[1][0].hash_declarado not in text
    assert all(key not in text for key in ('authentication_id', 'token_id', 'senha'))
    assert caso[0].identidade_A.sid.decode() not in repr(caso[0])
    assert str(Recusa('SENHA_PRIVADA')) == 'CONTRATO_MODELO_INVALIDO'


@pytest.mark.parametrize('argv,code', [([], 'BACKEND_REAL_BLOQUEADO_P1PR'),
    (['--ativo'], 'ARGUMENTOS_INVALIDOS'), (['--caminho', 'C:/EXTERNO/PRIVADO'], 'ARGUMENTOS_INVALIDOS'),
    (['--conta', 'CONTA_REAL'], 'ARGUMENTOS_INVALIDOS'),
    (['--modelo-sintetico'], 'INTEGRIDADE_ORIGEM_FRESCOR_COERENTES_SOMENTE_MODELO')])
def test_cli_nao_ativa_backend_ou_caminhos_e_contas_reais(argv, code, capsys):
    from .__main__ import main
    assert main(argv) == 2
    r = capsys.readouterr();out = json.loads(r.out)
    assert r.err == '' and out['codigo'] == code
    assert out['P1B_autorizado'] is False and out['DACL_efetiva_homologada'] is False
    assert 'CONTA_REAL' not in r.out and 'C:/EXTERNO' not in r.out


def test_modelo_nao_consulta_token_dll_filesystem_ou_processos(caso, monkeypatch):
    import builtins, ctypes, subprocess
    from tools.aud_cpf_03_dacl01 import tokens
    from .__main__ import ativar_real
    def negar(*a, **kw):raise AssertionError('OPERACAO_REAL_PROIBIDA')
    monkeypatch.setattr(builtins, 'open', negar)
    monkeypatch.setattr(ctypes, 'WinDLL', negar, raising=False)
    monkeypatch.setattr(ctypes, 'CDLL', negar)
    monkeypatch.setattr(tokens, 'atual', negar)
    monkeypatch.setattr(subprocess, 'Popen', negar)
    avaliar(caso, 'INTEGRIDADE_ORIGEM_FRESCOR_COERENTES_SOMENTE_MODELO', 'NAO_VALIDADO')
    with pytest.raises(RuntimeError, match='BACKEND_REAL_BLOQUEADO_P1PR'):
        ativar_real(ativo=True, aprovado=True)
