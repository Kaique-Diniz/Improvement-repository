"""CPF cadastral: dados exclusivamente sintéticos; nenhuma referência privada."""
from dataclasses import replace
from datetime import date
from decimal import Decimal
from io import BytesIO
import json

import pytest
from openpyxl import load_workbook

from conversor.domain.canonical import documento_validado
from conversor.domain.documents import resolver_documento
from conversor.domain.template import COLUNAS
from conversor.readers.passaredo_cadastro import normalizar_documento
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import reconhecer, ler
from tests.int02.fixtures import caso, homologar, CPF, NOME
from tests.int02.test_integracao import executar, ler_saida
from tests.itajuba import fixtures as itj

PERFIS = ('parque_santa_monica', 'vero_encanto', 'itajuba', 'terraco_beach_parque')
REF_SEM_DIVIDAS = date(2026, 10, 7)


@pytest.mark.parametrize('perfil', PERFIS)
def test_modo_b_sem_divida_reaproveita_documento_comprovado(tmp_path, monkeypatch, perfil):
    c = caso(perfil); homologar(monkeypatch, [c])
    a = executar(tmp_path/'a', c, ref=REF_SEM_DIVIDAS)
    b = executar(tmp_path/'b', c, ref=REF_SEM_DIVIDAS, modo='B')
    assert a['data_ref'] == b['data_ref'] == '2026-10-07'
    assert a['resumo']['dividas_efetivamente_geradas'] == b['resumo']['dividas_efetivamente_geradas'] == 0
    assert a['resumo']['cadastros_adicionais'] == 0 and not a['arquivo_teste_disponivel']
    assert b['resumo']['cadastros_adicionais'] == 1
    rows = ler_saida(tmp_path/'b')
    assert rows[0] == COLUNAS and len(rows) == 2 and rows[1][2] == CPF
    assert all(v is None for v in rows[1][24:30])
    assert not b['autoriza_cobranca'] and not b['permite_exportacao_operacional']


@pytest.mark.parametrize('perfil', PERFIS)
def test_modo_b_preserva_financeiro_a_e_documento_cadastral(tmp_path, monkeypatch, perfil):
    c = caso(perfil); homologar(monkeypatch, [c])
    a = executar(tmp_path/'a', c)
    b = executar(tmp_path/'b', c, modo='B')
    ra, rb = ler_saida(tmp_path/'a'), ler_saida(tmp_path/'b')
    assert ra[0] == rb[0] == COLUNAS
    assert [r for r in rb[1:] if r[29] is not None] == ra[1:]
    assert a['resumo']['dividas_efetivamente_geradas'] == b['resumo']['dividas_efetivamente_geradas'] == 1
    assert Decimal(str(ra[1][29])).quantize(Decimal('.01')) == Decimal(c.valor)
    assert len(rb) == 3 and all(row[2] == CPF for row in rb[1:])
    assert rb[-1][24:30] == (None,)*6


@pytest.mark.parametrize('perfil', PERFIS)
@pytest.mark.parametrize('causa', ['invalido', 'ausente', 'divergente', 'multiplo'])
def test_retencoes_legitimas_permanecem_sem_atribuicao(tmp_path, monkeypatch, perfil, causa):
    nome = 'Pessoa Ficticia Alfa E Pessoa Ficticia Beta' if causa == 'multiplo' else NOME
    c = caso(perfil, nome=nome, nome_cad='Pessoa Ficticia Diferente' if causa == 'divergente' else nome,
        documento='' if causa == 'ausente' else '00000000000' if causa == 'invalido' else CPF)
    homologar(monkeypatch, [c])
    result = executar(tmp_path, c, ref=REF_SEM_DIVIDAS, modo='B')
    rows = ler_saida(tmp_path)
    assert result['resumo']['dividas_efetivamente_geradas'] == 0
    assert rows[0] == COLUNAS and len(rows) == 2 and rows[1][2] is None
    assert not any(rows[1][11:24])


@pytest.mark.parametrize('financeiro', PERFIS)
@pytest.mark.parametrize('cadastral', PERFIS)
def test_perfil_cadastral_nao_se_transfere_por_unidade(tmp_path, monkeypatch, financeiro, cadastral):
    c = caso(financeiro)
    other = c if financeiro == cadastral else caso(cadastral)
    homologar(monkeypatch, [c, other])
    if financeiro == cadastral:
        assert executar(tmp_path, c, modo='B')['resumo']['cadastros_adicionais'] == 1
    else:
        with pytest.raises(ErroLeitura):
            executar(tmp_path, replace(c, cadastro=other.cadastro), modo='B')


@pytest.mark.parametrize('formato', ['00000000000', '000"."000"."000"-"00'])
def test_itajuba_excel_mascara_explicita_recupera_zero_com_proveniencia(tmp_path, monkeypatch, formato):
    def mask(book, sheet):
        sheet['D3'].number_format = formato
    raw = itj.cadastro([itj.ficha(nome=NOME, documento=int(CPF))], mutar=mask)
    c = replace(caso('itajuba'), cadastro=raw); homologar(monkeypatch, [c])
    p, codigo, leitor = reconhecer(raw, cadastro=True, perfil_informado='itajuba')
    lote, _ = ler(raw, p, codigo, leitor, 'cadastro')
    assert resolver_documento(lote.pessoas[0]).valor == CPF
    assert any(n.codigo == 'ITAJUBA_DOCUMENTO_RECUPERADO_MASCARA_EXCEL' for n in lote.ressalvas)
    result = executar(tmp_path, c, modo='B', ref=REF_SEM_DIVIDAS)
    assert result['resumo']['dividas_efetivamente_geradas'] == 0
    assert ler_saida(tmp_path)[1][2] == CPF


@pytest.mark.parametrize('valor,formato', [(191, 'General'), ('191', '00000000000'), (191.25, '00000000000'),
    (True, '00000000000'), (11111111111, '00000000000')])
def test_itajuba_nao_inventa_documento_sem_mascara_valida(tmp_path, monkeypatch, valor, formato):
    def mask(book, sheet):
        sheet['D3'].number_format = formato
    c = replace(caso('itajuba'), cadastro=itj.cadastro([itj.ficha(nome=NOME, documento=valor)], mutar=mask))
    homologar(monkeypatch, [c]); executar(tmp_path, c, modo='B', ref=REF_SEM_DIVIDAS)
    assert ler_saida(tmp_path)[1][2] is None


@pytest.mark.parametrize('valor,esperado', [('000.000.001-91', CPF), (CPF, CPF), (None, ''), ('', ''),
    ('00000000000', ''), ('123', ''), ('abc00000000191', ''), ('00000000190', ''),
    (11144477735, '11144477735'), (11144477735.25, '')])
def test_normalizacao_existente_nao_relaxa_verificadores(valor, esperado):
    doc = normalizar_documento(valor)
    assert (documento_validado(doc) if doc else '') == esperado


@pytest.mark.parametrize('perfil', PERFIS)
def test_documento_com_mascara_cpf_continua_texto(tmp_path, monkeypatch, perfil):
    c = caso(perfil, documento='000.000.001-91')
    if perfil in ('parque_santa_monica', 'terraco_beach_parque'):
        if perfil == 'parque_santa_monica':
            from tests.oma import fixtures as f
            fields = {'bloco':'01', 'numero':'000001'}
        else:
            from tests.beach_parque import fixtures as f
            fields = {'bloco':'A', 'numero':'A00001'}
        # A fixture básica escolhe o rótulo por comprimento bruto. Construir
        # explicitamente CPF com máscara, sem convertê-lo em campo CNPJ.
        def mask(page, lines):
            return [(x,y,t.replace('CPF: '+CPF, 'CPF: 000.000.001-91')) for x,y,t in lines]
        c = replace(c, cadastro=f.cadastro([f.ficha(**fields, nome=NOME, documento=CPF)], mutar=mask))
    homologar(monkeypatch, [c])
    executar(tmp_path, c, modo='B', ref=REF_SEM_DIVIDAS)
    book = load_workbook(tmp_path/'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    try:
        cell = book['Dados']['C2']
        assert cell.value == CPF and cell.data_type == 's'
    finally:
        book.close()


@pytest.mark.parametrize('perfil', PERFIS)
def test_cnpj_valido_em_linha_cadastral_comprovada(tmp_path, monkeypatch, perfil):
    cnpj = '00000000000191'
    c = caso(perfil, documento=cnpj)
    if perfil == 'vero_encanto':
        from tests.vero import fixtures as vero
        c = replace(c, cadastro=vero.cadastro([vero.ficha(pessoas=[
            vero.participante(nome=NOME, documento=cnpj, tipo='Jurídica')])]))
    homologar(monkeypatch, [c]); executar(tmp_path, c, modo='B', ref=REF_SEM_DIVIDAS)
    assert ler_saida(tmp_path)[1][2] == cnpj


@pytest.mark.parametrize('perfil', ['parque_santa_monica', 'terraco_beach_parque'])
def test_cpf_de_pagador_nao_preenche_titular(tmp_path, monkeypatch, perfil):
    if perfil == 'parque_santa_monica':
        from tests.oma import fixtures as f
        cad = f.cadastro([f.ficha(bloco='01', numero='000001', nome=NOME, documento='', pagador=True)])
    else:
        from tests.beach_parque import fixtures as f
        cad = f.cadastro([f.ficha(bloco='A', numero='A00001', nome=NOME, documento='', pagador=True)])
    c = replace(caso(perfil), cadastro=cad); homologar(monkeypatch, [c])
    executar(tmp_path, c, modo='B', ref=REF_SEM_DIVIDAS)
    assert ler_saida(tmp_path)[1][2] is None


@pytest.mark.parametrize('formato', ['00000000000000', '00"."000"."000"/"0000"-"00'])
def test_excel_cnpj_com_zero_so_por_mascara_explicita(tmp_path, monkeypatch, formato):
    cnpj = '00000000000191'
    def mask(book, sheet):
        sheet['D3'].number_format = formato
    c = replace(caso('itajuba'), cadastro=itj.cadastro([itj.ficha(nome=NOME, documento=int(cnpj))], mutar=mask))
    homologar(monkeypatch, [c]); executar(tmp_path, c, modo='B', ref=REF_SEM_DIVIDAS)
    assert ler_saida(tmp_path)[1][2] == cnpj


@pytest.mark.parametrize('perfil', PERFIS)
def test_endereco_persistente_nao_e_apagado_por_alteracao_documental(tmp_path, monkeypatch, perfil):
    from fastapi.testclient import TestClient
    from tests.mvp_f1.test_regression import app, config, save, convert, rows
    from tests.web.test_classic_local import boot, ORIGIN, ADDRESS
    valid = caso(perfil); invalid = caso(perfil, documento='00000000000')
    with TestClient(app(tmp_path, tmp_path/'configuracao'), base_url=ORIGIN) as client:
        boot(client)
        homologar(monkeypatch, [valid]); url, current = config(client, valid.financeiro, perfil)
        assert save(client, url, current, ADDRESS).status_code == 200
        original = (tmp_path/'configuracao/enderecos_condominios.json').read_bytes()
        for c in [valid, invalid, valid]:
            homologar(monkeypatch, [c])
            for reference in (c.ref, REF_SEM_DIVIDAS):
                result = convert(client, replace(c, ref=reference), 'B')
                output = rows(client.get(f"/api/conversoes/{result['id']}/excel").content)
                for row in output[1:]:
                    assert tuple(row[i] for i in (4,5,7,8,9,10)) == tuple(ADDRESS[k] for k in ('logradouro','numero','cep','bairro','cidade','uf'))
                assert all(bool(row[2]) == (c is valid) for row in output[1:])
                if reference == REF_SEM_DIVIDAS:
                    assert result['resumo']['dividas_efetivamente_geradas'] == 0 and len(output) == 2
                assert (tmp_path/'configuracao/enderecos_condominios.json').read_bytes() == original
                assert client.get(url).json()['endereco'] == ADDRESS


def test_projecao_b_exige_consistencia_de_todos_os_lancamentos(monkeypatch):
    from conversor.application.cadastral_rows import associacao_cadastral_b
    from conversor.application.itajuba import associar
    c = caso('itajuba'); homologar(monkeypatch, [c])
    p, code, reader = reconhecer(c.financeiro, perfil_informado='itajuba')
    fin, _ = ler(c.financeiro, p, code, reader, 'inadimplencia')
    p, code, reader = reconhecer(c.cadastro, cadastro=True, perfil_informado='itajuba')
    cad, _ = ler(c.cadastro, p, code, reader, 'cadastro')
    lote, pessoas, _, _ = associar(fin, cad)
    u = lote.unidades[0]; base = lote.pessoas[0]
    decisions = [{'id':b.id, 'unidade_id':u.id, 'situacao_financeira':'excluido'} for b in lote.boletos]
    result, audit = associacao_cadastral_b(lote, u, base, decisions, pessoas, cad)
    assert resolver_documento(result).valor == CPF and audit['comprovada']
    for mutation in ['ausente', 'outra_unidade', 'nome', 'contato', 'documento']:
        changed = dict(pessoas); key = list(changed)[-1]; person = changed[key]
        if mutation == 'ausente':
            del changed[key]
        elif mutation == 'outra_unidade':
            changed[key] = person.model_copy(update={'unidade_id':'unidade_ficticia_diferente'})
        elif mutation == 'nome':
            changed[key] = person.model_copy(update={'nome':'Pessoa Ficticia Divergente'})
        elif mutation == 'contato':
            changed[key] = person.model_copy(update={'contato':person.contato.model_copy(update={'emails':('outro@example.invalid',)})})
        else:
            changed[key] = person.model_copy(update={'documento':None, 'documento_origem':None, 'evidencias_documentais':()})
        result, audit = associacao_cadastral_b(lote, u, base, decisions, changed, cad)
        assert result is None and not audit['comprovada'] and 'CPF' not in json.dumps(audit)


@pytest.mark.parametrize('perfil', ['parque_santa_monica', 'terraco_beach_parque'])
def test_cpf_rotulado_cnpj_nao_e_promovido_por_ter_digitos_validos(tmp_path, monkeypatch, perfil):
    # Nesta fixture, len(texto)==14 escolhe explicitamente o rótulo CNPJ.
    c = caso(perfil, documento='000.000.001-91'); homologar(monkeypatch, [c])
    executar(tmp_path, c, modo='B', ref=REF_SEM_DIVIDAS)
    assert ler_saida(tmp_path)[1][2] is None
