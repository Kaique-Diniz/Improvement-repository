"""Condomínio Edifício RG Oscar (HABITACIONAL 2, relatório Habita em PDF): somente documentos fictícios."""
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

PERFIL = 'condominio_edificio_rg_oscar'
REF = date(2026, 10, 9)
SUFIXO = 'CONDOMINIO EDIFICIO RG OSCAR'
CAB = 'Condomínio: 2032 - RG OSCAR CNPJ: 00.000.000/0001-91'


def unidades():
    # 25/08/26 tem 45 dias (fora); 24/08/26 tem 46 (dentro).
    return (('01', '000013', 'PESSOA FICTICIA UM', [('90000001', '24/08/26', 700, 'CONDOMINIO AGOSTO/2026'),
                                                     ('90000002', '25/08/26', 710, 'CONDOMINIO AGOSTO/2026')]),
            ('02', '000174', 'PESSOA FICTICIA DOIS', [('90000003', '07/07/26', 1500.5, 'CONDOMINIO JULHO/2026'),
                                                      ('90000004', '07/07/26', 80, 'FUNDO DE RESERVA')]))


def relatorio(apontamento=None, cabecalho=CAB):
    us = unidades()
    total = brl(sum(v for *_, bs in us for _, _, v, _ in bs))
    paginas = []
    for i, u in enumerate(us):
        rodape = (() if i < len(us) - 1 else
                  (f'Total do Bloco 02: {total} 0,00 0,00 0,00 {total}',
                   f'Quantidade de unidades inadimplentes no condominio: {len(us)} Total Geral: {total} 0,00 0,00 0,00 {total}'))
        f, _ = pagina(*u, rodape=rodape)
        f = [(x, y, t.replace('Condomínio: 3274 - COLORS ALTO DA LAPA II - LIVERPOOL CNPJ: 00.000.000/0001-91', cabecalho))
             for x, y, t in f]
        if apontamento and u[1] == '000174':
            f.append((75, 715, apontamento + ' '))
        paginas.append(f)
    return pdf_posicionado(paginas)


def converter(tmp_path, conteudo):
    r = analisar(conteudo, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='rgo_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    return r, [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]


def test_perfil_prazo_45_regua_218_habitacional_2():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['aliases'], p['dias'], p['exclusoes'], p['origem_regua']['linha'],
            p['habita_subtotal_repete_total_geral_aceito']) == ('habita', 'adm_habita', ['RG OSCAR'], 45, [], 218, True)
    (s,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if x['condominio_id'] == p['condominio_id']]
    s = PerfilIdentificadores.model_validate(s)
    assert (s.nome_cedente, s.produto, s.sufixo_cedente, s.rotulo_divida) == (
        'HABITACIONAL_2', SUFIXO, SUFIXO, 'vencimento_apresentacao')


def test_reconhece_pelo_condominio_impresso():
    perfil, codigo, leitor = reconhecer(relatorio())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '2032', 'habita_composicao_real_v1')


def test_outro_nome_impresso_nao_e_rg_oscar():
    try:
        perfil = reconhecer(relatorio(cabecalho='Condomínio: 2032 - RG OSCAR FREIRE CNPJ: 00.000.000/0001-91'))[0]['id']
    except Exception:
        perfil = None
    assert perfil != PERFIL


@pytest.mark.parametrize('apontamento', [None, 'A'])
def test_prazo_45_estrito_e_acordo_incluido(tmp_path, apontamento):
    # Dois boletos com o mesmo vencimento viram duas dívidas numeradas (como no recibo real de 07/11/2025).
    r, dividas = converter(tmp_path, relatorio(apontamento))
    assert r['perfil'] == PERFIL
    assert not [o for o in r['ocorrencias'] if o.get('gravidade') == 'critico']
    assert sorted((d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['VL_PARCELA']) for d in dividas) == [
        (f'BL01-UNI0013-{SUFIXO}', 'BL01-UNI0013', 'COTA 08/2026 - 1', 700),
        (f'BL02-UNI0174-{SUFIXO}', 'BL02-UNI0174', 'COTA 07/2026 - 1', 1500.5),
        (f'BL02-UNI0174-{SUFIXO}', 'BL02-UNI0174', 'COTA 07/2026 - 2', 80)]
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
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-23', 'conversao_diagnostica_A', '2026-10-09', 'NAO_EXECUTADA',
        {'inadimplencia', 'template'})
    assert any('homologada pelo responsável em 23/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
