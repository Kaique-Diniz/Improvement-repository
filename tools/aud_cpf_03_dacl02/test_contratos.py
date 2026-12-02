"""Recusas de contratos incompletos/tipos indevidos, sem identidade ou SO real."""
from dataclasses import replace
import json
import pytest

from .acesso import BackendModelo
from .contratos import Codigo, Estado, Falha
from .coordenador import CoordenadorModelo, resultado
from .exemplo import exemplo
from .test_modelos import RUN, observacao, validar


@pytest.fixture
def caso():
    return exemplo(RUN)


@pytest.mark.parametrize('field,value', [('sessao', True), ('sessao', -1),
    ('authentication_id', (1,)), ('authentication_id', (True, 0)),
    ('verificado', 1), ('thread_impersonando', 'nao'),
    ('privilegio_especial_habilitado', 0), ('momento', 'agora')])
def test_identidades_incompletas_nao_sao_convertidas_para_valores_elegiveis(caso, field, value):
    e, b = caso;a, identity_b = e.identidades
    validar((replace(e, identidades=(a, replace(identity_b, **{field: value}))), b),
            'CONTRATO_MODELO_INVALIDO')


@pytest.mark.parametrize('sid', [b'', 'SID_TEXTUAL', 123])
def test_sid_ausente_ou_textual_nao_prova_identidade(caso, sid):
    e, b = caso;a, identity_b = e.identidades
    identity_b = replace(identity_b, token=replace(identity_b.token, sid=sid))
    validar((replace(e, identidades=(a, identity_b)), b), 'TOKEN_MODELO_NAO_VERIFICADO')


@pytest.mark.parametrize('changes', [{'abriu': 1}, {'leu': 'sim'}, {'erro_win32': True},
    {'erro_win32': -1}, {'bytes_lidos': 'DADO_PRIVADO'}, {'origem_negacao': 'IGNORADA'}])
def test_observacoes_com_tipos_invalidos_nao_geram_evidencia(caso, changes):
    e, b = caso
    validar((e, observacao(b, **changes)), 'CONTRATO_MODELO_INVALIDO')


@pytest.mark.parametrize('index', [0, 1, 2, 3])
def test_evento_com_tempo_fora_da_execucao_e_recusado(caso, index):
    e, b = caso
    validar((e, observacao(b, index, momento=999)), 'CORRELACAO_TEMPORAL_INSUFICIENTE')


def test_eventos_temporalmente_invertidos_sao_recusados(caso):
    e, b = caso
    validar((e, observacao(b, 2, momento=2)), 'CORRELACAO_TEMPORAL_INSUFICIENTE')


@pytest.mark.parametrize('count', [0, 1, 3, 5])
def test_eventos_ausentes_ou_extras_nao_completam_as_duas_repeticoes(caso, count):
    e, b = caso;items = b.observacoes[:count] if count <= 4 else b.observacoes+(b.observacoes[-1],)
    validar((e, BackendModelo(items)), 'OBSERVACAO_NAO_EXECUTADA')


@pytest.mark.parametrize('changes', [{'repeticao': 2}, {'papel': 'A'}])
def test_papel_e_repeticao_nao_sao_inferidos_pela_ordem(caso, changes):
    e, b = caso;p = replace(b.observacoes[1].pedido, **changes)
    code = 'EVIDENCIA_DE_OUTRA_EXECUCAO' if 'repeticao' in changes else 'CONTRATO_MODELO_INVALIDO'
    validar((e, observacao(b, pedido=p)), code)


def test_as_duas_contas_nao_podem_compartilhar_authentication_id(caso):
    e, b = caso;a, identity_b = e.identidades
    validar((replace(e, identidades=(a, replace(identity_b, authentication_id=a.authentication_id))), b),
            'CORRELACAO_TEMPORAL_INSUFICIENTE')


def test_backend_nao_aceita_protocolo_injetado_em_instancia(caso):
    e, b = caso
    b.observar = lambda _: pytest.fail('CALLBACK_EXTERNO_EXECUTADO')
    b.resumo = lambda: {'senha': 'DADO_PRIVADO'}
    out = validar((e, b), 'CRITERIOS_COERENTES_SOMENTE_NO_MODELO', 'NAO_VALIDADO')
    assert 'DADO_PRIVADO' not in json.dumps(out)


def test_campos_publicos_nunca_autorizam_p1_mesmo_com_pedido_de_aprovacao():
    out = resultado(Codigo.COERENTE, Estado.APROVADO)
    assert out['estado'] == 'NAO_VALIDADO'
    assert out['P1_autorizado'] is out['dacl_efetiva_homologada'] is False


def test_excecao_com_codigo_arbitrario_e_reduzida_a_codigo_seguro():
    error = Falha('senha=SENTINELA_PRIVADA', Estado.APROVADO)
    assert str(error) == 'CONTRATO_MODELO_INVALIDO'
    assert error.estado == Estado.BLOQUEADO
