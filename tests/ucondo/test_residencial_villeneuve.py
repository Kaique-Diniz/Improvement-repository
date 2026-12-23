"""Residencial Villeneuve (IN HOUSE 2, uCondo): unidade do síndico excluída; e-mails com ";"; só dados fictícios."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.text_support import ContextoLeitura
from conversor.readers.ucondo_pdf import LeitorUcondoInadimplentesPDF
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.ucondo.test_monte_das_araucarias import linha_valores, relatorio as relatorio_ucondo
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'residencial_villeneuve'
NOME = 'Residencial Villeneuve'
REF = date(2026, 10, 28)
SUFIXO = 'RESIDENCIAL VILLENEUVE'
LOTES = (('01', '100', ('SINDICO FICTICIO', '529.982.247-25', '(16) 90000-0001', 's@example.invalid'),
          [('Ref. Julho de 2026', '10/07/2026', linha_valores(400))]),
         ('01', '287', ('PESSOA FICTICIA', '111.444.777-35', '(16) 90000-0002', 'f@example.invalid;abc'),
          [('Ref. Julho de 2026', '10/07/2026', linha_valores(400)),                # 110 dias
           ('Acordo 12 - Parcela 1/6', '27/08/2026', linha_valores(150)),           # 62 dias
           ('Acordo 12 - Parcela 2/6', '28/08/2026', linha_valores(150))]),         # 61 dias: fora
         ('01', '118', ('OUTRA PESSOA FICTICIA', '11.222.333/0001-81', None, 'g@exampleinvalid'),
          [('Ref. Junho de 2026', '10/06/2026', linha_valores(380))]))


def relatorio(lotes=LOTES):
    return relatorio_ucondo(lotes, nome=NOME, rotulo='Bloco {} apto {}')


def test_perfil_prazo_61_regua_557_exclui_unidade_do_sindico():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['aliases'], p['dias'], p['origem_regua']['linha'],
            p['ucondo_parcelas_acordo']) == ('ucondo_pdf', 'adm_in_house_2', [NOME], 61, 557, 'incluir')
    assert p['exclusoes'] == [{'id': 'residencial_villeneuve_unidade_sindico', 'tipo': 'unidade_original',
                               'bloco': '01', 'unidade': '100'}]


def test_email_com_ponto_e_virgula_separa_e_audita_fragmento():
    lote = LeitorUcondoInadimplentesPDF(NOME).ler(relatorio(), contexto=ContextoLeitura('c', 'a', 'f', 'x', 'p'))
    emails = {p.nome: p.contato.emails for p in lote.pessoas}
    assert emails['PESSOA FICTICIA'] == ('f@example.invalid',)
    assert emails['OUTRA PESSOA FICTICIA'] == ()
    alertas = sorted(r.valores_originais for r in lote.ressalvas if r.codigo == 'UCONDO_EMAIL_NAO_RECONHECIDO')
    assert alertas == [('f@example.invalid;abc',), ('g@exampleinvalid',)]
    assert all(r.gravidade == 'alerta' for r in lote.ressalvas if r.codigo == 'UCONDO_EMAIL_NAO_RECONHECIDO')


def test_email_valido_e_varios_enderecos():
    lotes = (('01', '287', ('PESSOA FICTICIA', '111.444.777-35', None, 'f@example.invalid;g@example.invalid'),
              [('Ref. Julho de 2026', '10/07/2026', linha_valores(400))]),)
    lote = LeitorUcondoInadimplentesPDF(NOME).ler(relatorio(lotes), contexto=ContextoLeitura('c', 'a', 'f', 'x', 'p'))
    assert lote.pessoas[0].contato.emails == ('f@example.invalid', 'g@example.invalid')
    assert not [r for r in lote.ressalvas if r.codigo == 'UCONDO_EMAIL_NAO_RECONHECIDO']


def test_conversao_sem_unidade_do_sindico(tmp_path):
    assert reconhecer(relatorio())[0]['id'] == PERFIL
    r = analisar(relatorio(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='rvn_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert sorted((d['CEDENTE'], d['VENCIMENTO'].strftime('%Y-%m-%d'), d['VL_PARCELA']) for d in dividas) == [
        (f'BL01-UNI0118-{SUFIXO}', '2026-06-10', 380), (f'BL01-UNI0287-{SUFIXO}', '2026-07-10', 400),
        (f'BL01-UNI0287-{SUFIXO}', '2026-08-27', 150)]
    assert not any('UNI0100' in d['CEDENTE'] for d in dividas)


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', relatorio())})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-28', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
