"""Condomínio do Village Itanema (M L Administradora): Superlógica 003A/045A em XLSX com unidade "Casa NN" sem bloco;
Casas em outro jurídico excluídas pela régua. Documentos fictícios."""
from datetime import date
import json

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.superlogica_xlsx import LeitorSuperlogica003A, LeitorSuperlogica045A
from conversor.readers.text_support import ContextoLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.superlogica.fixtures import CPF, contato, contatos, inadimplentes, lancamento
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'village_itanema'
REF = date(2026, 10, 28)
NOME = 'VILLAGE ITANEMA'
CTX = ContextoLeitura('cond', 'adm', 'f', 'x', 'p')


def financeiro(rotulo='Casa 05'):
    # Casa 05: competência 07/2026 vencida em 10/08 (79 dias) e 09/2026 em 10/10 (18 dias, fora do prazo);
    # Casa 09 (outro jurídico): vencida há 79 dias, excluída.
    return inadimplentes([(rotulo, 'PESSOA FICTICIA UM', [lancamento('10/08/26', '07/2026', 7000001, base=REF),
                                                          lancamento('10/10/26', '09/2026', 7000002, base=REF)]),
                          ('Casa 09', 'PESSOA FICTICIA DOIS', [lancamento('10/08/26', '07/2026', 7000003, base=REF)])],
                         nome=NOME, codigo='40', base=REF)


def cadastro():
    return contatos([contato('Casa 05', 'PESSOA FICTICIA UM'), contato('Casa 09', 'PESSOA FICTICIA DOIS', documento='')],
                    nome=NOME, codigo='40')


def test_perfil_prazo_60_linha_670_exclui_outro_juridico():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['superlogica_formato_unidade'], p['dias'], p['origem_regua']['linha'], p['codigo_relatorio']) == (
        'superlogica_xlsx', 'casa_sem_bloco', 60, 670, '40')
    (e,) = p['exclusoes']
    assert [c['unidade'] for c in e['condicoes']] == ['Casa 09', 'Casa 12', 'Casa 32', 'Casa 44']
    s = next(x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if x['condominio_id'] == p['condominio_id'])
    s = PerfilIdentificadores.model_validate(s)
    assert (s.sufixo_cedente, s.rotulo_divida) == ('1133', 'competencia_ou_identificador')


def test_unidade_casa_preserva_a_palavra():
    lote = LeitorSuperlogica003A(NOME, '40', 'casa_sem_bloco').ler(financeiro(), contexto=CTX)
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('', 'Casa 05'), ('', 'Casa 09')]
    cad = LeitorSuperlogica045A(NOME, '40', 'casa_sem_bloco').ler(cadastro(), contexto=CTX)
    assert {u.chave_normalizada for u in cad.unidades} == {u.chave_normalizada for u in lote.unidades}


def test_outro_rotulo_de_unidade_fica_retido_para_revisao():
    lote = LeitorSuperlogica003A(NOME, '40', 'casa_sem_bloco').ler(financeiro('Lote 05'), contexto=CTX)
    (r,) = [r for r in lote.ressalvas if r.codigo == 'SL_UNIDADE_FORA_DO_PADRAO_DOCUMENTADO']
    assert (r.gravidade, r.valores_originais) == ('critico', ('Lote 05',))


def test_conversao_codigos_rotulo_e_exclusao(tmp_path):
    assert reconhecer(financeiro())[0]['id'] == PERFIL
    assert reconhecer(cadastro(), cadastro=True)[0]['id'] == PERFIL
    r = analisar(financeiro(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vit_ficticio', destino=tmp_path,
                 cadastro=cadastro(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert [(d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['CPF']) for d in dividas] == [
        ('BL-UNICS05-1133', 'BL-UNICS05', 'COTA 07/2026 - 1', CPF)]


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
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-28', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
