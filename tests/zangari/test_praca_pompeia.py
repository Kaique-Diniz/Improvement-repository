"""Condomínio Praça Pompeia (SELL, Relação Analítica de Pendentes 0500): somente documentos fictícios."""
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.domain.natureza_multa import natureza_cota_ou_multa
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from tests.zangari import fixtures
from .fixtures import CPF, EMITIDO, recibo, unidade

PERFIL = 'praca_pompeia'
COTA = (('1', 'CONDOMINIO', '400.00'), ('2', 'FUNDO DE RESERVA', '40.00'))
MULTAS = (('7', 'MULTA INFRACAO 03/04', '150.00'), ('8', 'MULTA POR INFRAÇÃO', '150.00'))


@pytest.fixture
def relatorio(monkeypatch):
    monkeypatch.setattr(fixtures, 'CONDOMINIO', 'Condomínio: 0500 - CONDOMINIO PRACA POMPEIA')
    return fixtures.relatorio


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_sell',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2) if r[29].value]


def test_perfil_zangari_sell_prazo_60_linha_289():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['codigo_administrativo'], p['dias'], p['origem_regua']['linha']) == (
        'zangari_pdf', 'adm_sell', '500', 60, 289)
    assert p['exclusoes'] == []


def test_reconhecimento_pelo_codigo_e_nome_impressos(relatorio):
    perfil, codigo, leitor = reconhecer(relatorio([unidade('000031', bloco='B')]))
    assert (perfil['id'], codigo, leitor) == (PERFIL, '0500', 'zangari_pendentes_pdf_v1')


@pytest.mark.parametrize('bloco,numero,complemento', [('A', '000001', 'BLA-UNI0001'), ('B', '000085', 'BLB-UNI0085'),
                                                      ('VG', '00062P', 'BLVG-UNI0062P')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_sell') == (
        f'{complemento}-975', complemento)


@pytest.mark.parametrize('bloco,numero', [('C', '000001'), ('VG', '00062G'), ('A', '00001P')])
def test_unidade_sem_formato_documentado_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_sell')


@pytest.mark.parametrize('descricoes,natureza', [(['MULTA INFRACAO 03/04'], 'MULTA'), (['Multa danos prédio', 'MULTA DESRESPEITO'], 'MULTA'),
                                                 (['CONDOMINIO', 'MULTA INFRACAO'], 'COTA'), (['COTA CONDOMINIAL'], 'COTA')])
def test_natureza_cota_ou_multa(descricoes, natureza):
    assert natureza_cota_ou_multa(descricoes) == natureza


def test_conversao_prazo_60_cota_e_multa_pelo_vencimento(tmp_path, relatorio):
    raw = relatorio([unidade('000031', [recibo('1000001', dias=90, itens=MULTAS), recibo('1000002', dias=61, itens=COTA),
                                        recibo('1000003', dias=60, itens=COTA)], bloco='B', contatos=())])
    r = analisar(raw, PedidoDiagnostico(data_ref=EMITIDO, modo='A'), processamento_id='pompeia_ficticio',
                 destino=tmp_path, cadastro=None, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    venc = lambda d: EMITIDO.fromordinal(EMITIDO.toordinal() - d)
    dividas = linhas_xlsx(tmp_path)
    # 60 dias exatos não passam (> 60); recibo só de multas vira MULTA, o resto COTA, pelo mês do vencimento.
    assert [l['NM_DIVIDA_CEDENTE'] for l in dividas] == [f'MULTA {venc(90):%m/%Y} - 1', f'COTA {venc(61):%m/%Y} - 2']
    l = dividas[0]
    assert (l['CEDENTE'], l['COMPLEMENTO'], l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) == (
        'BLB-UNI0031-975', 'BLB-UNI0031', 'SELL', 'PRAÇA POMPEIA')
    assert (l['NOME'], l['CPF']) == ('PESSOA FICTICIA DEVEDORA', CPF)


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, condominio, relatorio):
    raw = relatorio([unidade('000031', [recibo('1000001', dias=61, itens=COTA)], bloco='B', contatos=())])
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': EMITIDO.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('p.pdf', raw)})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
