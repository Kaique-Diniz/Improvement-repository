"""Residencial Boghos II (AUTO GESTÃO, Superlógica XLSX, um relatório por torre): envio em lote.

Somente documentos fictícios. Cada torre é um condomínio próprio na Superlógica (003A e 045A
com nome, bloco e código impressos); o perfil une as dez torres num único Excel.
"""
from collections import Counter
from datetime import timedelta
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from conversor.readers.superlogica_identity import leitor
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, classificar_lote, reconhecer, separar_lote
from .fixtures import BASE, CPF, NOME, _salvar, contato, contatos, inadimplentes, lancamento

PERFIL = 'residencial_boghos_ii'
ORIGIN = 'http://127.0.0.1'
SEGMENTOS = {s['codigo_origem']: s for s in PERFIS[PERFIL]['fontes_compostas']['segmentos']}
MACUCO, BEIJA_FLOR = SEGMENTOS['2'], SEGMENTOS['6']


def venc(dias):
    return f'{BASE - timedelta(days=dias):%d/%m/%y}'


def torre(seg, unidades, juridicas=()):
    def marcar(s):
        for row in s.iter_rows():
            if any(str(row[0].value or '').startswith(j + '  - ') for j in juridicas):
                row[1].value = 'Jurídico'
    return inadimplentes(unidades, nome=seg['nome_documentado'], codigo=seg['codigo_origem'], mutar=marcar)


def contatos_torre(seg, registros):
    return contatos(registros, nome=seg['nome_documentado'], codigo=seg['codigo_origem'])


def continuacao(nome, tipo, documento=''):
    return [None, nome, tipo, '', '', '', '', '', '', '', '', documento, '', '', '']


def ctx():
    return ContextoLeitura(PERFIS[PERFIL]['condominio_id'], 'auto_gestao', 'x', 'teste', PERFIL)


def outro_xlsx():
    b = Workbook(); b.active.append(['Planilha qualquer'])
    return _salvar(b)


def test_perfil_declara_dez_torres_com_bloco_e_codigo_proprios():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['dias'], p['superlogica_formato_unidade']) == (
        'superlogica_xlsx', 'auto_gestao', 45, 'numero_bloco_curto')
    assert p['fontes_compostas']['exigir_todos'] is True
    blocos = [s['bloco'] for s in SEGMENTOS.values()]
    assert sorted(blocos) == [str(b) for b in range(14, 24)] and len(SEGMENTOS) == 10
    assert all(s['nome_documentado'] == f"BLOCO {s['bloco']} - EDIFÍCIO {s['rotulo']}" for s in SEGMENTOS.values())


def test_cada_torre_e_reconhecida_pelo_nome_e_codigo_impressos():
    perfil, codigo, formato = reconhecer(torre(MACUCO, [('131 14', NOME, [lancamento()])]))
    assert (perfil['id'], codigo, formato) == (PERFIL, '2', 'superlogica_inadimplentes_xlsx_v1')
    perfil, codigo, formato = reconhecer(contatos_torre(BEIJA_FLOR, [contato('045 17')]), cadastro=True)
    assert (perfil['id'], codigo, formato) == (PERFIL, '6', 'superlogica_contatos_xlsx_v1')
    falso = dict(MACUCO, codigo_origem='99')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(torre(falso, [('131 14', NOME, [lancamento()])]))
    assert erro.value.codigo == 'CONDOMINIO_DESCONHECIDO_OU_AMBIGUO'


def test_unidade_numero_bloco_e_marcacao_juridico_preservada():
    raw = torre(MACUCO, [('131 14', NOME, [lancamento()]), ('132 14', 'OUTRA PESSOA FICTICIA', [lancamento(codigo=9000002)])],
                juridicas=('132 14',))
    lote = leitor(PERFIS[PERFIL], False, '2').ler(raw, contexto=ctx())
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('14', '131'), ('14', '132')]
    juridico = [r for r in lote.ressalvas if r.codigo == 'SL_UNIDADE_EM_COBRANCA_JURIDICA']
    assert len(juridico) == 1 and juridico[0].gravidade == 'informativo' and juridico[0].valores_originais == ('Jurídico',)
    assert not any(r.codigo == 'SL_UNIDADE_FORA_DO_PADRAO_DOCUMENTADO' for r in lote.ressalvas)


@pytest.mark.parametrize('cadastro', [False, True])
def test_unidade_de_outro_bloco_no_relatorio_da_torre_bloqueia(cadastro):
    raw = (contatos_torre(MACUCO, [contato('131 15')]) if cadastro
           else torre(MACUCO, [('131 15', NOME, [lancamento()])]))
    with pytest.raises(ErroLeitura) as erro:
        leitor(PERFIS[PERFIL], cadastro, '2').ler(raw, contexto=ctx())
    assert erro.value.codigo == 'SL_BLOCO_DIVERGENTE_DO_RELATORIO'


def test_proprietario_em_linha_seguinte_do_grupo_e_associado_e_dois_proprietarios_nao():
    raw = contatos_torre(MACUCO, [
        contato('131 14', 'DEPENDENTE FICTICIO', tipo='Dependente', documento=''),
        continuacao(NOME, 'Proprietário', CPF),
        contato('132 14', 'PRIMEIRO DONO FICTICIO'),
        continuacao('SEGUNDO DONO FICTICIO', 'Proprietário'),
        contato('133 14', 'IMOBILIARIA FICTICIA', tipo='Imobiliária', documento='')])
    lote = leitor(PERFIS[PERFIL], True, '2').ler(raw, contexto=ctx())
    assert [(u.unidade_original, p.nome) for u, p in zip(lote.unidades, lote.pessoas)] == [('131', NOME)]
    assert lote.pessoas[0].evidencias_documentais[0].documento.valor == CPF
    codigos = Counter(r.codigo for r in lote.ressalvas)
    assert codigos['SL_PROPRIETARIOS_MULTIPLOS_NAO_ASSOCIADOS'] == 1 and codigos['SL_CONTATO_NAO_ASSOCIAVEL'] == 3


def test_outros_perfis_superlogica_continuam_lendo_so_a_primeira_linha():
    from .fixtures import contatos as contatos_solar
    raw = contatos_solar([contato('004 BLOCO 01', 'DEPENDENTE FICTICIO', tipo='Dependente'),
                          continuacao(NOME, 'Proprietário', CPF), contato('005 BLOCO 01')])
    lote = leitor(PERFIS['solar_das_dunas'], True).ler(raw, contexto=ContextoLeitura(
        PERFIS['solar_das_dunas']['condominio_id'], PERFIS['solar_das_dunas']['administradora_id'], 'x', 't', 's'))
    assert [u.unidade_original for u in lote.unidades] == ['005']


def test_lote_classificado_pelo_conteudo_com_recusas_por_arquivo():
    fin_m = torre(MACUCO, [('131 14', NOME, [lancamento()])])
    cad_b = contatos_torre(BEIJA_FLOR, [contato('045 17')])
    fin_b = torre(BEIJA_FLOR, [('045 17', NOME, [lancamento()])])
    r = classificar_lote([cad_b, fin_m, outro_xlsx(), fin_m, fin_b])
    assert r['perfil'] == PERFIL and r['valido'] is False
    assert [(i.get('papel'), i.get('rotulo'), i.get('erro')) for i in r['itens']] == [
        ('cadastro', 'BEIJA-FLOR', None), ('inadimplencia', 'MACUCO', None), (None, None, 'LOTE_ARQUIVO_NAO_RECONHECIDO'),
        ('inadimplencia', 'MACUCO', 'FONTE_COMPOSTA_DUPLICADA'), ('inadimplencia', 'BEIJA-FLOR', None)]
    recebidos = {s['rotulo']: (s['inadimplencia'], s['cadastro']) for s in r['segmentos']}
    assert recebidos['MACUCO'] == (True, False) and recebidos['BEIJA-FLOR'] == (True, True)
    assert sum(any(v) for v in recebidos.values()) == 2
    with pytest.raises(ErroLeitura) as erro:
        separar_lote([cad_b, fin_m, outro_xlsx()])
    assert erro.value.codigo == 'LOTE_ARQUIVO_NAO_RECONHECIDO'
    # Ordem do perfil (bloco 14 antes do 17), não a ordem de envio.
    _, financeiros, cadastros = separar_lote([fin_b, cad_b, fin_m])
    assert financeiros == (fin_m, fin_b) and cadastros == (cad_b,)


def test_lote_de_outro_condominio_ou_misturado_e_recusado():
    from .fixtures import inadimplentes as solar
    with pytest.raises(ErroLeitura) as erro:
        classificar_lote([solar(), torre(MACUCO, [('131 14', NOME, [lancamento()])])])
    assert erro.value.codigo == 'LOTE_COM_MAIS_DE_UM_CONDOMINIO'
    with pytest.raises(ErroLeitura) as erro:
        classificar_lote([solar()])
    assert erro.value.codigo == 'FONTES_ADICIONAIS_NAO_HABILITADAS_PARA_O_PERFIL'


def _linhas(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def _torres():
    # Mesmo código de boleto nas duas torres: cada torre numera os seus boletos.
    fin_m = torre(MACUCO, [('131 14', 'TITULAR FINANCEIRO FICTICIO', [
        lancamento(venc(46), '09/2026', 9000001), lancamento(venc(45), '09/2026', 9000002)])], juridicas=('131 14',))
    fin_b = torre(BEIJA_FLOR, [('045 17', NOME, [lancamento(venc(80), '08/2026', 9000001)])])
    cad_m = contatos_torre(MACUCO, [contato('131 14', 'RESIDENTE FICTICIO', tipo='Residente', documento=''),
                                    continuacao('TITULAR FINANCEIRO FICTICIO', 'Proprietário', CPF)])
    return fin_m, fin_b, cad_m


def test_conversao_em_lote_une_torres_codifica_pelo_template_e_avisa_torres_ausentes(tmp_path):
    fin_m, fin_b, cad_m = _torres()
    _, financeiros, cadastros = separar_lote([cad_m, fin_b, fin_m])
    r = analisar(financeiros[0], PedidoDiagnostico(data_ref=BASE, modo='A'), processamento_id='boghos_ficticio',
                 destino=tmp_path, inadimplencias_adicionais=financeiros[1:], cadastros_adicionais=cadastros,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    linhas = _linhas(tmp_path)
    # 46 dias de atraso entra, 45 não (> 45); a marcação Jurídico não altera a seleção.
    assert sorted((l['CEDENTE'], l['NM_DIVIDA_CEDENTE']) for l in linhas) == [
        ('BLO14-UNI0131-1318', 'COTA 09/2026 - 1'), ('BLO17-UNI0045-1318', 'COTA 08/2026 - 1')]
    assert {(l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) for l in linhas} == {('AUTO GESTAO2', 'RESIDENCIAL BOGHOS II')}
    macuco = next(l for l in linhas if l['CEDENTE'].startswith('BLO14'))
    assert macuco['CPF'] == CPF
    ocorrencias = Counter((o['codigo'], o['gravidade']) for o in r['ocorrencias'])
    assert ocorrencias[('FONTE_COMPOSTA_SEGMENTO_AUSENTE', 'alerta')] == 8
    assert ocorrencias[('FONTE_COMPOSTA_CADASTRO_AUSENTE', 'alerta')] == 9


def _boot(c):
    assert c.get('/').status_code == 200
    c.headers.update({'origin': ORIGIN, 'x-csrf-token': c.get('/api/sessao').json()['csrf']})


def test_web_identifica_lote_e_converte_com_o_principal_repetido_no_lote(tmp_path):
    fin_m, fin_b, cad_m = _torres()
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        _boot(c)
        r = c.post('/api/identificar-lote', files=[('lote', ('a.xlsx', fin_b)), ('lote', ('b.xlsx', cad_m)),
                                                   ('lote', ('c.xlsx', fin_m)), ('lote', ('d.xlsx', outro_xlsx()))])
        assert r.status_code == 200
        dados = r.json()
        assert dados['perfil'] == PERFIL and dados['valido'] is False
        assert [i.get('erro') for i in dados['itens']] == [None, None, None, 'LOTE_ARQUIVO_NAO_RECONHECIDO']
        assert all('leitor' not in i for i in dados['itens'])
        ident = c.post('/api/identificar', files={'inadimplencia': ('principal.xlsx', fin_m)})
        assert ident.status_code == 200 and ident.json()['perfil'] == PERFIL
        lote = [('lote', (n, raw)) for n, raw in (('a.xlsx', fin_b), ('b.xlsx', cad_m), ('c.xlsx', fin_m))]
        r = c.post('/api/conversoes', data={'data_ref': BASE.isoformat(), 'modo': 'A', 'condominio': PERFIL,
                                            'contexto': ident.json()['contexto']},
                   files=[('inadimplencia', ('principal.xlsx', fin_m)), *lote])
        assert r.status_code == 200, r.text
        excel = c.get('/api/conversoes/' + r.json()['id'] + '/excel')
        ws = load_workbook(BytesIO(excel.content)).active
        assert sorted(row[1] for row in ws.iter_rows(min_row=2, values_only=True)) == [
            'BLO14-UNI0131-1318', 'BLO17-UNI0045-1318']
        r = c.post('/api/conversoes', data={'data_ref': BASE.isoformat(), 'modo': 'A', 'condominio': PERFIL},
                   files=[('inadimplencia', ('principal.xlsx', fin_m)), ('inadimplencia_adicional', ('x.xlsx', fin_b)),
                          ('lote', ('b.xlsx', cad_m))])
        assert r.status_code == 422 and r.json()['detail'] == 'LOTE_E_CAMPOS_ADICIONAIS_SIMULTANEOS'
