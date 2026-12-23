"""Edifício Machado de Assis (Euro Administradora): "Relatório de Inadimplentes" do portal Euro em PDF e Superlógica
045A em XLSX na exportação reduzida (sem colunas de endereço); unidade do síndico excluída. Documentos fictícios."""
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.superlogica_xlsx import CABECALHO_CONTATOS_SEM_ENDERECO, LeitorSuperlogica045A
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.demo import pdf
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.superlogica.fixtures import contatos as contatos_completos, contato
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'edificio_machado_de_assis'
REF = date(2026, 10, 26)
NOME = 'EDIFICIO MACHADO DE ASSIS'
SUFIXO = 'MACHADO DE ASSIS'
CPF = '52998224725'
X = (40, 110, 180, 230, 300, 370, 440, 510, 580, 650)
COLUNAS = ('Venc.', 'Compet.', 'Atraso', 'Código', 'Principal', 'Juros', 'Multa', 'Atualiz.', 'Honorários', 'Total')
CTX = ContextoLeitura('cond', 'adm', 'f', 'x', 'p')


def financeiro():
    # 1002: competência 08/2026 vencida em 10/09 (46 dias); 1202 (síndico): mesma cota, excluída pela régua.
    linhas, geral = [[(200, f'Relatório de Inadimplentes - {NOME}')]], [Decimal(0)] * 6
    for n, rotulo in enumerate(('1002', '1202')):
        linhas += [[(40, f'{rotulo} - PESSOA FICTICIA {n}')], list(zip(X, COLUNAS))]
        v = [Decimal('1500.00'), Decimal('10.00'), Decimal('30.00'), Decimal('0.00'), Decimal('154.00')]
        v.append(sum(v))
        linhas.append(list(zip(X, (f'{REF - timedelta(days=46):%d/%m/%Y}', '08/2026', '46', f'70000{n}', *map(str, v)))))
        linhas.append(list(zip(X[4:], map(str, v))))
        geral = [a + b for a, b in zip(geral, v)]
    linhas += [[(300, str(geral[0])), (650, str(geral[5]))], [(40, 'Unidades Inadimplentes: 2')]]
    return pdf([[(x, 800 - i * 14, t) for i, linha in enumerate(linhas) for x, t in linha]])


def cadastro(registros=None):
    registros = registros if registros is not None else [
        ['1002', 'PESSOA FICTICIA 0', 'Proprietário', '+55 6733330001', '+55 67999990001', CPF, 'zero@exemplo.invalid', 'Outra'],
        [None, 'RESIDENTE FICTICIO', 'Residente', None, '+55 67999990009', None, None, 'Outra']]
    b = Workbook(); s = b.active; s.title = 'pasta1'
    s.append(['045A Machado de Assis (901)']); s.append(['Contatos das unidades']); s.append([])
    s.append(list(CABECALHO_CONTATOS_SEM_ENDERECO))
    for r in registros:
        s.append(r)
    s.append([f'Total de Contatos: {len(registros)}'])
    out = BytesIO(); b.save(out); return out.getvalue()


def test_perfil_euro_prazo_30_linha_524_exclui_sindico():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['superlogica_pdf_variante'], p['euro_cadastro_045a_xlsx'], p['dias'], p['origem_regua']['linha'],
            p['exclusoes']) == ('superlogica_pdf', 'euro', True, 30, 524, [
                {'id': 'edificio_machado_de_assis_unidade_sindico', 'tipo': 'unidade_original', 'bloco': '', 'unidade': '1202'}])
    s = next(x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if x['condominio_id'] == p['condominio_id'])
    s = PerfilIdentificadores.model_validate(s)
    assert (s.sufixo_cedente, s.rotulo_divida, s.sufixo_parcela_vencimento) == (SUFIXO, 'competencia_ou_identificador', False)


def test_045a_reduzido_sem_endereco():
    lote = LeitorSuperlogica045A('Machado de Assis', '901', 'numero_sem_bloco').ler(cadastro(), contexto=CTX)
    (p,) = lote.pessoas
    assert (p.nome, [(t.ddd, t.numero) for t in p.contato.telefones], p.contato.emails) == (
        'PESSOA FICTICIA 0', [('67', '33330001'), ('67', '999990001')], ('zero@exemplo.invalid',))
    assert p.contato.endereco.logradouro == '' and p.contato.endereco.cep == ''
    assert sum(r.codigo == 'SL_CONTATO_NAO_ASSOCIAVEL' for r in lote.ressalvas) == 1
    (original,) = [r for r in lote.ressalvas if r.codigo == 'SL_CONTATO_ORIGINAL']
    assert set(json.loads(original.valores_originais[0])) == set(CABECALHO_CONTATOS_SEM_ENDERECO)


def test_045a_completo_continua_com_endereco():
    lote = LeitorSuperlogica045A('Solar das Dunas', '1062').ler(contatos_completos([contato()]), contexto=CTX)
    assert lote.pessoas[0].contato.endereco.cidade == 'Cidade Ficticia'


def test_045a_cabecalho_fora_dos_dois_layouts_falha():
    b = Workbook(); s = b.active
    s.append(['045A Machado de Assis (901)']); s.append(['Contatos das unidades']); s.append([])
    s.append(list(CABECALHO_CONTATOS_SEM_ENDERECO[:-1])); s.append(['Total de Contatos: 0'])
    out = BytesIO(); b.save(out)
    with pytest.raises(ErroLeitura) as e:
        LeitorSuperlogica045A('Machado de Assis', '901', 'numero_sem_bloco').ler(out.getvalue(), contexto=CTX)
    assert e.value.codigo == 'SL_CABECALHO_INVALIDO'


def test_reconhece_relatorio_e_045a_xlsx_do_perfil_euro():
    assert reconhecer(financeiro())[0]['id'] == PERFIL
    assert reconhecer(cadastro(), cadastro=True)[0]['id'] == PERFIL


def test_conversao_sindico_excluido_e_contatos_do_045a(tmp_path):
    r = analisar(financeiro(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='mda_ficticio', destino=tmp_path,
                 cadastro=cadastro(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert [(d['CEDENTE'], d['NM_DIVIDA_CEDENTE'], d['CPF'], d['EMAIL1']) for d in dividas] == [
        (f'BL00-UNI1002-{SUFIXO}', 'COTA 08/2026', CPF, 'zero@exemplo.invalid')]


def test_http(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('i.pdf', financeiro()), 'cadastro': ('c.xlsx', cadastro())})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-26', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
