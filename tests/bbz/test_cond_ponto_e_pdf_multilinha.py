"""Histórico "COND. MÊS/AAAA" e histórico quebrado em linhas no PDF BBZ.

Fixtures integralmente sintéticas: nenhum recibo, unidade ou nome real.
"""
from decimal import Decimal
from types import SimpleNamespace

import pytest

from conversor.application.debt_descriptions import (
    POLITICAS_BBZ, POLITICA_BBZ_CONDOMINIO_V11, POLITICA_BBZ_CONDOMINIO_V12, interpretar_recibo,
)
from conversor.readers import bbz_xlsx
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS
from tests.bbz.conftest import recibo, unidade
from tests.bbz.test_bbz_reader import ler


def lote(xlsx, historias):
    return ler(xlsx([unidade(recibos=[recibo(componentes=[(h, '10.00') for h in historias])])]))


@pytest.mark.parametrize('texto,esperado', [
    ('COND. OUTUBRO/2026', 'COTA 10/2026'), ('COND. MARÇO/2026', 'COTA 03/2026'),
    ('cond. fev/2026', 'COTA 02/2026'), ('COND. 7/2026', 'COTA 07/2026')])
def test_cond_ponto_competencia_explicita(xlsx, texto, esperado):
    r = interpretar_recibo(lote(xlsx, [texto, 'SÍNDICO PROFISSIONAL', 'LEITURA DE GÁS']).boletos[0],
                           politica=POLITICA_BBZ_CONDOMINIO_V12)
    assert r.descricao == esperado and r.estado == 'comprovada' and r.classificacao == 'cota_condominial'
    # Componentes acessórios continuam auditados como não reconhecidos.
    assert 'BBZ_HISTORICO_NAO_RECONHECIDO_OU_AMBIGUO' in r.alertas
    assert 'BBZ_CLASSIFICACAO_DESCRICAO_PENDENTE' not in r.alertas
    assert r.politica_versao == '1.2.0'


@pytest.mark.parametrize('historias', [['COND.'], ['COND. R'], ['COND. OUTUBRO/26'],
    ['COND. OUTUBRO/2026', 'COND. SETEMBRO/2026'], ['LEITURA DE GÁS', 'MULTA INFRAÇÃO-08/10/2026']])
def test_cond_ponto_truncado_conflitante_ou_ausente_fica_neutro(xlsx, historias):
    b = lote(xlsx, historias).boletos[0]
    r = interpretar_recibo(b, politica=POLITICA_BBZ_CONDOMINIO_V12)
    assert r.descricao == f'RECIBO {b.identificador}' and r.estado == 'pendente' and r.competencia is None


def test_versoes_anteriores_reproduziveis_e_perfil_panorama_explicito(xlsx):
    b = lote(xlsx, ['COND. OUTUBRO/2026']).boletos[0]
    assert interpretar_recibo(b, politica=POLITICA_BBZ_CONDOMINIO_V11).descricao == f'RECIBO {b.identificador}'
    assert POLITICAS_BBZ['descricao_obrigacao_bbz_condominio@1.1.0'] is POLITICA_BBZ_CONDOMINIO_V11
    assert PERFIS['panorama_diadema_club']['politica_descricoes'] == 'descricao_obrigacao_bbz_condominio@1.2.0'


STARTS = (8, 23, 39, 52, 61, 89, 100, 114, 129, 139, 152, 162)
VALORES = ('100,00', '100,00', '0,00', '0,00', '0,00', '100,00')
WIDGET = '  Atendimento'


def placed(values, largura=190):
    out = [' '] * largura
    for start, value in zip(STARTS, values):
        out[start:start + len(str(value))] = str(value)
    return ''.join(out).rstrip()


def cont(texto, extra=''):
    linha = ' ' * STARTS[4] + texto
    return (linha.ljust(150) + extra) if extra else linha


def lanc(recibo, conta, historico, venc='', emissao=''):
    return placed((recibo, venc, emissao, conta, historico, 'R$', *VALORES))


def carregar(monkeypatch, linhas):
    import pypdf

    class Page:
        def extract_text(self, extraction_mode=None):
            return '\n'.join(linhas)

    class Pdf:
        is_encrypted = False
        pages = (Page(),)
    monkeypatch.setattr(pypdf, 'PdfReader', lambda *a, **k: Pdf())
    monkeypatch.setattr(bbz_xlsx.SondadorLocal, 'sondar', lambda *a, **k: SimpleNamespace(
        tipo='pdf_texto', bloqueios=(), completo=True,
        fragmentos=tuple(SimpleNamespace(texto=p.extract_text()) for p in Pdf.pages)))
    _, aba, _ = bbz_xlsx.carregar_pdf(b'%PDF-synthetic-fixture')
    return [r for r in aba.rows if r[0].value and str(r[0].value).strip().isdigit()]


def cabecalho(n_total=4):
    total = Decimal('100.00') * n_total
    valores = (f'{total:.2f}'.replace('.', ','),) * 2 + ('0,00',) * 3 + (f'{total:.2f}'.replace('.', ','),)
    return valores


def documento(corpo, n=4):
    tot = cabecalho(n)
    return ['Condomínio: 9999 - CONDOMINIO SINTETICO',
            'Período de 01/10/2026 00:00:00 a 31/10/2026 23:59:59',
            placed(('Recibo', 'Vencimento', 'Emissão', 'Conta', 'Histórico', 'Moeda',
                    'Valor', 'Valor', 'Multa', 'Correção', 'Juros', 'Total')),
            'Bloco: Z9 Unidade: 000001 TITULAR SINTETICO', *corpo,
            placed(('', '', '', '', 'Total do Recibo:', 'R$', *tot)),
            placed(('', '', '', '', 'Total Geral da Unidade:', 'R$', *tot))]


def test_pdf_reune_historico_centralizado_em_varias_linhas(monkeypatch):
    corpo = [lanc('12345678', '1234', 'COND.', venc='15/10/2026', emissao='123456'), cont('OUTUBRO/2026'), '', '',
             cont('CONSUMO AGUA'), lanc('12345678', '1234', '09/10 A 10/10 12'), cont('m3'), '', '',
             lanc('12345678', '12345', 'SÍNDICO'), cont('PROFISSIONAL', WIDGET), '', '',
             lanc('12345678', '1234', 'MULTA INFRAÇÃO-'), cont('08/10/2026')]
    rows = carregar(monkeypatch, documento(corpo))
    assert [r[4].value for r in rows] == ['COND. OUTUBRO/2026', 'CONSUMO AGUA 09/10 A 10/10 12 m3',
                                         'SÍNDICO PROFISSIONAL', 'MULTA INFRAÇÃO-08/10/2026']
    # A conta é o último token numérico antes do histórico, não o código de emissão.
    assert [r[3].value for r in rows] == ['1234', '1234', '12345', '1234']
    assert all(r[11].value == Decimal('100.00') for r in rows)


def test_pdf_empate_de_distancia_nao_atribui_texto(monkeypatch):
    corpo = [lanc('12345678', '1234', 'COND.', venc='15/10/2026'), '', cont('TEXTO SOLTO'), '',
             lanc('12345678', '1234', 'LEITURA DE GÁS')]
    rows = carregar(monkeypatch, documento(corpo, n=2))
    assert [r[4].value for r in rows] == ['COND.', 'LEITURA DE GÁS']


def test_pdf_continuacao_nao_cruza_subtotal(monkeypatch):
    linhas = documento([lanc('12345678', '1234', 'SÍNDICO', venc='15/10/2026')], n=1)
    linhas.insert(-1, cont('PROFISSIONAL'))  # depois do "Total do Recibo": outro bloco
    rows = carregar(monkeypatch, linhas)
    assert [r[4].value for r in rows] == ['SÍNDICO']


def test_pdf_linha_monetaria_solta_continua_falhando(monkeypatch):
    linhas = documento([lanc('12345678', '1234', 'SÍNDICO', venc='15/10/2026')], n=1)
    linhas.insert(3, cont('12,34 M3'))  # antes de qualquer lançamento
    with pytest.raises(ErroLeitura, match='BBZ_LINHA_NAO_RECONHECIDA'):
        carregar(monkeypatch, linhas)


def test_panorama_codigos_template_e_vencimento_quando_descricao_neutra(tmp_path):
    from datetime import date, timedelta
    from openpyxl import load_workbook
    from tests.bbz.conftest import planilha
    from conversor.web.service import PedidoDiagnostico, analisar
    p = PERFIS['panorama_diadema_club']; ref = date(2026, 11, 9)
    fin = planilha([dict(unidade('000101', bloco='A1', recibos=[
        recibo('90000001', due=date(2026, 10, 5), componentes=[('COND. OUTUBRO/2026', '110.00'), ('LEITURA DE GÁS', '5.00')]),
        recibo('90000002', due=date(2026, 9, 10), componentes=[('LEITURA DE GÁS', '15.00'), ('DESCONTO DE GÁS', '-1.00')]),
    ]))], codigo=p['codigo_origem_documentado'], nome=p['aliases'][0])
    r = analisar(fin, PedidoDiagnostico(data_ref=ref, modo='A', condominio='panorama_diadema_club'),
                 processamento_id='ficticio', destino=tmp_path / 'saida')
    rot = {v['identificador_origem']: v for v in r['rotulos_template'].values()}
    assert rot['90000001']['rotulo'] == 'COTA 10/2026' and rot['90000001']['base'] == 'natureza_documental_bbz'
    # Sem cota comprovada: mês do vencimento só como apresentação; competência segue ausente.
    assert rot['90000002']['rotulo'] == 'COTA 09/2026' and rot['90000002']['competencia'] is None
    assert rot['90000002']['base'] == 'vencimento_apresentacao_bbz_descricao_neutra'
    wb = load_workbook(tmp_path / 'saida' / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx', data_only=True)
    try:
        ws = wb['Dados']; h = [c.value for c in ws[1]]
        linhas = [dict(zip(h, (c.value for c in row))) for row in ws.iter_rows(min_row=2)]
    finally:
        wb.close()
    assert {(l['CEDENTE'], l['COMPLEMENTO'], l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) for l in linhas} == {
        ('BLA1-UNID0101-653', 'BLA1-UNID0101', 'GRAICHE_2', 'COND. PANORAMA DIADEMA CLUB')}
    assert sorted(l['NM_DIVIDA_CEDENTE'] for l in linhas) == ['COTA 09/2026', 'COTA 10/2026']
