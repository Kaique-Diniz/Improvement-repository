"""Condomínio Edifício Horizons Alto da Lapa (CONDOFY): unidade "Torre N-NNN" e CRM Sila paginado no sistema."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.condofy_devedores_pdf import LeitorCondofyDevedoresPDF
from conversor.readers.condofy_sila_pessoas_pdf import LeitorPessoasSilaCondofy
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import NEGOCIACAO, NORMAIS, cota, relatorio
from .fixtures_horizons import pessoa, sila_parte

PERFIL = 'horizons_alto_da_lapa'
BASE_H = date(2026, 10, 15)
CNPJ_H = '08385670000185'
NOME_1 = 'PESSOA FICTICIA TORRE UM'


def ctx(arquivo='teste'):
    return ContextoLeitura('cond_condofy_horizons_alto_da_lapa', 'condofy', 'x', arquivo, PERFIL)


def cenario():
    return relatorio([
        (NORMAIS, [('Torre 1-242', NOME_1, [cota('Normal', '10-08-2026'), cota('Normal', '10-10-2026')]),
                   ('Torre 3-242', 'PESSOA FICTICIA TORRE TRES', [cota('Normal', '10-07-2026')])]),
        (NEGOCIACAO, [('Torre 2-011', 'PESSOA FICTICIA TORRE DOIS', [cota('Jurídico', '10-05-2026')])])],
        nome='Horizons Alto da Lapa', cnpj=CNPJ_H)


def pessoas(n):
    base = [pessoa(NOME_1, '242'), pessoa('OUTRA PESSOA FICTICIA', '242', ocultos=2), pessoa('ADMINISTRACAO FICTICIA', 'ADM')]
    return (base + [pessoa(f'PESSOA FICTICIA {i}', f'{100 + i:03d}') for i in range(n)])[:n]


def partes(escalas=(1.0, 0.96, 1.03)):
    todas = pessoas(7)
    return [sila_parte(todas[0:3], inicio=1, total=7, pagina=1, paginas=3, escala=escalas[0]),
            sila_parte(todas[3:6], inicio=4, total=7, pagina=2, paginas=3, escala=escalas[1]),
            sila_parte(todas[6:7], inicio=7, total=7, pagina=3, paginas=3, escala=escalas[2])]


def ler_partes(conteudos):
    return LeitorPessoasSilaCondofy('HORIZONS').ler_partes(
        conteudos, contextos=[ctx(f'cadastro_{i}') for i in range(1, len(conteudos) + 1)])


def linhas(tmp):
    w = load_workbook(next(tmp.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_prazo_30_linha_360():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['dias'], p['origem_regua']['linha'], p['sila_codigo'], p['sila_partes']) == (
        'condofy_pdf', 30, 360, 'HORIZONS', True)


def test_relatorio_com_torre():
    lote = LeitorCondofyDevedoresPDF().ler(cenario(), contexto=ctx())
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [
        ('Torre 1', '242'), ('Torre 2', '011'), ('Torre 3', '242')]


def test_partes_do_crm_em_qualquer_ordem_e_zoom():
    a, b, c = partes()
    cad = ler_partes([c, a, b])
    assert [r.unidade for r in cad.registros] == ['242', '242', 'ADM', '100', '101', '102', '103']
    assert [r.original.get('vinculos_ocultos', 0) for r in cad.registros][:2] == [0, 2]
    assert cad.condominio_impresso


def test_parte_faltando_ou_isolada_falha():
    a, b, c = partes()
    with pytest.raises(ErroLeitura) as e:
        ler_partes([a, c])
    assert e.value.codigo == 'SILA_PARTES_INCOMPLETAS'
    with pytest.raises(ErroLeitura) as e:
        LeitorPessoasSilaCondofy('HORIZONS').ler(a, contexto=ctx())
    assert e.value.codigo == 'SILA_LISTA_PAGINADA_NO_SISTEMA'
    outra = sila_parte(pessoas(8)[6:8], inicio=7, total=8, pagina=3, paginas=3)
    with pytest.raises(ErroLeitura) as e:
        ler_partes([a, b, outra])
    assert e.value.codigo == 'SILA_PARTES_DIVERGENTES'
    with pytest.raises(ErroLeitura) as e:
        ler_partes([a, a, c])
    assert e.value.codigo == 'SILA_PARTES_INCOMPLETAS'


def test_conversao_sem_associacao_por_falta_de_torre(tmp_path):
    a, b, c = partes()
    r = analisar(cenario(), PedidoDiagnostico(data_ref=BASE_H, modo='A'), processamento_id='horizons_ficticio',
                 destino=tmp_path, cadastro=a, cadastros_adicionais=(b, c), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 15/10, > 30 dias: 10-08, 10-07 e 10-05 entram; 10-10 (5 dias) fica fora.
    assert sorted((l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['CPF'] or '') for l in dividas) == [
        ('BLA-UNI0242-1043', 'BLA-UNI0242', 'COTA 08/2026 - 1', ''),
        ('BLB-UNI0011-1043', 'BLB-UNI0011', 'COTA 05/2026 - 1', ''),
        ('BLC-UNI0242-1043', 'BLC-UNI0242', 'COTA 07/2026 - 1', '')]
    assert {l['NOME'] for l in dividas} == {NOME_1, 'PESSOA FICTICIA TORRE TRES', 'PESSOA FICTICIA TORRE DOIS'}


def test_fontes_adicionais_sem_perfil_paginado_falham(tmp_path):
    a, b, c = partes()
    with pytest.raises(ErroLeitura) as e:
        analisar(cenario(), PedidoDiagnostico(data_ref=BASE_H, modo='A', condominio=PERFIL), processamento_id='x',
                 destino=tmp_path, cadastro=a, cadastros_adicionais=(b, c), inadimplencias_adicionais=(cenario(),),
                 historico=(), estado_historico='nao_disponivel')
    assert e.value.codigo == 'FONTES_ADICIONAIS_NAO_HABILITADAS_PARA_O_PERFIL'


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_com_tres_partes(tmp_path, condominio):
    a, b, c = partes()
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as cl:
        boot(cl)
        r = cl.post('/api/conversoes', data={'data_ref': BASE_H.isoformat(), 'modo': 'A', 'condominio': condominio},
                    files={'inadimplencia': ('i.pdf', cenario()), 'cadastro': ('c.pdf', b),
                           'cadastro_adicional': ('c2.pdf', c), 'cadastro_adicional_2': ('c3.pdf', a)})
        assert r.status_code == 200, r.text
        r = cl.post('/api/conversoes', data={'data_ref': BASE_H.isoformat(), 'modo': 'A', 'condominio': condominio},
                    files={'inadimplencia': ('i.pdf', cenario()), 'cadastro': ('c.pdf', a),
                           'cadastro_adicional': ('c2.pdf', b)})
        assert r.status_code == 422
    assert not list(tmp_path.iterdir())


def test_numero_sem_torre_nao_associa_nem_por_nome():
    from conversor.application.condofy import associar
    lote = LeitorCondofyDevedoresPDF().ler(cenario(), contexto=ctx())
    lote, pessoas_por_boleto, resumo, _ = associar(lote, ler_partes(partes()), politica='nome_e_unidade')
    assert (resumo['unidades_associadas'], resumo['unidades_sem_torre_no_cadastro'], resumo['unidades_sem_cadastro']) == (0, 2, 1)
    assert all(p.documento is None for p in pessoas_por_boleto.values())
    assert [r.codigo for r in lote.ressalvas].count('CONDOFY_CADASTRO_SEM_TORRE_NAO_ASSOCIADO') == 2


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
