"""Regra por bloco aprovada (Abrolhos, relatório 575): blocos literais 0, D e E. Fixtures sintéticas."""
from datetime import date

import pytest
from pydantic import ValidationError

from conversor.domain.document_scope import EscopoDestinoDiagnostico, RegraEscopoBloco, UnidadeEscopoDestino
from conversor.web.service import PERFIS
from tests.bbz.conftest import recibo, unidade
from tests.bbz.test_abrolhos import cadastral, executar, financeiro, referencia, rows
from tests.bbz.cadastro_fixtures import ficha

JUL = [('CONDOMINIO JUL/2026', '100')]


def _u(bloco, numero, id='99000001'):
    return unidade(bloco=bloco, numero=numero, recibos=[recibo(id=id, due=date(2026, 7, 5), componentes=JUL)])


def test_regra_aprovada_no_perfil_com_blocos_literais_e_evidencias():
    regra = RegraEscopoBloco.model_validate(PERFIS['abrolhos']['escopo_por_bloco'])
    assert regra.blocos == ('0', 'D', 'E') and len(regra.evidencias_sha256) == 2


def test_blocos_da_regra_entram_sem_referencia_e_outro_bloco_fica_retido(tmp_path):
    raw = financeiro([_u('D', 'A00001', '99000001'), _u('E', 'B00001', '99000002'), _u('0', '1SS001', '99000003'),
                      _u('F', 'A00001', '99000004')])
    r = executar(tmp_path, raw, ref=None)
    escopo = r['escopo_destino']
    assert escopo['versao'] == 'escopo_destino_documental@1.2.0' and escopo['regra_bloco']['blocos'] == ['0', 'D', 'E']
    motivos = sorted(u['motivo_codigo'] for u in escopo['unidades'])
    assert motivos == ['BLOCO_FORA_DA_REGRA_DE_DESTINO'] + ['BLOCO_INCLUIDO_POR_REGRA_APROVADA'] * 3
    assert r['resumo']['dividas_efetivamente_geradas'] == 3
    cedentes = sorted(l[1] for l in rows(tmp_path)[1:])
    assert cedentes == ['BL0-UNI1SS001-788', 'BLD-UNIA00001-788', 'BLE-UNIB00001-788']
    bloqueadas = [d for d in r['decisoes'] if 'DESTINO_TORRE_NAO_COMPROVADO' in d['bloqueios']]
    assert len(bloqueadas) == 1
    assert r['manifesto_diagnostico']['escopo_destino']['regra_bloco']['unidades_incluidas'] == 3


@pytest.mark.parametrize('bloco', ['d', 'D1', 'DE', '00'])
def test_bloco_semelhante_nao_e_equivalente(tmp_path, bloco):
    r = executar(tmp_path, financeiro([_u(bloco, 'A00001')]), ref=None)
    assert r['resumo']['dividas_efetivamente_geradas'] == 0
    assert r['escopo_destino']['unidades'][0]['estado'] == 'nao_comprovado'


def test_referencia_com_outro_destino_prevalece_sobre_a_regra(tmp_path):
    raw = financeiro()
    r = executar(tmp_path, raw, ref=referencia(raw, produto='JARDINS DO BRASIL OUTRA TORRE'))
    (u,) = r['escopo_destino']['unidades']
    assert (u['estado'], u['motivo_codigo']) == ('nao_comprovado', 'REFERENCIA_DESTINO_CONFLITANTE')
    assert r['resumo']['dividas_efetivamente_geradas'] == 0


def test_prova_individual_continua_valendo_e_identificada(tmp_path):
    raw = financeiro()
    (u,) = executar(tmp_path, raw)['escopo_destino']['unidades']
    assert u['motivo_codigo'] == 'UNIDADE_NOME_RECIBO_E_DESTINO_DOCUMENTALMENTE_VINCULADOS' and not u['regra_bloco_sha256']


def test_modo_b_libera_cadastro_da_unidade_incluida_pela_regra(tmp_path):
    r = executar(tmp_path, financeiro(), ref=None, cadastro=cadastral([ficha(bloco='D', numero='A00001')]), modo='B')
    assert r['cadastro_bbz']['resumo'].get('unidades_financeiras_sem_escopo', 0) == 0
    assert next(iter(r['cadastro_bbz']['unidades'].values()))['estado'] != 'escopo_nao_comprovado'
    assert r['resumo']['dividas_efetivamente_geradas'] == 1


def test_contrato_recusa_regra_inconsistente():
    regra = RegraEscopoBloco(id='r', versao='1', blocos=('D',), responsavel='x', decidido_em=date(2026, 12, 11), fundamento='f')
    with pytest.raises(ValidationError):
        RegraEscopoBloco(id='r', versao='1', blocos=('D', 'D'), responsavel='x', decidido_em=date(2026, 12, 11), fundamento='f')
    with pytest.raises(ValidationError):
        UnidadeEscopoDestino(unidade_id='u', chave_original='D/1', estado='nao_comprovado', regra_bloco_sha256=regra.sha256)
    base = dict(administradora_id='a', condominio_candidato_id='c', codigo_destino='788', codigo_origem='575',
                perfil_saida_sha256=None, referencia_sha256=None, fonte_financeira_sha256='0' * 64, motivo_referencia='m')
    membro = UnidadeEscopoDestino(unidade_id='u', chave_original='D/1', estado='comprovado_documentalmente',
                                  motivo_codigo='BLOCO_INCLUIDO_POR_REGRA_APROVADA', regra_bloco_sha256=regra.sha256)
    assert EscopoDestinoDiagnostico(**base, versao='escopo_destino_documental@1.2.0', regra_bloco=regra,
                                    unidades=(membro,)).permitidas == {'u'}
    with pytest.raises(ValidationError):  # sem a regra, a unidade não pode citar hash de regra
        EscopoDestinoDiagnostico(**base, unidades=(membro,))
