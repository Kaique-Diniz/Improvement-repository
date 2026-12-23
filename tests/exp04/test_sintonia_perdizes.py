"""Sintonia Perdizes (BBZ 1408): identidade, prazo 31 da régua, códigos de unidade e vaga do
template de setembro/2026 e vagas sem evidência mantidas provisórias. Fixtures sintéticas."""
from datetime import date
import json

import pytest

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade

PERFIL = 'sintonia_perdizes'
REF = date(2026, 10, 14)
SUFIXO = 'SINTONIA PERDIZES'
NOME_IMPRESSO = 'CONDOMINIO SINTONIA PERDIZES'


def _fin(unidades=None, codigo='1408', nome=NOME_IMPRESSO):
    return planilha(unidades or [unidade('000101', bloco='01', recibos=[recibo('90000001', due=date(2026, 9, 1))])],
                    codigo=codigo, nome=nome)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_bbz_prazo_31_da_regua():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1408', 31, 466)
    assert (p['politica_cobranca_status'], p['integracao_status']) == ('CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1408', 'bbz_inadimplencia_xlsx_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='1409'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('bloco,numero,complemento', [
    ('01', '000101', 'BL01-UNI0101'), ('02', '001204', 'BL02-UNI1204'), ('VG', 'VG0107', 'BL00-VG0107'),
    ('VG', 'VG0105', 'BL00-VG0105')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('VG', 'VAGA70'), ('VG', '000G05'), ('VG', '000105'), ('03', '000101'),
                                          ('01', 'VG0107'), ('00', 'VG0105')])
def test_formato_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')


def test_conversao_prazo_31_e_vaga_sem_evidencia_provisoria(tmp_path):
    fin = _fin([unidade('000101', bloco='01', recibos=[recibo('90000001', due=date(2026, 9, 12)),
                                                       recibo('90000002', due=date(2026, 9, 13))]),
                unidade('VAGA70', bloco='VG', recibos=[recibo('90000003', due=date(2026, 8, 10))])])
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='sintonia_ficticio', destino=tmp_path)
    assert r['perfil'] == PERFIL
    # 32 dias passa, 31 não (> 31).
    assert r['resumo']['elegivel'] == 2 and r['resumo']['nao_elegivel'] == 1
    estados = sorted((u['bloco_original'], u['estado'], u['motivo']) for u in r['codificacao_template']['unidades'].values())
    assert estados == [('01', 'codificado_para_teste', None),
                       ('VG', 'provisorio', 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')]
