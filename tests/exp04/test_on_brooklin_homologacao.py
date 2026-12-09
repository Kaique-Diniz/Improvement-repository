"""On Brooklin: cota com hífen, códigos do template e lojas LJ. Fixtures sintéticas."""
from datetime import date

import pytest
from openpyxl import load_workbook

from conversor.application.debt_descriptions import (POLITICA_BBZ_CONDOMINIO_V12, POLITICA_BBZ_CONDOMINIO_V13,
                                                     interpretar_recibo)
from conversor.export.identifiers import FormatoTipoUnidade
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar
from tests.bbz.conftest import planilha, recibo, unidade, xlsx  # noqa: F401 (fixture)
from tests.bbz.test_bbz_reader import ler

PERFIL = 'on_brooklin'
REF = date(2026, 11, 9)


def _boleto(xlsx, *historicos):
    return ler(xlsx([unidade(recibos=[recibo(componentes=[(h, '10.00') for h in historicos])])])).boletos[0]


@pytest.mark.parametrize('historico,competencia', [
    ('COTA CONDOMINIAL - OUT/2026', '2026-10'), ('COTA CONDOMINIAL - JAN/2025', '2025-01'),
    ('COTA CONDOMINIAL - 09/2026', '2026-09')])
def test_cota_com_hifen_comprova_competencia(xlsx, historico, competencia):
    d = interpretar_recibo(_boleto(xlsx, historico, 'FUNDO DE RESERVA'), politica=POLITICA_BBZ_CONDOMINIO_V13)
    assert d.estado == 'comprovada' and d.competencia == competencia
    assert d.descricao == f'COTA {competencia[5:]}/{competencia[:4]}'


@pytest.mark.parametrize('historico', ['COTA CONDOMINIAL - OUT', 'COTA CONDOMINIAL - OUT/26', 'COTA CONDOMINIAL -'])
def test_cota_hifen_truncada_nao_comprova(xlsx, historico):
    d = interpretar_recibo(_boleto(xlsx, historico), politica=POLITICA_BBZ_CONDOMINIO_V13)
    assert d.estado == 'pendente' and d.competencia is None


def test_versao_anterior_permanece_reproduzivel(xlsx):
    d = interpretar_recibo(_boleto(xlsx, 'COTA CONDOMINIAL - OUT/2026'), politica=POLITICA_BBZ_CONDOMINIO_V12)
    assert d.estado == 'pendente'
    assert PERFIS[PERFIL]['politica_descricoes'] == 'descricao_obrigacao_bbz_condominio@1.3.0'


@pytest.mark.parametrize('dados', [
    dict(tipo='literal', padrao_literal='LJ[0-9]{4}', prefixo_original='LJ'),
    dict(tipo='numerica', prefixo_original='lj'), dict(tipo='numerica', prefixo_original='LJ1')])
def test_prefixo_original_so_em_numerica_maiuscula(dados):
    with pytest.raises(ValueError):
        FormatoTipoUnidade(bloco_original='LJ', bloco_cedente='LJ', bloco_complemento='LJ', **dados)


def _gerar(tmp_path, unidades):
    p = PERFIS[PERFIL]
    fin = planilha(unidades, codigo=p['codigo_origem_documentado'], nome=p['aliases'][0])
    return analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL),
                    processamento_id='ficticio', destino=tmp_path / 'saida')


def test_on_brooklin_codigos_template_lojas_e_vencimento(tmp_path):
    r = _gerar(tmp_path, [
        unidade('000101', bloco='0', recibos=[
            recibo('90000001', due=date(2026, 10, 7), componentes=[('COTA CONDOMINIAL - OUT/2026', '100.00'),
                                                                   ('FUNDO DE RESERVA', '10.00')]),
            recibo('90000002', due=date(2026, 9, 7), componentes=[('CONSUMO GAS', '15.00')])]),
        unidade('LJ0002', bloco='LJ', recibos=[
            recibo('90000003', due=date(2026, 9, 7), componentes=[('COTA CONDOMINIAL - SET/2026', '200.00')])])])
    assert r['manifesto_diagnostico']['identificadores_sinteticos_nao_integrar'] is False
    assert r['codificacao_template']['perfil_id'] == 'on_brooklin_template_diagnostico'
    rot = {v['identificador_origem']: v for v in r['rotulos_template'].values()}
    assert rot['90000001']['rotulo'] == 'COTA 10/2026' and rot['90000001']['base'] == 'natureza_documental_bbz'
    # Sem cota comprovada: mês do vencimento só como apresentação; competência segue ausente.
    assert rot['90000002']['rotulo'] == 'COTA 09/2026' and rot['90000002']['competencia'] is None
    assert rot['90000003']['rotulo'] == 'COTA 09/2026'
    wb = load_workbook(tmp_path / 'saida' / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx', data_only=True)
    try:
        ws = wb['Dados']; h = [c.value for c in ws[1]]
        linhas = [dict(zip(h, (c.value for c in row))) for row in ws.iter_rows(min_row=2)]
    finally:
        wb.close()
    assert {(l['CEDENTE'], l['COMPLEMENTO'], l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) for l in linhas} == {
        ('BL00-UNI0101-CONDOMINIO ON BROOKLIN', 'BL00-UNI0101', 'BBZ', 'CONDOMINIO ON BROOKLIN'),
        ('BLLJ-UNI0002-CONDOMINIO ON BROOKLIN', 'BLLJ-UNI0002', 'BBZ', 'CONDOMINIO ON BROOKLIN')}


@pytest.mark.parametrize('bloco,numero', [('LJ', 'LJ12345'), ('LJ', 'L0001'), ('1', '000101')])
def test_on_brooklin_forma_nao_documentada_nao_recebe_codigo(tmp_path, bloco, numero):
    try:
        r = _gerar(tmp_path, [unidade(numero, bloco=bloco, recibos=[recibo('90000001', due=date(2026, 9, 7))])])
    except ErroLeitura:
        return
    (u,) = r['codificacao_template']['unidades'].values()
    assert u['estado'] != 'codificado' and not u['cedente'].startswith('BL')
