"""Liv Parque dos Poderes (Euro Administradora): "Relatório de Inadimplentes" do portal Euro em PDF com unidade
"NNN BB" (número e bloco impressos); sem cadastro utilizável. Somente documentos fictícios."""
from datetime import date, timedelta
from decimal import Decimal
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.euro_inadimplencia_pdf import LeitorEuroInadimplenciaPDF
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.demo import pdf
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'liv_parque_dos_poderes'
REF = date(2026, 10, 23)
NOME = 'CONDOMINIO LIV PARQUE DOS PODERES'
X = (40, 110, 180, 230, 300, 370, 440, 510, 580, 650)
COLUNAS = ('Venc.', 'Compet.', 'Atraso', 'Código', 'Principal', 'Juros', 'Multa', 'Atualiz.', 'Honorários', 'Total')
CTX = ContextoLeitura('cond', 'adm', 'f', 'x', 'p')


def financeiro(rotulos=('101 03', '204 01')):
    # Cada unidade: cota de 10/09 (43 dias, competência 09/2026) e de 10/10 (13 dias, fora do prazo).
    linhas, geral = [[(200, f'Relatório de Inadimplentes - {NOME}')]], [Decimal(0)] * 6
    for n, rotulo in enumerate(rotulos):
        linhas += [[(40, f'{rotulo} - PESSOA FICTICIA {n}')], list(zip(X, COLUNAS))]
        soma = [Decimal(0)] * 6
        for i, (dias, comp) in enumerate(((43, '09/2026'), (13, '10/2026'))):
            v = [Decimal('687.81'), Decimal('5.00'), Decimal('13.76'), Decimal('0.00'), Decimal('70.66')]
            v.append(sum(v))
            soma = [a + b for a, b in zip(soma, v)]
            linhas.append(list(zip(X, (f'{REF - timedelta(days=dias):%d/%m/%Y}', comp, str(dias), f'80000{n}{i}', *map(str, v)))))
        linhas.append(list(zip(X[4:], map(str, soma))))
        geral = [a + b for a, b in zip(geral, soma)]
    linhas += [[(300, str(geral[0])), (650, str(geral[5]))], [(40, f'Unidades Inadimplentes: {len(rotulos)}')]]
    return pdf([[(x, 800 - i * 14, t) for i, linha in enumerate(linhas) for x, t in linha]])


def test_perfil_euro_prazo_30_linha_523_unidade_numero_bloco():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['superlogica_pdf_variante'], p['euro_formato_unidade'], p['dias'], p['origem_regua']['linha'],
            p['exclusoes'], set(p['fontes_homologacao_sha256'])) == (
        'superlogica_pdf', 'euro', 'numero_bloco_curto', 30, 523, [], {'inadimplencia'})
    s = next(x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if x['condominio_id'] == p['condominio_id'])
    s = PerfilIdentificadores.model_validate(s)
    assert (s.sufixo_cedente, s.rotulo_divida, s.sufixo_parcela_vencimento) == ('959', 'competencia_ou_identificador', False)


def test_unidade_numero_e_bloco_impressos():
    lote = LeitorEuroInadimplenciaPDF(NOME, 'numero_bloco_curto').ler(financeiro(), contexto=CTX)
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('03', '101'), ('01', '204')]


def test_outro_formato_de_unidade_falha():
    with pytest.raises(ErroLeitura) as e:
        LeitorEuroInadimplenciaPDF(NOME, 'numero_bloco_curto').ler(financeiro(('0101',)), contexto=CTX)
    assert e.value.codigo == 'EURO_LINHA_NAO_RECONHECIDA'
    with pytest.raises(ErroLeitura) as e:
        LeitorEuroInadimplenciaPDF(NOME).ler(financeiro(), contexto=CTX)
    assert e.value.codigo == 'EURO_LINHA_NAO_RECONHECIDA'


def test_conversao_codigo_do_template_e_competencia_sem_sufixo(tmp_path):
    assert reconhecer(financeiro())[0]['id'] == PERFIL
    r = analisar(financeiro(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='liv_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert sorted((d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['NU_PARCELA']) for d in dividas) == [
        ('BL1-UNI0204-959', 'BL1-UNI0204', 'COTA 09/2026', 1), ('BL3-UNI0101-959', 'BL3-UNI0101', 'COTA 09/2026', 1)]
    assert all(not d['CPF'] for d in dividas)


def test_http(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('i.pdf', financeiro())})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-23', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
