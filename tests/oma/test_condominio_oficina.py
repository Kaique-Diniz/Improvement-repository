"""Condomínio Oficina (OMA): inadimplência OMA em XLSX ("C. OFICINA", blocos A e B), sem cadastro; prazo de 30 dias
pelo template (a régua não tem linha do condomínio). Somente documentos fictícios."""
import json

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.export.identifiers import PerfilIdentificadores
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import NOME, REF, financeiro, recibo

PERFIL = 'condominio_oficina'


def fin(blocos=('A', 'B')):
    # A/000014: cota de 61 dias e de 20 dias (fora do prazo); B/000023: cota de 31 dias.
    grupos = [('A', '000014', NOME, [recibo('11000001 A', 61), recibo('11000002 A', 20)]),
              (blocos[1], '000023', NOME, [recibo('11000003 A', 31)])]
    return financeiro(grupos, nome='C. OFICINA')


def test_perfil_sem_linha_na_regua_prazo_30_pelo_template():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['oma_subcondominio'], p['dias'], 'origem_regua' in p) == (
        'oma', 'oma', {'nome_impresso': 'C. OFICINA', 'blocos_inadimplencia': ['A', 'B']}, 30, False)
    assert 'não tem linha do Condomínio Oficina' in p['ressalvas'][0]
    (s,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if x['condominio_id'] == p['condominio_id']]
    s = PerfilIdentificadores.model_validate(s)
    assert (s.sufixo_cedente, s.rotulo_divida, s.sufixo_parcela_vencimento) == ('CONDOMINIO OFICINA', 'vencimento_apresentacao', False)


def test_bloco_nao_declarado_nao_e_lido_como_oficina():
    try:
        perfil = reconhecer(fin(('A', 'C')))[0]['id']
    except Exception:
        perfil = None
    assert perfil != PERFIL


def test_conversao_codigos_e_rotulo_sem_numero(tmp_path):
    assert reconhecer(fin())[0]['id'] == PERFIL
    r = analisar(fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='ofc_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert sorted((d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE']) for d in dividas) == [
        ('BLA-UNI0014-CONDOMINIO OFICINA', 'BLA-UNI0014', 'COTA 08/2026'),
        ('BLB-UNI0023-CONDOMINIO OFICINA', 'BLB-UNI0023', 'COTA 09/2026')]


def test_http(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('i.xlsx', fin())})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-06', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
