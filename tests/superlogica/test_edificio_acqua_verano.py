"""Edifício Acqua Verano (Euro Administradora): "Relatório de Inadimplentes" do portal Euro em PDF com unidade
"NNNN TNN" e W045A Euro em PDF com a coluna "Entrada". Somente documentos fictícios."""
from datetime import date, timedelta
from decimal import Decimal
import json
import re

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.euro_inadimplencia_pdf import LeitorEuroInadimplenciaPDF
from conversor.readers.superlogica_pdf import LeitorSuperlogicaW045AEuro, LeitorSuperlogicaW045AEuroEntrada
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.demo import pdf
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'edificio_acqua_verano'
REF = date(2026, 10, 22)
NOME = 'CONDOMINIO ACQUA VERANO'
CPF = '52998224725'
X = (40, 110, 180, 230, 300, 370, 440, 510, 580, 650)
COLUNAS = ('Venc.', 'Compet.', 'Atraso', 'Código', 'Principal', 'Juros', 'Multa', 'Atualiz.', 'Honorários', 'Total')
CTX = ContextoLeitura('cond', 'adm', 'f', 'x', 'p')


def financeiro(rotulo='0101 T01'):
    # 0101 T01: competência 08/2026 vencida em 10/09 (42 dias) e cota de 10/10 (12 dias, fora do prazo).
    linhas = [[(200, f'Relatório de Inadimplentes - {NOME}')], [(40, f'{rotulo} - PESSOA FICTICIA UM')], list(zip(X, COLUNAS))]
    soma = [Decimal(0)] * 6
    for codigo, dias, comp in (('8000001', 42, '08/2026'), ('8000002', 12, '09/2026')):
        v = [Decimal('600.00'), Decimal('6.00'), Decimal('12.00'), Decimal('0.00'), Decimal('0.00')]
        v.append(sum(v))
        soma = [a + b for a, b in zip(soma, v)]
        linhas.append(list(zip(X, (f'{REF - timedelta(days=dias):%d/%m/%Y}', comp, str(dias), codigo, *map(str, v)))))
    linhas += [list(zip(X[4:], map(str, soma))), [(300, str(soma[0])), (650, str(soma[5]))],
               [(40, 'Unidades Inadimplentes: 1')]]
    return pdf([[(x, 800 - i * 14, t) for i, linha in enumerate(linhas) for x, t in linha]])


RODAPE = [(131, 58.8, 'Acqua Verano'), (131, 50.3, 'RUA FICTICIA, 1 , BAIRRO FICTICIO CEP. 00000-000'),
          (131, 41.8, 'CAMPO GRANDE / MS')]
COL = {'Unidade': 31.2, 'Nome/Telefone/Celular': 90.1, 'Tipo': 237.4, 'Endereço': 340.5, 'CPF/CNPJ': 524.6,
       'E-mail': 598.2, 'Entrada': 745.5}


def contatos(rotulo='0101 T01'):
    """Proprietário com telefones em duas linhas e e-mail quebrado; Residente; contato com unidade fora do padrão."""
    p = [(31.2, 566.2, 'W045A Acqua Verano (493)'), (31.2, 548.6, 'Contatos das unidades')]
    p += [(x, 507.8, t) for t, x in COL.items()]
    p += [(COL['Unidade'], 490, 'ADMINISTRACAO'), (COL['Nome/Telefone/Celular'], 490, 'ADMINISTRACAO FICTICIA'),
          (COL['Tipo'], 490, 'Proprietário'), (COL['Endereço'], 490, 'RUA FICTICIA, 1'), (COL['Entrada'], 490, '01/01/2020'),
          (COL['Endereço'], 478.7, 'BAIRRO FICTICIO - CAMPO GRANDE - MS - 79000-000')]
    p += [(COL['Unidade'], 460, rotulo), (COL['Nome/Telefone/Celular'], 460, 'PESSOA FICTICIA UM'),
          (COL['Tipo'], 460, 'Proprietário'), (COL['Endereço'], 460, 'RUA FICTICIA, 1'), (COL['CPF/CNPJ'], 460, CPF),
          (COL['E-mail'], 460, 'pessoa.'), (COL['Entrada'], 460, '02/02/2021'),
          (COL['Nome/Telefone/Celular'], 448.7, '+55 67999990001;'), (COL['E-mail'], 448.7, 'um@exemplo.invalid'),
          (COL['Endereço'], 448.7, 'BAIRRO FICTICIO - CAMPO GRANDE - MS - 79000-000'),
          (COL['Nome/Telefone/Celular'], 437.4, '+55 6733330001')]
    p += [(COL['Nome/Telefone/Celular'], 420, 'RESIDENTE FICTICIO'), (COL['Tipo'], 420, 'Residente'),
          (COL['Endereço'], 420, 'RUA FICTICIA, 1'), (COL['Entrada'], 420, '03/03/2022'),
          (COL['Endereço'], 408.7, 'BAIRRO FICTICIO - CAMPO GRANDE - MS - 79000-000'),
          (31.2, 390, 'Total de Contatos: 3')]
    p += RODAPE + [(763.9, 24.8, '1 de 1')]
    return pdf([p])


def test_perfil_prazo_30_linha_298_e_saida_como_o_template():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['superlogica_pdf_variante'], p['euro_formato_unidade'], p['euro_w045a_entrada'], p['dias'],
            p['origem_regua']['linha'], p['codigo_relatorio'], p['exclusoes']) == (
        'superlogica_pdf', 'euro', 'numero_bloco_letra', True, 30, 298, '493', [])
    s = next(x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if x['condominio_id'] == p['condominio_id'])
    s = PerfilIdentificadores.model_validate(s)
    assert (s.sufixo_cedente, s.rotulo_divida, s.sufixo_parcela_vencimento) == ('993', 'competencia_ou_identificador', True)


def test_relatorio_unidade_numero_e_torre():
    lote = LeitorEuroInadimplenciaPDF(NOME, 'numero_bloco_letra').ler(financeiro(), contexto=CTX)
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('T01', '0101')]
    assert len(lote.boletos) == 2


def test_relatorio_torre_em_outro_formato_falha():
    with pytest.raises(ErroLeitura) as e:
        LeitorEuroInadimplenciaPDF(NOME, 'numero_bloco_letra').ler(financeiro('0101 01'), contexto=CTX)
    assert e.value.codigo == 'EURO_LINHA_NAO_RECONHECIDA'


def test_w045a_entrada_telefones_multilinha_email_quebrado_e_unidade_fora_do_padrao():
    lote = LeitorSuperlogicaW045AEuroEntrada('Acqua Verano', '493').ler(contatos(), contexto=CTX)
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('T01', '0101')]
    (um,) = lote.pessoas
    assert [(t.ddd, t.numero) for t in um.contato.telefones] == [('67', '999990001'), ('67', '33330001')]
    assert um.contato.emails == ('pessoa.um@exemplo.invalid',)
    assert re.sub(r'\D', '', um.evidencias_documentais[0].documento.valor) == CPF
    nao_associados = [json.loads(r.valores_originais[0]) for r in lote.ressalvas if r.codigo == 'SL_CONTATO_NAO_ASSOCIAVEL']
    assert any(n.get('unidade') == 'ADMINISTRACAO' for n in nao_associados) and len(nao_associados) == 2


def test_w045a_euro_sem_entrada_continua_rigido():
    with pytest.raises(ErroLeitura):
        LeitorSuperlogicaW045AEuro('Acqua Verano', '493').ler(contatos(), contexto=CTX)


def test_conversao_codigos_e_rotulo_com_parcela(tmp_path):
    assert reconhecer(financeiro())[0]['id'] == PERFIL
    assert reconhecer(contatos(), cadastro=True)[0]['id'] == PERFIL
    r = analisar(financeiro(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='acq_ficticio', destino=tmp_path,
                 cadastro=contatos(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert [(d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['CPF'], d['EMAIL1']) for d in dividas] == [
        ('BLT1-UNI0101-993', 'BLT1-UNI0101', 'COTA 08/2026 - 1', CPF, 'pessoa.um@exemplo.invalid')]


def test_http(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('i.pdf', financeiro()), 'cadastro': ('c.pdf', contatos())})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-22', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
