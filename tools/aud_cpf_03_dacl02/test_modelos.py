"""MODELOS SINTÉTICOS: nenhum caso é evidência nativa ou homologação DACL."""
from dataclasses import replace
import json
from types import SimpleNamespace

import pytest

from .acesso import BackendModelo, BackendRealIndisponivel, EtapaModelo
from .contratos import Codigo, Estado, Falha, Operacao
from .coordenador import CONTEUDO, CoordenadorModelo
from .exemplo import exemplo

RUN = 'a' * 32


@pytest.fixture
def caso():
    return exemplo(RUN)


def observacao(backend, index=1, **changes):
    data = list(backend.observacoes)
    data[index] = replace(data[index], **changes)
    return BackendModelo(tuple(data))


def validar(caso, code, state='BLOQUEADO'):
    out = CoordenadorModelo().executar(*caso)
    assert out['codigo'] == code and out['estado'] == state
    assert out['ambiente'] == 'MODELO'
    for key in ('dacl_efetiva_homologada', 'politica_real_aprovada',
                'ensaio_real_entre_contas_executado', 'backend_real_disponivel',
                'P1_autorizado', 'politica_integrada_ao_escritor'):
        assert out[key] is False
    return out


def test_modelo_coerente_jamais_homologa_e_fecha_todos_os_recursos(caso):
    out = validar(caso, 'CRITERIOS_COERENTES_SOMENTE_NO_MODELO', 'NAO_VALIDADO')
    assert out['alcance_somente_no_modelo'] == 'OBJETO'
    assert out['recursos_modelo'] == {'aberturas_modelo': 4, 'fechamentos_tentados_modelo': 4,
                                     'fechamentos_concluidos_modelo': 4}
    assert {p['papel'] for p in out['projecoes_identidade']} == {'A', 'B'}


def test_mesmo_sid_nao_vira_duas_contas_por_sessao_ou_authentication_id(caso):
    e, backend = caso
    a, b = e.identidades
    b = replace(b, token=replace(b.token, sid=a.token.sid), sessao=999, authentication_id=(999, 0))
    validar((replace(e, identidades=(a, b)), backend), 'IDENTIDADES_DISTINTAS_NAO_COMPROVADAS')
    assert backend.abertos == 0


@pytest.mark.parametrize('index', [0, 1])
@pytest.mark.parametrize('field,value', [('administrador', True), ('elevado', True),
    ('privilegios_especiais', True), ('primario', False), ('interativo', False), ('servico', True)])
def test_tokens_inelegiveis_bloqueiam_antes_do_agente_de_arquivo(caso, index, field, value):
    e, b = caso;identities = list(e.identidades)
    identities[index] = replace(identities[index], token=replace(identities[index].token, **{field: value}))
    validar((replace(e, identidades=tuple(identities)), b), 'TOKEN_FORA_DO_CENARIO_PADRAO')
    assert b.abertos == 0


@pytest.mark.parametrize('changes,code', [({'verificado': False}, 'TOKEN_MODELO_NAO_VERIFICADO'),
    ({'thread_impersonando': True}, 'TOKEN_MODELO_NAO_VERIFICADO'),
    ({'privilegio_especial_habilitado': True}, 'TOKEN_FORA_DO_CENARIO_PADRAO'),
    ({'momento': 999}, 'CORRELACAO_TEMPORAL_INSUFICIENTE'),
    ({'run_id': 'b'*32}, 'EVIDENCIA_DE_OUTRA_EXECUCAO')])
def test_identidade_exige_verificacao_temporal_e_contexto(caso, changes, code):
    e, b = caso;a, identity_b = e.identidades
    validar((replace(e, identidades=(a, replace(identity_b, **changes))), b), code)


def test_sessoes_iguais_com_sids_distintos_nao_sao_usadas_como_prova_unica(caso):
    e, b = caso;a, identity_b = e.identidades
    validar((replace(e, identidades=(a, replace(identity_b, sessao=a.sessao))), b),
            'CRITERIOS_COERENTES_SOMENTE_NO_MODELO', 'NAO_VALIDADO')


@pytest.mark.parametrize('payload', [None, {}, {'pid_A': 1, 'pid_B': 2, 'nome_A': 'A', 'nome_B': 'B'},
                                  {'ambiente': 'NATIVO', 'dacl_efetiva_homologada': True}])
def test_dicionarios_nomes_pids_e_alegacoes_soltas_nao_autenticam_identidades(caso, payload):
    validar((payload, caso[1]), 'CONTRATO_MODELO_INVALIDO')


@pytest.mark.parametrize('field', ['aprovada_somente_no_modelo', 'proprietario_declarado',
                                 'ancestrais_declarados', 'demais_identidades_declaradas'])
def test_politica_sem_deliberacao_ou_sem_contexto_nao_e_inferida(caso, field):
    e, b = caso
    validar((replace(e, politica=replace(e.politica, **{field: False})), b), 'POLITICA_NAO_APROVADA')


@pytest.mark.parametrize('changes,code', [({'vm_autorizada_somente_no_modelo': False}, 'AMBIENTE_DACL02_NAO_AUTORIZADO'),
    ({'segunda_identidade_disponivel_no_modelo': False}, 'SEGUNDA_IDENTIDADE_NAO_DISPONIVEL'),
    ({'identidades': ()}, 'SEGUNDA_IDENTIDADE_NAO_DISPONIVEL'),
    ({'ambiente': 'NATIVO'}, 'BACKEND_REAL_INDISPONIVEL_P0')])
def test_precondicoes_ausentes_e_ambiente_real_sao_bloqueados(caso, changes, code):
    e, b = caso
    validar((replace(e, **changes), b), code)


def test_evidencia_de_politica_de_outra_execucao(caso):
    e, b = caso
    validar((replace(e, politica=replace(e.politica, run_id='b'*32)), b), 'EVIDENCIA_DE_OUTRA_EXECUCAO')


@pytest.mark.parametrize('changes,code', [({'arquivos': ('amostra.json', 'manifesto.json', 'extra')}, 'ARQUIVOS_EXTRAS_RECUSADOS'),
    ({'raiz': 'C:/EXTERNO'}, 'ESCOPO_SINTETICO_NAO_COMPROVADO'),
    ({'alvo': 'C:/EXTERNO/amostra.json'}, 'ESCOPO_SINTETICO_NAO_COMPROVADO'),
    ({'componentes': ()}, 'ESCOPO_SINTETICO_NAO_COMPROVADO'),
    ({'existe': False}, 'OBJETO_INEXISTENTE'),
    ({'conteudo_sintetico': b'CONTEUDO_PRIVADO_QUE_NAO_DEVE_SER_ACEITO'}, 'ESCOPO_SINTETICO_NAO_COMPROVADO'),
    ({'sentinela_depois': b'ALTERADA'}, 'INTEGRIDADE_DIVERGENTE')])
def test_laboratorio_nao_aceita_extras_externos_ou_perda_de_sentinela(caso, changes, code):
    e, b = caso
    validar((replace(e, laboratorio=replace(e.laboratorio, **changes)), b), code)


@pytest.mark.parametrize('index', range(5))
def test_todos_os_ancestrais_e_os_dois_arquivos_sao_validados_para_reparse(caso, index):
    e, b = caso;components = list(e.laboratorio.componentes)
    components[index] = replace(components[index], reparse=True)
    validar((replace(e, laboratorio=replace(e.laboratorio, componentes=tuple(components))), b),
            'REDIRECIONAMENTO_MODELO_RECUSADO')


def test_alias_fisico_extra_do_arquivo_sintetico_e_recusado_no_modelo(caso):
    e, b = caso;components = list(e.laboratorio.componentes)
    components[-2] = replace(components[-2], numero_links=2)
    validar((replace(e, laboratorio=replace(e.laboratorio, componentes=tuple(components))), b),
            'REDIRECIONAMENTO_MODELO_RECUSADO')


@pytest.mark.parametrize('index', [0, 1, 2, 3])
@pytest.mark.parametrize('side', ['antes', 'depois'])
@pytest.mark.parametrize('field,value,code', [('volume', 11, 'IDENTIDADE_FISICA_DIVERGENTE'),
    ('file_id', b'OUTRO_FILE_ID_01', 'IDENTIDADE_FISICA_DIVERGENTE'),
    ('sha256', '0'*64, 'INTEGRIDADE_DIVERGENTE')])
def test_substituicao_concorrente_volume_fileid_e_hash_nao_sao_ignorados(caso, index, side, field, value, code):
    e, b = caso;obj = getattr(b.observacoes[index], side)
    b = observacao(b, index, **{side: replace(obj, **{field: value})})
    validar((e, b), code, 'INCONCLUSIVO')
    assert b.abertos == b.fechados


@pytest.mark.parametrize('changes', [{'direito': 0x80}, {'direito': 0x80000000},
    {'operacao': Operacao.LER_ATRIBUTOS}, {'compartilhamento': 3}, {'disposicao': 2}])
def test_atributos_generic_read_e_flags_diferentes_nao_provam_leitura_file_read_data(caso, changes):
    e, b = caso;p = replace(b.observacoes[1].pedido, **changes)
    validar((e, observacao(b, pedido=p)), 'OPERACAO_OU_DIREITOS_INCOMPATIVEIS', 'INCONCLUSIVO')


@pytest.mark.parametrize('error,code', [(2, 'NEGACAO_SEM_CONTEXTO_SUFICIENTE'),
    (3, 'NEGACAO_SEM_CONTEXTO_SUFICIENTE'), (32, 'SHARING_OU_LOCK_NAO_COMPROVA_DACL'),
    (33, 'SHARING_OU_LOCK_NAO_COMPROVA_DACL'), (87, 'NEGACAO_SEM_CONTEXTO_SUFICIENTE')])
def test_win32_diferencia_falhas_de_caminho_compartilhamento_e_parametro(caso, error, code):
    e, b = caso
    validar((e, observacao(b, erro_win32=error)), code, 'INCONCLUSIVO')


@pytest.mark.parametrize('changes,code,state', [({'executada': False}, 'OBSERVACAO_NAO_EXECUTADA', 'BLOQUEADO'),
    ({'existe': False}, 'OBJETO_INEXISTENTE', 'INCONCLUSIVO'),
    ({'causas_alternativas_excluidas': False}, 'NEGACAO_SEM_CONTEXTO_SUFICIENTE', 'INCONCLUSIVO'),
    ({'origem_negacao': 'INDETERMINADA'}, 'NEGACAO_SEM_CONTEXTO_SUFICIENTE', 'INCONCLUSIVO'),
    ({'pins_conflitantes_liberados': False}, 'SHARING_OU_LOCK_NAO_COMPROVA_DACL', 'INCONCLUSIVO')])
def test_erro_cinco_sem_contexto_ou_observacao_real_modelada_nao_aprova(caso, changes, code, state):
    e, b = caso
    validar((e, observacao(b, **changes)), code, state)


@pytest.mark.parametrize('changes', [{'leu': False}, {'abriu': False}, {'bytes_lidos': b''}])
def test_positivo_a_requer_abertura_readfile_e_bytes_integrais(caso, changes):
    e, b = caso
    validar((e, observacao(b, 0, **changes)), 'CONTROLE_POSITIVO_A_AUSENTE', 'INCONCLUSIVO')


@pytest.mark.parametrize('leu,content,error', [(True, CONTEUDO, 0), (False, b'', 5)])
def test_acesso_b_concedido_contraria_a_politica_no_modelo(caso, leu, content, error):
    e, b = caso
    validar((e, observacao(b, abriu=True, leu=leu, bytes_lidos=content, erro_win32=error)),
            'ACESSO_B_CONTRARIA_POLITICA_NO_MODELO', 'REPROVADO')


def test_barreira_ancestral_nao_e_reclassificada_como_dacl_do_arquivo(caso):
    e, b = caso
    for index in (1, 3):b = observacao(b, index, origem_negacao='ANCESTRAL')
    out = validar((e, b), 'BARREIRA_DO_CAMINHO_SOMENTE_NO_MODELO', 'NAO_VALIDADO')
    assert out['alcance_somente_no_modelo'] == 'CAMINHO_OBSERVADO'


def test_repeticoes_divergentes_nao_sao_consolidadas_como_coerentes(caso):
    e, b = caso
    validar((e, observacao(b, 3, origem_negacao='ANCESTRAL')), 'NEGACAO_SEM_CONTEXTO_SUFICIENTE', 'INCONCLUSIVO')


@pytest.mark.parametrize('index', [0, 1, 2, 3])
def test_evento_de_outra_execucao_nao_e_reaproveitado(caso, index):
    e, b = caso;p = replace(b.observacoes[index].pedido, run_id='b'*32)
    validar((e, observacao(b, index, pedido=p)), 'EVIDENCIA_DE_OUTRA_EXECUCAO')


def test_reuso_de_run_id_e_de_backend_sao_recusados(caso):
    e, b = caso;c = CoordenadorModelo()
    assert c.executar(e, b)['estado'] == 'NAO_VALIDADO'
    assert c.executar(e, BackendModelo(b.observacoes))['codigo'] == 'EXECUCAO_MODELO_REUTILIZADA'
    assert CoordenadorModelo().executar(e, b)['codigo'] == 'EXECUCAO_MODELO_REUTILIZADA'


@pytest.mark.parametrize('stage,code', [(EtapaModelo.ABRIR, 'RECURSO_MODELO_INDISPONIVEL'),
    (EtapaModelo.OBSERVAR, 'RECURSO_MODELO_INDISPONIVEL'),
    (EtapaModelo.FECHAR, 'FECHAMENTO_DE_RECURSO_MODELO_FALHOU')])
def test_falhas_de_recursos_nao_produzem_conclusao_positiva(caso, stage, code):
    e, b = caso;b = BackendModelo(b.observacoes, falha_em=stage)
    validar((e, b), code)
    assert b.fechamentos_tentados == b.abertos
    assert b.fechados == (0 if stage in (EtapaModelo.ABRIR, EtapaModelo.FECHAR) else 1)


def test_backend_real_e_callbacks_externos_nao_podem_ser_habilitados_por_flag(caso):
    with pytest.raises(Falha, match='BACKEND_REAL_INDISPONIVEL_P0'):
        BackendRealIndisponivel(autorizado=True, ativo=True)
    validar((caso[0], SimpleNamespace(observar=lambda _: pytest.fail('CALLBACK_EXECUTADO'))),
            'BACKEND_REAL_INDISPONIVEL_P0')


def test_publicacao_nao_contem_campos_privados_ou_repr_de_objetos(caso):
    e, b = caso;out = CoordenadorModelo().executar(e, b);text = json.dumps(out)
    for private in (e.identidades[0].token.sid.decode(), e.laboratorio.raiz,
                    CONTEUDO.decode(), e.laboratorio.objeto.file_id.decode()):
        assert private not in text and private not in repr(e)
    assert all(key not in text for key in ('password', 'authentication_id', 'senha'))


def test_contadores_injetados_nao_vazam_texto_privado(caso):
    e, b = caso;b.abertos = 'SENTINELA_PRIVADA'
    out = CoordenadorModelo().executar(e, b)
    assert 'SENTINELA_PRIVADA' not in json.dumps(out)
    assert out['recursos_modelo'] == {'contadores_modelo_inconsistentes': True}


def test_modelo_nao_consulta_sistema_nem_token_real(caso, monkeypatch):
    import builtins
    import ctypes
    import subprocess
    from tools.aud_cpf_03_dacl01 import tokens
    def negar(*args, **kwargs):raise AssertionError('OPERACAO_REAL_PROIBIDA')
    monkeypatch.setattr(builtins, 'open', negar)
    monkeypatch.setattr(ctypes, 'WinDLL', negar, raising=False)
    monkeypatch.setattr(subprocess, 'Popen', negar)
    monkeypatch.setattr(tokens, 'atual', negar)
    validar(caso, 'CRITERIOS_COERENTES_SOMENTE_NO_MODELO', 'NAO_VALIDADO')


@pytest.mark.parametrize('argv,code', [([], 'AMBIENTE_DACL02_NAO_AUTORIZADO'),
    (['--ativo'], 'CONTRATO_MODELO_INVALIDO'),
    (['--senha', 'SENTINELA_PRIVADA'], 'CONTRATO_MODELO_INVALIDO'),
    (['--backend-real'], 'CONTRATO_MODELO_INVALIDO'),
    (['--modelo-sintetico'], 'CRITERIOS_COERENTES_SOMENTE_NO_MODELO')])
def test_cli_somente_modelo_nunca_habilita_operacao_real(argv, code, capsys):
    from .__main__ import main
    assert main(argv) == 2
    result = capsys.readouterr();out = json.loads(result.out)
    assert result.err == '' and 'SENTINELA_PRIVADA' not in result.out
    assert out['codigo'] == code and out['estado'] != 'APROVADO'
    assert out['P1_autorizado'] is False and out['backend_real_disponivel'] is False


def test_estados_possuem_vocabulario_requerido_sem_aprovacao_nativa(caso):
    assert {s.value for s in Estado} == {'APROVADO', 'REPROVADO', 'NAO_VALIDADO', 'BLOQUEADO', 'INCONCLUSIVO'}
    for error in (0, 2, 3, 5, 32, 33, 87):
        e, b = exemplo(RUN)
        out = CoordenadorModelo().executar(e, observacao(b, erro_win32=error))
        assert out['estado'] != 'APROVADO' and out['dacl_efetiva_homologada'] is False
