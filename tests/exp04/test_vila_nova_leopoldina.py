"""Vila Nova Leopoldina I (Adcip, relatórios BBZ 948): identidade, prazo 30, códigos do
template e grafia "Tx. Condomínio Mmm/AAAA". Fixtures sintéticas."""
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook

from conversor.application.debt_descriptions import POLITICAS_BBZ, interpretar_recibo
from conversor.domain.vila_nova_leopoldina import codigos
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade, xlsx  # noqa: F401 (fixture)

PERFIL = 'vila_nova_leopoldina_i'
REF = date(2026, 12, 11)


def _fin(unidades, **kw):
    p = PERFIS[PERFIL]
    return planilha(unidades, codigo=kw.get('codigo', p['codigo_origem_documentado']), nome=kw.get('nome', p['aliases'][0]))


def _linhas(destino):
    wb = load_workbook(destino / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx', data_only=True)
    try:
        ws = wb['Dados']; h = [c.value for c in ws[1]]
        return [dict(zip(h, (c.value for c in row))) for row in ws.iter_rows(min_row=2)]
    finally:
        wb.close()


def test_perfil_exp04_adcip_com_prazo_30():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and p['familia'] == 'bbz_exp04' and p['administradora_id'] == 'adm_adcip'
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('948', 30, 101)
    assert p['politica_descricoes'] == 'descricao_obrigacao_bbz_condominio@1.4.0'


def test_reconhece_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin([unidade('A0011', bloco='01', recibos=[recibo('90000001')])]))
    assert (perfil['id'], codigo, leitor) == (PERFIL, '948', 'bbz_inadimplencia_xlsx_v1')


def test_nome_com_codigo_de_outro_condominio_e_recusado():
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin([unidade('A0011', bloco='01', recibos=[recibo('90000001')])], codigo='1145'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('bloco,unidade_,esperado', [
    ('01', 'A0011', ('A00111A0011156', 'Blo01-UniA0011')),
    ('02', 'A0054', ('A00542A0054156', 'Blo02-UniA0054')),
    ('02', 'V0001', ('V00012V0001156', 'Blo02-UniV0001'))])
def test_codigos_do_template(bloco, unidade_, esperado):
    assert codigos(bloco, unidade_) == esperado


@pytest.mark.parametrize('bloco,unidade_', [('1', 'A0011'), ('03', 'A0011'), ('0', 'A0011'), ('01', 'B0011'), ('01', 'A011')])
def test_bloco_ou_unidade_fora_do_template_nao_e_codificado(bloco, unidade_):
    with pytest.raises(ValueError):
        codigos(bloco, unidade_)


def test_politica_14_comprova_competencia_tx_condominio_e_mantem_anteriores():
    assert 'descricao_obrigacao_bbz_condominio@1.3.0' in POLITICAS_BBZ
    nova = POLITICAS_BBZ['descricao_obrigacao_bbz_condominio@1.4.0']
    ids = {r.id for r in nova.regras}
    assert {'tx_condominio_documental', 'consumo_agua_medido', 'consumo_gas_medido'} <= ids
    assert not ids & {'multa_regimental'}  # históricos raros seguem não reconhecidos


def test_conversao_prazo_estrito_codigos_e_competencia(tmp_path):
    r = analisar(_fin([unidade('A0011', bloco='01', recibos=[
        recibo('90000001', due=REF - timedelta(days=31), componentes=[
            ('Tx. Condomínio Nov/2026', '100.00'), ('Fundo de Reserva Nov/2026', '10.00'),
            ('Consumo Água 09/10 a 10/11 12,50 M3', '30.00')]),
        recibo('90000002', due=REF - timedelta(days=30), componentes=[('Tx. Condomínio Nov/2026', '100.00')])])]),
        PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL), processamento_id='ficticio', destino=tmp_path)
    assert r['perfil'] == PERFIL
    assert r['codificacao_template']['perfil_id'] == 'vila_nova_leopoldina_i_template_diagnostico'
    (l,) = _linhas(tmp_path)  # 30 dias exatos não passam (> 30)
    assert (l['CEDENTE'], l['COMPLEMENTO'], l['NM_CONTRATO_CEDENTE']) == (
        'A00111A0011156', 'Blo01-UniA0011', 'A00111A0011156')
    assert (l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE'], l['NM_DIVIDA_CEDENTE']) == (
        'ADCIP', 'VILA NOVA LEOPOLDINA I', 'COTA 11/2026')
    assert str(l['VL_PARCELA']) in ('140', '140.0', '140.00')
    codigos_ocorrencias = {o['codigo'] for o in r['ocorrencias']}
    assert 'BBZ_HISTORICO_NAO_RECONHECIDO_OU_AMBIGUO' not in codigos_ocorrencias
