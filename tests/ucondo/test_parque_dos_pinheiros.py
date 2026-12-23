"""Parque dos Pinheiros (IN HOUSE 2, uCondo): unidade impressa "LOTE 07"; só documentos fictícios."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pydantic import ValidationError

from conversor.export.identifiers import FormatoTipoUnidade
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.ucondo.test_monte_das_araucarias import linha_valores, relatorio as relatorio_ucondo
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'parque_dos_pinheiros'
NOME = 'Parque dos Pinheiros'
REF = date(2026, 12, 3)
SUFIXO = 'PARQUE DOS PINHEIROS'
LOTES = (('01', 'LOTE 07', ('PESSOA FICTICIA', '529.982.247-25', '(16) 90000-0001', 'f@example.invalid'),
          [('Ref. Setembro de 2026', '20/09/2026', linha_valores(300)),     # 74 dias
           ('Ref. Outubro de 2026', '20/10/2026', linha_valores(300))]),)   # 44 dias: fora


def relatorio():
    return relatorio_ucondo(LOTES, nome=NOME, rotulo='Bloco {} apto {}')


def test_perfil_prazo_61_regua_679():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['aliases'], p['dias'], p['exclusoes'], p['origem_regua']['linha']) == (
        'ucondo_pdf', 'adm_in_house_2', [NOME], 61, [], 679)


@pytest.mark.parametrize('prefixo,valido', [('LOTE ', True), ('LJ', True), ('Casa ', True), ('lote ', False), ('LOTE  ', False)])
def test_prefixo_original_em_maiusculas_com_espaco(prefixo, valido):
    dados = {'bloco_original': '01', 'tipo': 'numerica', 'bloco_cedente': '01', 'bloco_complemento': '01',
             'prefixo_cedente': 'UNI', 'prefixo_complemento': 'UNI', 'largura_cedente': 4, 'largura_complemento': 4,
             'prefixo_original': prefixo}
    if valido:
        FormatoTipoUnidade.model_validate(dados)
    else:
        with pytest.raises(ValidationError):
            FormatoTipoUnidade.model_validate(dados)


def test_conversao_lote_07_vira_uni0007(tmp_path):
    assert reconhecer(relatorio())[0]['id'] == PERFIL
    r = analisar(relatorio(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='pdp_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert [(d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['VL_PARCELA']) for d in dividas] == [
        (f'BL01-UNI0007-{SUFIXO}', 'BL01-UNI0007', 'COTA 09/2026 - 1', 300)]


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
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-12-03', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
    assert not any('Pendente de confirmação' in r for r in PERFIS[PERFIL]['ressalvas'])
