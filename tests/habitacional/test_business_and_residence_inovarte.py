"""Business and Residence - Inovarte (HABITACIONAL, relatório Habita em PDF): somente documentos fictícios."""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from examples.fase3.layouts_sinteticos import pdf_posicionado
from tests.habitacional.test_colors_alto_da_lapa_ii_liverpool import brl, pagina
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'business_and_residence_inovarte'
REF = date(2026, 10, 15)
SUFIXO = 'BUSINESS AND RESIDENCE - INOVARTE'
CAB = 'Condomínio: 2953 - BUSINESS AND RESIDENCE - INOVARTE CNPJ: 00.000.000/0001-91'


def unidades(extra=()):
    return (('1', '000182', 'PESSOA FICTICIA UM', [('90000001', '05/08/26', 700, 'CONDOMINIO AGOSTO/2026'),
                                                    ('90000002', '04/09/26', 710, 'CONDOMINIO SETEMBRO/2026'),
                                                    ('90000003', '05/09/26', 720, 'CONDOMINIO SETEMBRO/2026')]),
            ('2', '000094', 'PESSOA FICTICIA DOIS', [('90000004', '05/07/26', 1500.5, 'CONDOMINIO JULHO/2026')]),
            *extra)


def relatorio(apontamento=None, extra=()):
    us = unidades(extra)
    total = brl(sum(v for *_, bs in us for _, _, v, _ in bs))
    paginas = []
    for i, u in enumerate(us):
        rodape = (() if i < len(us) - 1 else
                  (f'Total do Bloco 2: {total} 0,00 0,00 0,00 {total}',
                   f'Quantidade de unidades inadimplentes no condominio: {len(us)} Total Geral: {total} 0,00 0,00 0,00 {total}'))
        f, _ = pagina(*u, rodape=rodape)
        f = [(x, y, t.replace('Condomínio: 3274 - COLORS ALTO DA LAPA II - LIVERPOOL CNPJ: 00.000.000/0001-91', CAB)) for x, y, t in f]
        if apontamento and u[1] == '000094':
            f.append((75, 715, apontamento + ' '))
        paginas.append(f)
    return pdf_posicionado(paginas)


def converter(tmp_path, conteudo):
    r = analisar(conteudo, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='ino_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    return r, [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]


def test_perfil_prazo_41_regua_116_sem_exclusoes():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['aliases'], p['dias'], p['exclusoes'], p['origem_regua']['linha'],
            p['habita_subtotal_repete_total_geral_aceito']) == (
        'habita', 'adm_habitacional', ['BUSINESS AND RESIDENCE - INOVARTE'], 41, [], 116, True)


def test_reconhece_pelo_condominio_impresso():
    perfil, codigo, leitor = reconhecer(relatorio())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '2953', 'habita_composicao_real_v1')


@pytest.mark.parametrize('apontamento', [None, 'A', 'J'])
def test_prazo_41_estrito_e_acordo_ou_juridico_incluidos(tmp_path, apontamento):
    r, dividas = converter(tmp_path, relatorio(apontamento))
    assert r['perfil'] == PERFIL
    assert not [o for o in r['ocorrencias'] if o.get('gravidade') == 'critico']
    # 04/09/26 tem 41 dias (fora); 05/09/26 tem 40.
    assert sorted((d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['VL_PARCELA']) for d in dividas) == [
        (f'BL01-UNI0182-{SUFIXO}', 'BL01-UNI0182', 'COTA 08/2026 - 1', 700),
        (f'BL02-UNI0094-{SUFIXO}', 'BL02-UNI0094', 'COTA 07/2026 - 1', 1500.5)]
    assert {(d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE']) for d in dividas} == {
        ('HABITACIONAL', 'CONDOMINIO BUSINESS AND RESIDENCE-INOVARTE')}


def test_unidade_nao_numerica_do_bloco_0_no_prazo_nao_recebe_codigo_presumido(tmp_path):
    extra = (('0', '001PET', 'PESSOA FICTICIA TRES', [('90000005', '05/10/26', 100, 'ALUGUEL PET OUTUBRO/2026')]),)
    _, dividas = converter(tmp_path, relatorio(extra=extra))
    assert {d['COMPLEMENTO'] for d in dividas} == {'BL01-UNI0182', 'BL02-UNI0094'}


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
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-15', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
    assert not any('Pendente de confirmação' in r for r in PERFIS[PERFIL]['ressalvas'])
