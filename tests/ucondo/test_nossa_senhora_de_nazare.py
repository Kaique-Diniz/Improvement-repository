"""Nossa Senhora de Nazaré (IN HOUSE 2, uCondo): "Bloco 01 apto 12", parcelas de acordo; só documentos fictícios."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.text_support import ContextoLeitura
from conversor.readers.ucondo_pdf import FORMATO, LeitorUcondoInadimplentesPDF
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.ucondo.test_monte_das_araucarias import linha_valores, relatorio as relatorio_ucondo
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'nossa_senhora_de_nazare'
NOME = 'Condomínio Nossa Senhora de Nazaré'
REF = date(2026, 10, 29)
SUFIXO = 'CONDOMINIO NOSSA SENHORA DE NAZARE'
LOTES = (('01', '49', ('PESSOA FICTICIA', '529.982.247-25', '(16)  3333-4444', 'f@example.invalid'),
          [('Acordo 123 - Parcela 1/3', '10/10/2025', linha_valores(262.65)),
           ('Acordo 123 - Parcela 2/3', '10/12/2025', linha_valores(535.89)),
           ('Acordo 123 - Parcela 3/3', '10/12/2025', linha_valores(535.89)),
           ('Ref. Julho de 2026', '20/07/2026', linha_valores(105)),
           ('Ref. Setembro de 2026', '20/09/2026', linha_valores(105))]),
         ('44', '44', ('PESSOA FICTICIA DOIS', None, '(9)  9999-9999', None),
          [('Ref. Outubro de 2026', '20/10/2026', linha_valores(105))]))


def relatorio(lotes=LOTES):
    return relatorio_ucondo(lotes, nome=NOME, rotulo='Bloco {} apto {}')


def test_perfil_prazo_61_regua_672_acordos_incluidos():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['aliases'], p['dias'], p['exclusoes'], p['origem_regua']['linha'],
            p['ucondo_parcelas_acordo']) == ('ucondo_pdf', 'adm_in_house_2', [NOME], 61, [], 672, 'incluir')
    assert 'ucondo_parcelas_acordo' not in PERFIS['monte_das_araucarias']


def test_reconhece_pelo_nome_impresso():
    assert reconhecer(relatorio())[0]['id'] == PERFIL


@pytest.mark.parametrize('politica,codigo,gravidade', [
    ('reter', 'UCONDO_PARCELA_DE_ACORDO_NAO_VALIDADA', 'critico'),
    ('incluir', 'UCONDO_PARCELA_DE_ACORDO_INCLUIDA', 'informativo')])
def test_bloco_apto_telefone_com_dois_espacos_e_parcela_de_acordo(politica, codigo, gravidade):
    p = PERFIS[PERFIL]
    lote = LeitorUcondoInadimplentesPDF(NOME, politica).ler(relatorio(), contexto=ContextoLeitura(
        p['condominio_id'], p['administradora_id'], FORMATO, 'x', PERFIL))
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('01', '49'), ('44', '44')]
    assert [(t.ddd, t.numero) for t in lote.pessoas[0].contato.telefones] == [('16', '33334444')]
    acordos = [b for b in lote.boletos if b.competencia is None]
    assert len(acordos) == 3 and len({b.identificador for b in acordos}) == 3
    marcas = [(r.codigo, r.gravidade) for r in lote.ressalvas if r.codigo.startswith('UCONDO_PARCELA')]
    assert marcas == [(codigo, gravidade)] * 3


def test_politica_de_acordo_desconhecida_e_recusada():
    with pytest.raises(ValueError):
        LeitorUcondoInadimplentesPDF(NOME, 'talvez')


def test_conversao_inclui_parcelas_de_acordo_pelo_prazo(tmp_path):
    r = analisar(relatorio(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='nsn_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    # 20/09/2026 tem 39 dias e 20/10/2026 tem 9 (fora); a unidade 44 não tem dívida no prazo.
    assert sorted((d['COMPLEMENTO'], d['VENCIMENTO'].strftime('%Y-%m-%d'), d['VL_PARCELA']) for d in dividas) == [
        ('BL01-UNI0049', '2025-10-10', 262.65), ('BL01-UNI0049', '2025-12-10', 535.89),
        ('BL01-UNI0049', '2025-12-10', 535.89), ('BL01-UNI0049', '2026-07-20', 105)]
    assert {d['NM_DIVIDA_CEDENTE'] for d in dividas if d['VENCIMENTO'].month == 7} == {'COTA 07/2026 - 4'}
    assert {(d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE']) for d in dividas} == {('IN HOUSE_2', SUFIXO)}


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
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-29', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
