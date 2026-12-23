"""Condomínio Edifício Gibran (ALTERNATIVA ADM, AlmahCondos em PDF): somente documentos fictícios.

Relatório de Inadimplência sem nome do devedor + Proprietários e Locatários. Prazo 30 da régua; apartamento
"0101" -> BL00-UNI0101-GIBRAN e vaga "VE-01" -> BLVG-VE-01-GIBRAN; agrupamento vira uma dívida por componente;
parcela de acordo fica retida; descrição COTA MM/AAAA do vencimento, sem número.
"""
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.almah_pdf import LeitorAlmahCadastro, LeitorAlmahInadimplencia, identificar
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import (CPF, EMISSAO, LOCATARIO, NOME_COND, PROPRIETARIO, agrupamento, boleto, cadastro,
                       inadimplencia, unidade_cad, venc)

PID = 'gibran'
SAIDA = 'alternativa_gibran_template_diagnostico'


def ctx():
    return ContextoLeitura(PERFIS[PID]['condominio_id'], 'adm_alternativa', 'x', 'teste', PID)


def ler(raw):
    return LeitorAlmahInadimplencia(NOME_COND).ler(raw, contexto=ctx())


def linhas(tmp):
    w = load_workbook(tmp / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def completo():
    return inadimplencia([[boleto('0101', '100001', 31), boleto('0101', '100002', 30)],
                          [boleto('0202', '100003', 60, acordo=True)],
                          [agrupamento([('0303', '300001', '250.00'), ('VE-01', '300002', '30.00')], dias=40)]])


def cad_completo():
    return cadastro([unidade_cad('0101'), unidade_cad('0202'), unidade_cad('0303', locatarios=(LOCATARIO,)),
                     unidade_cad('VE-01')])


def test_perfil_alternativa_prazo_30_linha_206():
    p = PERFIS[PID]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha'], p['nome_impresso']) == (
        'almah_pdf', 'adm_alternativa', 30, 206, NOME_COND)


def test_reconhece_pelo_nome_impresso_e_papel():
    assert identificar(inadimplencia()) == (NOME_COND, 'inadimplencia')
    assert identificar(cadastro()) == (NOME_COND, 'cadastro')
    assert reconhecer(inadimplencia())[0]['id'] == PID
    assert reconhecer(cadastro(), cadastro=True)[0]['id'] == PID
    with pytest.raises(ErroLeitura):
        reconhecer(inadimplencia(nome='CONDOMINIO FICTICIO DIVERSO'))
    with pytest.raises(ErroLeitura):
        reconhecer(cadastro())


def test_valor_original_competencia_e_encargos_separados():
    lote = ler(inadimplencia([[boleto('0101', '100001', 40, orig='300.00', multa='6.00', juros='3.00')]]))
    b, = lote.boletos
    assert (b.identificador, b.composicao.total_original, b.multa, b.juros) == ('100001', Decimal('300.00'),
                                                                              Decimal('6.00'), Decimal('3.00'))
    assert b.competencia == f'{venc(40):%Y-%m}' and lote.unidades[0].unidade_original == '0101'


def test_agrupamento_vira_um_boleto_por_componente_sem_ratear_encargos():
    lote = ler(inadimplencia([[agrupamento([('0303', '300001', '250.00'), ('VE-01', '300002', '30.00')])]]))
    assert sorted((u.unidade_original for u in lote.unidades)) == ['0303', 'VE-01']
    assert [(b.identificador, b.composicao.total_original, b.multa, b.juros) for b in lote.boletos] == [
        ('300001', Decimal('250.00'), None, None), ('300002', Decimal('30.00'), None, None)]
    assert sum(r.codigo == 'ALMAH_COMPONENTE_DE_AGRUPAMENTO' for r in lote.ressalvas) == 2
    with pytest.raises(ErroLeitura) as e:
        ler(inadimplencia([[agrupamento([('0303', '300001', '250.00'), ('VE-01', '300002', '30.00')], orig='281.00')]]))
    assert e.value.codigo == 'ALMAH_AGRUPAMENTO_COM_SOMA_DIVERGENTE'


def test_parcela_de_acordo_tem_alerta_critico():
    lote = ler(inadimplencia([[boleto('0202', '100003', 60, acordo=True)]]))
    b, = lote.boletos
    assert b.competencia is None
    assert [r.registro_id for r in lote.ressalvas if r.codigo == 'ALMAH_PARCELA_DE_ACORDO_RETIDA'] == [b.id]


@pytest.mark.parametrize('kwargs,codigo', [
    (dict(subtotal={'orig': Decimal('1'), 'pagto': Decimal(0), 'multa': Decimal('6'), 'juros': Decimal('3'),
                    'total': Decimal('10')}), 'ALMAH_SUBTOTAL_DIVERGENTE'),
    (dict(registros=2), 'ALMAH_CONTAGEM_DE_REGISTROS_DIVERGENTE'),
])
def test_fechamentos_sao_conferidos(kwargs, codigo):
    with pytest.raises(ErroLeitura) as e:
        ler(inadimplencia(**kwargs))
    assert e.value.codigo == codigo


def test_boleto_com_pagamento_nao_e_suportado():
    with pytest.raises(ErroLeitura) as e:
        ler(inadimplencia([[boleto(pagto='10.00', total='309.00')]]))
    assert e.value.codigo == 'ALMAH_BOLETO_COM_PAGAMENTO_NAO_SUPORTADO'


def test_cadastro_proprietario_locatario_e_email_quebrado():
    cad = LeitorAlmahCadastro(NOME_COND).ler(cadastro([unidade_cad('0101', locatarios=(LOCATARIO,))]), contexto=ctx())
    assert cad.unidades_lidas == ('0101',)
    assert [(p.tipo, p.nome) for p in cad.pessoas] == [('Proprietário', PROPRIETARIO), ('Locatário', LOCATARIO)]
    dono = cad.pessoas[0]
    assert dono.emails == ('pessoa.ficticia@example.invalid',) and dono.documento is not None
    assert [(t.ddd, t.numero) for t in dono.telefones] == [('67', '999990001')]
    with pytest.raises(ErroLeitura) as e:
        LeitorAlmahCadastro(NOME_COND).ler(cadastro(registros=5), contexto=ctx())
    assert e.value.codigo == 'ALMAH_CADASTRO_CONTAGEM_DIVERGENTE'


def test_codificador_apartamento_e_vaga_sem_bloco():
    perfil = PerfilIdentificadores.model_validate(next(p for p in _saidas() if p['id'] == SAIDA))
    assert [f.padrao_literal for f in perfil.formatos_unidade] == [None, 'VE-[0-9]{2}', 'VE-[0-9]{2}M']
    dados = next(p for p in _saidas() if p['id'] == SAIDA)
    # Literal sem letra fixa no mesmo bloco de um numérico seria ambíguo.
    with pytest.raises(ValueError):
        PerfilIdentificadores.model_validate(dict(dados, formatos_unidade=dados['formatos_unidade'] + [
            {'bloco_original': '', 'tipo': 'literal', 'bloco_cedente': 'VG', 'bloco_complemento': 'VG',
             'padrao_literal': '[0-9]{3}'}]))
    # Vaga no mesmo bloco de saída do apartamento poderia colidir.
    with pytest.raises(ValueError):
        PerfilIdentificadores.model_validate(dict(dados, formatos_unidade=[dados['formatos_unidade'][0], dict(
            dados['formatos_unidade'][1], bloco_cedente='00')]))


def _saidas():
    import json
    from pathlib import Path
    import conversor.web.service as s
    return json.loads((Path(s.__file__).parent / 'perfis_saida.json').read_text(encoding='utf-8'))


def test_conversao_prazo_30_vaga_acordo_e_cota_do_vencimento(tmp_path):
    r = analisar(completo(), PedidoDiagnostico(data_ref=EMISSAO, modo='A'), processamento_id='gibran_ficticio',
                 destino=tmp_path, cadastro=cad_completo(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PID
    dividas = sorted(([l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['VL_PARCELA']]
                      for l in linhas(tmp_path) if l['VL_PARCELA']), key=lambda l: l[0])
    # 30 dias exatos não passam (> 30); a parcela de acordo (60 dias) fica retida.
    assert dividas == [
        ['BL00-UNI0101-GIBRAN', 'BL00-UNI0101', f'COTA {venc(31):%m/%Y}', 300.0],
        ['BL00-UNI0303-GIBRAN', 'BL00-UNI0303', f'COTA {venc(40):%m/%Y}', 250.0],
        ['BLVG-VE-01-GIBRAN', 'BLVG-VE-01', f'COTA {venc(40):%m/%Y}', 30.0]]
    d = next(l for l in linhas(tmp_path) if l['VL_PARCELA'])
    assert (d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE'], d['NOME'], d['CPF']) == (
        'ALTERNATIVA ADM', 'CONDOMINIO EDIFICIO GIBRAN', PROPRIETARIO, CPF)


def test_unidade_sem_cadastro_nao_recebe_titular(tmp_path):
    r = analisar(inadimplencia([[boleto('0101', '100001', 40)]]), PedidoDiagnostico(data_ref=EMISSAO, modo='A'),
                 processamento_id='gibran_sem', destino=tmp_path, cadastro=cadastro([unidade_cad('0909')]),
                 historico=(), estado_historico='nao_disponivel')
    assert (r['resumo']['dividas_efetivamente_geradas'], r['resumo']['revisao']) == (0, 1)
    d, = r['decisoes']
    assert d['situacao'] == 'revisao' and 'TITULAR_AUSENTE' in d['motivos']


@pytest.mark.parametrize('condominio', ['auto', PID])
def test_http_inadimplencia_e_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': EMISSAO.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', completo()), 'cadastro': ('c.pdf', cad_completo())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
