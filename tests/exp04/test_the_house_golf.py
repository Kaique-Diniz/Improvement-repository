"""The House Golf São Francisco (BBZ 1217): identidade, prazo 31 da régua, blocos NT/SL/VG/DEP do template de
outubro/2026 e prefixo BX sem regra documentada mantido provisório. Fixtures sintéticas."""
from datetime import date
import json

import pytest

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.cadastro_fixtures import cadastro, ficha
from tests.bbz.conftest import planilha, recibo, unidade

PERFIL = 'the_house_golf_sao_francisco'
REF = date(2026, 10, 27)
SUFIXO = 'THE HOUSE GOLF SAO FRANCISCO'


def _fin(unidades=None, codigo='1217', nome=SUFIXO):
    return planilha(unidades or [unidade('000101', bloco='SL', recibos=[recibo('90000001', due=date(2026, 8, 10))])],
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
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1217', 31, 350)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_inadimplencia_e_cadastro_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1217', 'bbz_inadimplencia_xlsx_v1')
    perfil, codigo, leitor = reconhecer(cadastro(codigo='001217', nome='THE HOUSE GOLF SAO FRANCISCO'), cadastro=True)
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1217', 'bbz_cadastro_geral_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='1218'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('bloco,numero,complemento', [
    ('NT', '000101', 'BLNT-UNI0101'), ('SL', '001502', 'BLSL-UNI1502'), ('VG', 'VG0012', 'BLVG-UNI0012'),
    ('0', 'DEP001', 'BLDEP-UNI0001')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('VG', 'BX0012'), ('VG', '000012'), ('0', '000101'), ('0', 'VG0012'),
                                          ('NT', 'VG0012'), ('A', '000101'), ('SL', '0012345')])
def test_formato_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')


def test_conversao_prazo_31_e_box_provisorio(tmp_path):
    fin = _fin([unidade('000101', bloco='SL', recibos=[recibo('90000001', due=date(2026, 9, 25)),
                                                       recibo('90000002', due=date(2026, 9, 26))]),
                unidade('BX0012', bloco='VG', recibos=[recibo('90000003', due=date(2026, 3, 10))])])
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='golf_ficticio', destino=tmp_path)
    assert r['perfil'] == PERFIL
    # 32 dias passa, 31 não (> 31).
    assert r['resumo']['elegivel'] == 2 and r['resumo']['nao_elegivel'] == 1
    estados = sorted((u['bloco_original'], u['estado'], u['motivo']) for u in r['codificacao_template']['unidades'].values())
    assert estados == [('SL', 'codificado_para_teste', None),
                       ('VG', 'provisorio', 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')]


def test_sem_aprovacao_de_integracao_saida_usa_identificadores_sinteticos(tmp_path, monkeypatch):
    monkeypatch.setitem(PERFIS, PERFIL, dict(PERFIS[PERFIL], integracao_status='PENDENTE_COMPROVACAO'))
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='golf_pendente', destino=tmp_path)
    assert all(u['estado'] != 'codificado_para_teste' for u in r['codificacao_template']['unidades'].values())


def test_conversao_com_cadastro(tmp_path):
    fin = _fin()
    cad = cadastro([ficha('000101', bloco='SL')], codigo='001217', nome='THE HOUSE GOLF SAO FRANCISCO')
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='golf_cad', destino=tmp_path,
                 cadastro=cad, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL and r['cadastro_bbz']['resumo']['documentos_validos_vinculados'] == 1
