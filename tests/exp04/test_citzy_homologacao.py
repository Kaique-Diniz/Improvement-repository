"""Citzy Paulista: códigos do template (R, NR, LJ) e COTA pelo mês do vencimento. Fixtures sintéticas."""
from datetime import date

import pytest
from openpyxl import load_workbook

from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar
from tests.bbz.conftest import planilha, recibo, unidade

PERFIL = 'citzy_paulista'
REF = date(2026, 11, 9)


def _gerar(tmp_path, unidades):
    p = PERFIS[PERFIL]
    fin = planilha(unidades, codigo=p['codigo_origem_documentado'], nome=p['aliases'][0])
    return analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL),
                    processamento_id='ficticio', destino=tmp_path / 'saida')


def test_citzy_codigos_template_e_cota_pelo_vencimento(tmp_path):
    r = _gerar(tmp_path, [
        unidade('000113', bloco='R', recibos=[
            recibo('90000001', due=date(2026, 9, 10), componentes=[('COTA CONDOMINIAL', '300.00'), ('IPTU', '20.00'),
                                                                   ('FUNDO DE RESERVA', '30.00')])]),
        unidade('000020', bloco='NR', recibos=[
            recibo('90000002', due=date(2026, 8, 10), componentes=[('IPTU', '50.00')])]),
        unidade('LJ0001', bloco='LJ', recibos=[
            recibo('90000003', due=date(2026, 7, 10), componentes=[('COTA CONDOMINIAL', '900.00')])])])
    assert r['manifesto_diagnostico']['identificadores_sinteticos_nao_integrar'] is False
    assert r['codificacao_template']['perfil_id'] == 'citzy_paulista_template_diagnostico'
    rot = {v['identificador_origem']: v for v in r['rotulos_template'].values()}
    # "COTA CONDOMINIAL" sem mês não comprova competência: mês do vencimento só como apresentação.
    assert [rot[i]['rotulo'] for i in ('90000001', '90000002', '90000003')] == [
        'COTA 09/2026', 'COTA 08/2026', 'COTA 07/2026']
    assert all(rot[i]['competencia'] is None for i in rot)
    wb = load_workbook(tmp_path / 'saida' / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx', data_only=True)
    try:
        ws = wb['Dados']; h = [c.value for c in ws[1]]
        linhas = [dict(zip(h, (c.value for c in row))) for row in ws.iter_rows(min_row=2)]
    finally:
        wb.close()
    assert {(l['CEDENTE'], l['COMPLEMENTO'], l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) for l in linhas} == {
        ('BLR-UNI0113-CONDOMINIO CITZY PAULISTA', 'BLR-UNI0113', 'BBZ', 'CONDOMINIO CITZY PAULISTA'),
        ('BLNR-UNI0020-CONDOMINIO CITZY PAULISTA', 'BLNR-UNI0020', 'BBZ', 'CONDOMINIO CITZY PAULISTA'),
        ('BLLJ-LJ0001-CONDOMINIO CITZY PAULISTA', 'BLLJ-LJ0001', 'BBZ', 'CONDOMINIO CITZY PAULISTA')}


@pytest.mark.parametrize('bloco,numero', [('LJ', 'LJ001'), ('LJ', '000001'), ('R', '012345'), ('A', '000101')])
def test_citzy_forma_nao_documentada_nao_recebe_codigo(tmp_path, bloco, numero):
    try:
        r = _gerar(tmp_path, [unidade(numero, bloco=bloco, recibos=[recibo('90000001', due=date(2026, 9, 10))])])
    except ErroLeitura:
        return
    (u,) = r['codificacao_template']['unidades'].values()
    assert u['estado'] != 'codificado' and not u['cedente'].startswith('BL')
