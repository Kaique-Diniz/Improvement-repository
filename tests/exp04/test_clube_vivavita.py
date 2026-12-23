"""Clube Vivavita (BBZ 7367, Auxiliadora Predial): relação analítica de pendentes em PDF paisagem (/Rotate 90),
emitida por unidade sem fechamento do condomínio; sem cadastro; AJ retido; data no histórico não é vencimento.
Fixtures sintéticas."""
from datetime import date
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader, PdfWriter

from conversor.adapters.pdf_texto import texto_layout
from conversor.readers.bbz_xlsx import LeitorBBZPDF
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ContextoLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.analitico_fixtures import componente, recibo, relatorio, total_recibo, total_unidade, unidade, valores as v
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'clube_vivavita'
REF = date(2026, 11, 13)
NOME = 'CONDOMINIO CLUBE VIVAVITA'
SUFIXO = 'CLUBE VIVAVITA'


def _paginas():
    # 0001: cota de 10/09 (64 dias) com reserva de churrasqueira datada no histórico e cota de 14/10 (30 dias, fora).
    # 0215: recibo AJ (retido) e recibo J (entra pelo prazo).
    return [[unidade('0', '0001'),
             recibo('9000001', '10/09/2026', '1', 'COTA CONDOMINIAL SET/2026', v('300,00')),
             componente('10', 'FUNDO DE RESERVA SET/2026', v('30,00')),
             componente('320', 'CHURRASQUEIRA 05/09/2026', v('50,00')),
             total_recibo(v('380,00')),
             recibo('9000002', '14/10/2026', '1', 'COTA CONDOMINIAL OUT/2026', v('300,00')),
             total_recibo(v('300,00')), total_unidade(v('680,00'))],
            [unidade('0', '0215', 'OUTRO TITULAR FICTICIO', '000.000.002-72'),
             recibo('9000003', '10/08/2026', '1', 'COTA CONDOMINIAL AGO/2026', v('200,00'), marcador='AJ'),
             total_recibo(v('200,00')),
             recibo('9000004', '10/07/2026', '1', 'COTA CONDOMINIAL JUL/2026', v('200,00'), marcador='J'),
             total_recibo(v('200,00')), total_unidade(v('400,00'))]]


def _girar(conteudo):
    escritor = PdfWriter(clone_from=PdfReader(BytesIO(conteudo)))
    for pagina in escritor.pages:
        pagina.rotate(90)
    saida = BytesIO()
    escritor.write(saida)
    return saida.getvalue()


def _fin(girar=True, codigo='7367', nome=NOME):
    bruto = relatorio(_paginas(), codigo=codigo, nome=nome)
    return _girar(bruto) if girar else bruto


def _ler(conteudo):
    return LeitorBBZPDF(permitir_sem_fechamento=True).ler(conteudo, contexto=ContextoLeitura('c', 'a', 'f', 'x', '7367'))


def test_perfil_exp04_auxiliadora_prazo_30_linha_397():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha'], p['codigo_origem_documentado'],
            p['inadimplencia_bbz_sem_fechamento_condominio'], p['apontamentos_retidos'], p['exclusoes']) == (
        'bbz_exp04', 'adm_auxiliadora_predial', 30, 397, '7367', True, ['AJ'], [])


def test_pagina_girada_tem_o_mesmo_texto_layout_e_a_mesma_leitura():
    girado, reto = _fin(), _fin(girar=False)
    paginas = PdfReader(BytesIO(girado)).pages
    assert paginas[0].get('/Rotate') == 90
    assert 'Condominio: 7367' in texto_layout(paginas[0], digest='g', indice=1)
    assert paginas[0].get('/Rotate') == 90  # a página original não é alterada
    a, b = _ler(girado), _ler(reto)
    assert [(x.vencimento, x.emissao, x.composicao.total_original) for x in a.boletos] == [
        (x.vencimento, x.emissao, x.composicao.total_original) for x in b.boletos]


def test_data_no_historico_nao_vira_vencimento_nem_abre_recibo():
    lote = _ler(_fin())
    datas = sorted(str(b.vencimento) for b in lote.boletos)
    assert datas == ['2026-07-10', '2026-08-10', '2026-09-10', '2026-10-14']
    (com_reserva,) = [b for b in lote.boletos if str(b.vencimento) == '2026-09-10']
    assert str(com_reserva.composicao.total_original) == '380.00' and len(com_reserva.composicao.itens) == 3


def test_reconhece_pelo_codigo_e_nome_sem_fechamento():
    assert reconhecer(_fin())[0]['id'] == PERFIL


def test_conversao_aj_retido_j_incluido_rotulo_numerado(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vvt_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL and r['resumo']['revisao'] == 1
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert sorted((d['CEDENTE'], d['VENCIMENTO'].strftime('%Y-%m-%d'), d['NM_DIVIDA_CEDENTE']) for d in dividas) == [
        (f'BL00-UNI0001-{SUFIXO}', '2026-09-10', 'COTA 09/2026 - 1'),
        (f'BL00-UNI0215-{SUFIXO}', '2026-07-10', 'COTA 07/2026 - 1')]
    assert all(not d['CPF'] for d in dividas)


def test_http(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('i.pdf', _fin())})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-11-13', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
