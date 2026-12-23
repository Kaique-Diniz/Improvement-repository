"""Condomínio Residencial Laranjeiras (Comércio e Serviços Ltda; layout Solaris): unidades "CS007" sem bloco,
lançamento idêntico repetido retido; relatórios fictícios."""
from collections import Counter

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.solaris_identity import IdentidadeSolarisNaoComprovada
from conversor.readers.solaris_xlsx import LeitorSolarisInadimplencia, LeitorSolarisUnidades
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import REF, cadastro, cobranca, inadimplencia, unidade_cadastro

PERFIL = 'residencial_laranjeiras'
SUFIXO = 'CONDOMINIO RESIDENCIAL LARANJEIRAS'


def ctx():
    return ContextoLeitura(PERFIS[PERFIL]['condominio_id'], 'adm_comercio_e_servicos', 'x', 'teste', PERFIL)


def relatorios():
    inad = inadimplencia([cobranca('CS007', dias=90), cobranca('CS007', dias=30, descricao='Outra'),
                          cobranca('CS109-A', nome='OUTRA PESSOA FICTICIA', dias=75, valor=200.0),
                          cobranca('CS051', nome='TERCEIRA PESSOA FICTICIA', dias=400, valor=250.0),
                          cobranca('CS051', nome='TERCEIRA PESSOA FICTICIA', dias=400, valor=250.0),
                          cobranca('CS051', nome='TERCEIRA PESSOA FICTICIA', dias=100, valor=250.0)])
    cad = cadastro([unidade_cadastro('CS007'), unidade_cadastro('CS109-A', nome='OUTRA PESSOA FICTICIA', documento='111.444.777-35'),
                    unidade_cadastro('CS051', nome='TERCEIRA PESSOA FICTICIA', documento='11.222.333/0001-81'),
                    unidade_cadastro('CS200 - B', nome='QUARTA PESSOA FICTICIA', documento=None)])
    return inad, cad


def executar(tmp_path):
    inad, cad = relatorios()
    return analisar(inad, PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL), processamento_id='lar_ficticio',
                    destino=tmp_path, cadastro=cad, historico=(), estado_historico='nao_disponivel')


def test_perfil_prazo_60_regua_83():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['dias'], p['exclusoes'], p['origem_regua']['linha'],
            p['solaris_unidade_sem_bloco'], p['solaris_repetidos']) == (
        'solaris_xlsx', 'adm_comercio_e_servicos', 60, [], 83, 'CS', 'reter')


@pytest.mark.parametrize('texto', ['CS007', 'CS109-A', 'CS200 - B'])
def test_unidade_sem_bloco_preserva_texto(texto):
    lote = LeitorSolarisUnidades('CS').ler(cadastro([unidade_cadastro(texto)]), contexto=ctx())
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('', texto)]


@pytest.mark.parametrize('texto', ['BB AP201', 'CS07', 'CS0007', 'LJ007', 'CS007-AB', 'cs007'])
def test_unidade_fora_do_prefixo_declarado_bloqueia(texto):
    with pytest.raises(ErroLeitura) as erro:
        LeitorSolarisInadimplencia('CS').ler(inadimplencia([cobranca(texto)]), contexto=ctx())
    assert erro.value.codigo == 'SOLARIS_UNIDADE_FORA_DO_PADRAO'


def test_repetido_identico_falha_sem_politica_e_fica_retido_com_reter():
    raw = inadimplencia([cobranca('CS051'), cobranca('CS051')])
    with pytest.raises(ErroLeitura) as erro:
        LeitorSolarisInadimplencia('CS').ler(raw, contexto=ctx())
    assert erro.value.codigo == 'SOLARIS_LANCAMENTO_DUPLICADO'
    lote = LeitorSolarisInadimplencia('CS', 'reter').ler(raw, contexto=ctx())
    assert len(lote.boletos) == 2 and len({b.identificador for b in lote.boletos}) == 2
    criticos = [r for r in lote.ressalvas if r.codigo == 'SOLARIS_LANCAMENTO_IDENTICO_REPETIDO_RETIDO']
    assert {r.registro_id for r in criticos} == {b.id for b in lote.boletos}
    assert all(r.gravidade == 'critico' and [o.linha for o in r.origens] == [2, 3] for r in criticos)
    with pytest.raises(ValueError):
        LeitorSolarisInadimplencia('CS', 'somar')


def test_identificador_sem_repeticao_nao_muda_com_a_politica():
    raw = inadimplencia([cobranca('CS007')])
    assert ({b.identificador for b in LeitorSolarisInadimplencia('CS').ler(raw, contexto=ctx()).boletos}
            == {b.identificador for b in LeitorSolarisInadimplencia('CS', 'reter').ler(raw, contexto=ctx()).boletos})


def test_conversao_codigos_do_template_e_repetidos_retidos(tmp_path):
    r = executar(tmp_path)
    assert r['perfil'] == PERFIL and r['resumo']['revisao'] == 2
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert sorted((d['CEDENTE'], d['COMPLEMENTO'], d['VL_PARCELA'], d['NM_DIVIDA_CEDENTE'][:5]) for d in dividas) == [
        (f'BLCS-UNI0007-{SUFIXO}', 'BLCS-UNI0007', 100, 'COTA '), (f'BLCS-UNI0051-{SUFIXO}', 'BLCS-UNI0051', 250, 'COTA '),
        (f'BLCS-UNI109A-{SUFIXO}', 'BLCS-UNI109A', 200, 'COTA ')]
    assert Counter(d['CPF'] for d in dividas) == Counter({'52998224725': 1, '11222333000181': 1, '11144477735': 1})


def test_auto_reconhece_so_fonte_homologada():
    inad, _ = relatorios()
    with pytest.raises(IdentidadeSolarisNaoComprovada) as erro:
        reconhecer(inad)
    assert {PERFIL, 'eliza_miranda_pernambuco'} <= set(erro.value.candidatos)
    assert reconhecer(inad, perfil_informado=PERFIL)[0]['id'] == PERFIL
    with pytest.raises(ErroLeitura):
        reconhecer(inad, perfil_informado='eliza_miranda_pernambuco')


def test_http(tmp_path):
    inad, cad = relatorios()
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': PERFIL},
                   files={'inadimplencia': ('i.xlsx', inad), 'cadastro': ('c.xlsx', cad)})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-09', 'NAO_EXECUTADA')
    assert set(h['fontes']) == {'inadimplencia', 'cadastro', 'template'}
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
