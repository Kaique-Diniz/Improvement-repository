"""Residencial Spazio Clube (HABITACIONAL 2, relatório Habita em PDF): somente documentos fictícios."""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.export.identifiers import PerfilIdentificadores
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.sinteticos.layouts_sinteticos import pdf_posicionado
from tests.habitacional.test_colors_alto_da_lapa_ii_liverpool import brl, pagina
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'residencial_spazio_clube'
REF = date(2026, 10, 23)
SUFIXO = 'RESIDENCIAL SPAZIO CLUBE'
CAB = 'Condomínio: 2001 - SPAZIO CLUBE CNPJ: 00.000.000/0001-91'


def unidades():
    # 22/09/26 tem 31 dias (dentro); 23/09/26 tem 30 (fora). 03/000091 é outro jurídico na régua.
    return (('01', '000054', 'PESSOA FICTICIA UM', [('90000001', '22/09/26', 700, 'CONDOMINIO SETEMBRO/2026'),
                                                     ('90000002', '23/09/26', 710, 'CONDOMINIO SETEMBRO/2026')]),
            ('03', '000091', 'PESSOA FICTICIA DOIS', [('90000003', '10/05/26', 900, 'CONDOMINIO MAIO/2026')]),
            ('LOC', 'LOC001', 'PESSOA FICTICIA TRES', [('90000004', '10/08/26', 1500.5, 'LOCACAO AGOSTO/2026')]))


def relatorio(apontamento=None, cabecalho=CAB):
    us = unidades()
    total = brl(sum(v for *_, bs in us for _, _, v, _ in bs))
    paginas = []
    for i, u in enumerate(us):
        rodape = (() if i < len(us) - 1 else
                  (f'Total do Bloco LOC: {total} 0,00 0,00 0,00 {total}',
                   f'Quantidade de unidades inadimplentes no condominio: {len(us)} Total Geral: {total} 0,00 0,00 0,00 {total}'))
        f, _ = pagina(*u, rodape=rodape)
        f = [(x, y, t.replace('Condomínio: 3274 - COLORS ALTO DA LAPA II - LIVERPOOL CNPJ: 00.000.000/0001-91', cabecalho))
             for x, y, t in f]
        if apontamento and u[1] == 'LOC001':
            f.append((75, 715, apontamento + ' '))
        paginas.append(f)
    return pdf_posicionado(paginas)


def converter(tmp_path, conteudo):
    r = analisar(conteudo, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='spc_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    return r, [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]


def test_perfil_prazo_30_regua_332_outro_juridico():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['aliases'], p['dias'], p['origem_regua']['linha'],
            p['habita_subtotal_repete_total_geral_aceito']) == ('habita', 'adm_habita', ['SPAZIO CLUBE'], 30, 332, True)
    (exclusao,) = p['exclusoes']
    assert {(c['bloco'], c['unidade']) for c in exclusao['condicoes']} == {
        ('01', '000113'), ('01', '000144'), ('02', '000015'), ('02', '000062'), ('03', '000045'), ('03', '000088'),
        ('03', '000091')}
    (s,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if x['condominio_id'] == p['condominio_id']]
    s = PerfilIdentificadores.model_validate(s)
    assert (s.nome_cedente, s.produto, s.sufixo_cedente, s.rotulo_divida) == (
        'HABITACIONAL_2', SUFIXO, SUFIXO, 'vencimento_apresentacao')


def test_reconhece_pelo_condominio_impresso():
    perfil, codigo, leitor = reconhecer(relatorio())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '2001', 'habita_composicao_real_v1')


def test_outro_nome_impresso_nao_e_spazio_clube():
    try:
        perfil = reconhecer(relatorio(cabecalho='Condomínio: 2001 - SPAZIO CLUBE II CNPJ: 00.000.000/0001-91'))[0]['id']
    except Exception:
        perfil = None
    assert perfil != PERFIL


@pytest.mark.parametrize('apontamento', [None, 'A', 'AE', 'J'])
def test_prazo_30_outro_juridico_excluido_e_marcas_incluidas(tmp_path, apontamento):
    r, dividas = converter(tmp_path, relatorio(apontamento))
    assert r['perfil'] == PERFIL
    assert not [o for o in r['ocorrencias'] if o.get('gravidade') == 'critico']
    assert sorted((d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['VL_PARCELA']) for d in dividas) == [
        (f'BL01-UNI0054-{SUFIXO}', 'BL01-UNI0054', 'COTA 09/2026 - 1', 700),
        (f'BLLOC-UNI0001-{SUFIXO}', 'BLLOC-UNI0001', 'COTA 08/2026 - 1', 1500.5)]
    assert {(d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE']) for d in dividas} == {('HABITACIONAL_2', SUFIXO)}


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_sem_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', relatorio())})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector'], set(h['fontes'])) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-23', 'conversao_diagnostica_A', '2026-10-23', 'NAO_EXECUTADA',
        {'inadimplencia', 'template'})
    assert any('homologada pelo responsável em 23/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
