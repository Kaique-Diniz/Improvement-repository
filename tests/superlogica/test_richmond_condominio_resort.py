"""Richmond Condominio Resort (Renova Gestão Condominial): Superlógica 003A/045A em XLSX com unidade "NNN BB";
unidades em outro jurídico excluídas pela régua; cotas de mesmo vencimento numeradas pelo código. Documentos fictícios."""
from datetime import date
import json

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.export.identifiers import PerfilIdentificadores
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.superlogica.fixtures import CPF, contato, contatos, inadimplentes, lancamento
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'richmond_condominio_resort'
REF = date(2026, 10, 23)
NOME = 'RICHMOND CONDOMINIO RESORT'


def financeiro():
    # 105/01: duas cotas 01/2026 com o mesmo vencimento (códigos 6000002 < 6000003) e uma de 10 dias (fora);
    # 502/01 (outro jurídico): excluída.
    return inadimplentes([('105 01', 'PESSOA FICTICIA UM', [
                              lancamento('27/01/26', '01/2026', 6000003, principal='200.00', base=REF),
                              lancamento('27/01/26', '01/2026', 6000002, principal='100.00', base=REF),
                              lancamento('13/10/26', '10/2026', 6000004, base=REF)]),
                          ('502 01', 'PESSOA FICTICIA DOIS', [lancamento('27/01/26', '01/2026', 6000005, base=REF)])],
                         nome=NOME, codigo='58', base=REF)


def cadastro():
    dependente = contato(None, 'DEPENDENTE FICTICIO', 'Residente', documento='', email='')
    return contatos([contato('105 01', 'PESSOA FICTICIA UM'), dependente, contato('502 01', 'PESSOA FICTICIA DOIS')],
                    nome=NOME, codigo='58')


def test_perfil_prazo_60_linha_336_exclui_outro_juridico():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['superlogica_formato_unidade'], p['superlogica_proprietario_no_grupo'],
            p['dias'], p['origem_regua']['linha'], p['codigo_relatorio']) == (
        'superlogica_xlsx', 'adm_renova', 'numero_bloco_curto', True, 60, 336, '58')
    (e,) = p['exclusoes']
    assert len(e['condicoes']) == 9 and {'tipo': 'unidade_original', 'bloco': '01', 'unidade': '502'} in e['condicoes']
    s = next(x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if x['condominio_id'] == p['condominio_id'])
    s = PerfilIdentificadores.model_validate(s)
    assert (s.nome_cedente, s.sufixo_cedente, s.rotulo_divida) == ('RENOVA GESTAO CONDOMINIAL LTDA', NOME,
                                                                  'competencia_ou_identificador')


def test_conversao_codigos_numeracao_e_exclusao(tmp_path):
    assert reconhecer(financeiro())[0]['id'] == PERFIL
    assert reconhecer(cadastro(), cadastro=True)[0]['id'] == PERFIL
    r = analisar(financeiro(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='rch_ficticio', destino=tmp_path,
                 cadastro=cadastro(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert [(d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['VL_PARCELA'], d['CPF']) for d in dividas] == [
        (f'BLO01-UNI0105-{NOME}', 'BLO01-UNI0105', 'COTA 01/2026 - 1', 100, CPF),
        (f'BLO01-UNI0105-{NOME}', 'BLO01-UNI0105', 'COTA 01/2026 - 2', 200, CPF)]


def test_http(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('i.xlsx', financeiro()), 'cadastro': ('c.xlsx', cadastro())})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-23', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
