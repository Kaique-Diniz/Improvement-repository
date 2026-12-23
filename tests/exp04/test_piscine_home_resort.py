"""Piscine Home Resort: fonte composta (residencial 489 + lojas 4891). Fixtures sintéticas."""
from datetime import date, timedelta
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.bbz_cadastro import identificar as identificar_cadastro
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar
from tests.bbz.cadastro_fixtures import CPF, cadastro, ficha
from tests.bbz.conftest import planilha, recibo, unidade
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'piscine_home_resort'
REF = date(2026, 10, 23)
RESIDENCIAL = ('489', 'PISCINE HOME RESORT')
LOJAS = ('4891', 'PISCINE HOME RESORT- LOJAS')
CPF_LOJA = '00000000272'


def _fin(codigo_nome, unidades):
    return planilha(unidades, codigo=codigo_nome[0], nome=codigo_nome[1])


def _cad(codigo_nome, fichas):
    return cadastro([[r for f in fichas for r in f]] if len(fichas) == 1 else [f for f in fichas],
                    total=len(fichas), codigo=codigo_nome[0].zfill(6), nome=codigo_nome[1])


def _residencial():
    return _fin(RESIDENCIAL, [
        unidade('000101', bloco='A', recibos=[
            recibo('90000001', due=date(2026, 9, 10), componentes=[('COTA CONDOMINIAL SET/2026', '300.00'),
                                                                   ('FDO RESERVA SET/2026', '30.00')])]),
        unidade('VG0104', bloco='VG', recibos=[
            recibo('90000002', due=date(2026, 8, 10), componentes=[('ENERGIA AGO/26', '59.65')])])])


def _lojas():
    return _fin(LOJAS, [unidade('LJ0001', bloco='LJ', recibos=[
        recibo('90000003', due=date(2026, 8, 10), componentes=[('COTA CONDOMINIAL AGO/2026', '347.03')])])])


def _linhas(caminho):
    wb = load_workbook(caminho, data_only=True)
    try:
        ws = wb['Dados']; h = [c.value for c in ws[1]]
        return [dict(zip(h, (c.value for c in row))) for row in ws.iter_rows(min_row=2)]
    finally:
        wb.close()


def _analisar(tmp_path, fin, cad=None, *, adicionais=(), cadastros=(), modo='A', perfil='auto'):
    return analisar(fin, PedidoDiagnostico(data_ref=REF, modo=modo, condominio=perfil), processamento_id='ficticio',
                    destino=tmp_path / 'saida', cadastro=cad, inadimplencias_adicionais=adicionais,
                    cadastros_adicionais=cadastros)


def test_perfil_declara_dois_segmentos_e_prazo_31():
    p = PERFIS[PERFIL]
    assert [(s['codigo_origem'], s['rotulo']) for s in p['fontes_compostas']['segmentos']] == [
        ('489', 'residencial'), ('4891', 'lojas')]
    assert p['dias'] == 31 and p['integracao_status'] == 'APROVADA'


def test_residencial_e_lojas_viram_um_unico_arquivo_com_codigos_do_template(tmp_path):
    r = _analisar(tmp_path, _residencial(), _cad(RESIDENCIAL, [ficha('000101', bloco='A'), ficha('VG0104', bloco='VG')]),
                  adicionais=(_lojas(),), cadastros=(_cad(LOJAS, [ficha('LJ0001', bloco='LJ', documento=CPF_LOJA)]),))
    linhas = _linhas(tmp_path / 'saida' / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    assert {(l['CEDENTE'], l['COMPLEMENTO'], l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) for l in linhas} == {
        ('BLA-UNI0101-PISCINE HOME RESORT', 'BLA-UNI0101', 'BBZ2', 'CONDOMINIO PISCINE HOME RESORT'),
        ('BLVG-UNI0104-PISCINE HOME RESORT', 'BLVG-UNI0104', 'BBZ2', 'CONDOMINIO PISCINE HOME RESORT'),
        ('BLLJ-UNI0001-PISCINE HOME RESORT', 'BLLJ-UNI0001', 'BBZ2', 'CONDOMINIO PISCINE HOME RESORT')}
    rot = {v['identificador_origem']: v['rotulo'] for v in r['rotulos_template'].values()}
    # Competência comprovada pela cota; sem cota, mês do vencimento só como apresentação.
    assert rot == {'90000001': 'COTA 09/2026', '90000002': 'COTA 08/2026', '90000003': 'COTA 08/2026'}
    fontes = [(f['papel'], f.get('codigo_origem'), f.get('segmento')) for f in r['fontes'] if f['papel'] != 'regua_requisitos_documentais']
    assert fontes == [('inadimplencia', '489', 'residencial'), ('inadimplencia', '4891', 'lojas'),
                      ('cadastro', '489', 'residencial'), ('cadastro', '4891', 'lojas')]
    segmentos = r['cadastro_bbz']['fontes_compostas']
    assert [(s['codigo_origem'], s['cadastro'], s['unidades_financeiras']) for s in segmentos] == [
        ('489', 'cruzado', 2), ('4891', 'cruzado', 1)]
    assert {l['COMPLEMENTO']: l['CPF'] for l in linhas} == {'BLA-UNI0101': CPF, 'BLVG-UNI0104': CPF, 'BLLJ-UNI0001': CPF_LOJA}


def test_cadastro_de_um_segmento_nunca_preenche_unidade_de_outro(tmp_path):
    # O cadastro das lojas traz uma ficha A/000101, mas só é cruzado com o código 4891.
    cad_lojas = _cad(LOJAS, [ficha('LJ0001', bloco='LJ', documento=CPF_LOJA), ficha('000101', bloco='A', documento=CPF_LOJA)])
    r = _analisar(tmp_path, _residencial(), adicionais=(_lojas(),), cadastros=(cad_lojas,))
    auditoria = {u['unidade_id']: u for u in r['cadastro_bbz']['unidades'].values()}
    estados = sorted(u['estado'] for u in auditoria.values())
    assert estados == ['sem_cadastro', 'sem_cadastro', 'vinculado']
    linhas = _linhas(tmp_path / 'saida' / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    assert {l['COMPLEMENTO']: l['CPF'] for l in linhas} == {'BLA-UNI0101': None, 'BLVG-UNI0104': None, 'BLLJ-UNI0001': CPF_LOJA}


def test_prazo_estritamente_superior_a_31_dias(tmp_path):
    fin = _fin(RESIDENCIAL, [unidade('000101', bloco='A', recibos=[
        recibo('90000001', due=REF - timedelta(days=32), componentes=[('COTA CONDOMINIAL SET/2026', '10.00')]),
        recibo('90000002', due=REF - timedelta(days=31), componentes=[('COTA CONDOMINIAL SET/2026', '20.00')])])])
    _analisar(tmp_path, fin)
    assert [l['VL_PARCELA'] for l in _linhas(tmp_path / 'saida' / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')] == [10]


@pytest.mark.parametrize('caso,codigo', [
    ('repetido', 'FONTE_COMPOSTA_DUPLICADA'),
    ('nome_de_outro_codigo', 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'),
    ('outro_condominio', 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'),
    ('cadastro_repetido', 'CADASTRO_COMPOSTO_DUPLICADO'),
    ('cadastro_de_codigo_ausente', 'CADASTRO_DE_OUTRO_CONDOMINIO')])
def test_fontes_compostas_inconsistentes_bloqueiam(tmp_path, caso, codigo):
    cad_res = _cad(RESIDENCIAL, [ficha('000101', bloco='A')])
    kwargs = {'repetido': dict(adicionais=(_residencial(),)),
              'nome_de_outro_codigo': dict(adicionais=(_fin(('4891', 'PISCINE HOME RESORT'), [unidade('LJ0001', bloco='LJ')]),)),
              'outro_condominio': dict(adicionais=(_fin(('1704', 'CITZY PAULISTA'), [unidade('LJ0001', bloco='LJ')]),)),
              'cadastro_repetido': dict(cad=cad_res, adicionais=(_lojas(),), cadastros=(cad_res,)),
              'cadastro_de_codigo_ausente': dict(cad=_cad(LOJAS, [ficha('LJ0001', bloco='LJ')]))}[caso]
    with pytest.raises(ErroLeitura) as erro:
        _analisar(tmp_path, _residencial(), **kwargs)
    assert erro.value.codigo == codigo


def test_fontes_adicionais_recusadas_em_perfil_sem_fonte_composta(tmp_path):
    citzy = _fin(('1704', 'CITZY PAULISTA'), [unidade('000113', bloco='R')])
    with pytest.raises(ErroLeitura) as erro:
        _analisar(tmp_path, citzy, adicionais=(_lojas(),))
    assert erro.value.codigo == 'FONTES_ADICIONAIS_NAO_HABILITADAS_PARA_O_PERFIL'


def test_lojas_sozinhas_continuam_convertendo_sem_residencial(tmp_path):
    r = _analisar(tmp_path, _lojas())
    assert [l['CEDENTE'] for l in _linhas(tmp_path / 'saida' / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')] == [
        'BLLJ-UNI0001-PISCINE HOME RESORT']
    assert r['perfil'] == PERFIL


def test_cadastro_bbz_com_hifen_suave_e_espaco_rigido_e_lido():
    def reimpresso(_, rows):
        return [(x, y, s.replace(' - ', ' ­ ').replace('E-mail', 'E­mail')) for x, y, s in rows]
    original = identificar_cadastro(_cad(RESIDENCIAL, [ficha('000101', bloco='A')]))
    conteudo = cadastro([ficha('000101', bloco='A')], codigo='000489', nome='PISCINE HOME RESORT', mutar=reimpresso)
    identidade = identificar_cadastro(conteudo)
    assert identidade['codigo'] == original['codigo'] and identidade['unidades_resumo'] == 1
    assert identidade['caracteres_normalizados']['u00ad_hifen'] > 0
    assert 'caracteres_normalizados' not in original


def test_resultado_nao_depende_de_qual_relatorio_e_o_principal(tmp_path):
    cad_res = _cad(RESIDENCIAL, [ficha('000101', bloco='A'), ficha('VG0104', bloco='VG')])
    cad_lj = _cad(LOJAS, [ficha('LJ0001', bloco='LJ', documento=CPF_LOJA)])
    _analisar(tmp_path / 'r', _residencial(), cad_res, adicionais=(_lojas(),), cadastros=(cad_lj,))
    _analisar(tmp_path / 'l', _lojas(), cad_lj, adicionais=(_residencial(),), cadastros=(cad_res,))
    assert _linhas(tmp_path / 'r' / 'saida' / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx') == _linhas(
        tmp_path / 'l' / 'saida' / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')


def test_http_cadastro_no_campo_de_inadimplencia_recebe_orientacao(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/identificar', files={'inadimplencia': ('c.pdf', _cad(RESIDENCIAL, [ficha('000101', bloco='A')]))})
        assert r.status_code == 422 and r.json()['detail'] == 'CADASTRO_NO_CAMPO_DE_INADIMPLENCIA'
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('protecao,papel,esperado', [
    ('permitida', 'cadastro', 200), ('permitida', 'cadastro_adicional', 200),
    ('proibida', 'cadastro', 422), ('senha', 'cadastro', 422)])
def test_http_cadastro_protegido_sem_senha_com_extracao_permitida(tmp_path, protecao, papel, esperado):
    protegido = cadastro([ficha('000101', bloco='A')] if papel == 'cadastro' else [ficha('LJ0001', bloco='LJ')],
                         codigo='000489' if papel == 'cadastro' else '004891',
                         nome=RESIDENCIAL[1] if papel == 'cadastro' else LOJAS[1], protecao=protecao)
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': PERFIL},
                   files={'inadimplencia': ('a.xlsx', _residencial()), 'inadimplencia_adicional': ('b.xlsx', _lojas()),
                          papel: ('c.pdf', protegido)})
        assert r.status_code == esperado, r.text
    assert not list(tmp_path.iterdir())


def test_cadastro_protegido_continua_recusado_em_perfil_sem_a_excecao(tmp_path):
    protegido = cadastro([ficha('000113', bloco='R')], codigo='001704', nome='CITZY PAULISTA', protecao='permitida')
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': 'citzy_paulista'},
                   files={'inadimplencia': ('a.xlsx', _fin(('1704', 'CITZY PAULISTA'), [unidade('000113', bloco='R')])),
                          'cadastro': ('c.pdf', protegido)})
        assert r.status_code == 422
    assert not list(tmp_path.iterdir())


def test_http_aceita_relatorio_e_cadastro_adicionais(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        fin = _residencial()
        assert c.post('/api/identificar', files={'inadimplencia': ('a.xlsx', fin)}).json()['perfil'] == PERFIL
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': PERFIL},
                   files={'inadimplencia': ('a.xlsx', fin), 'inadimplencia_adicional': ('b.xlsx', _lojas()),
                          'cadastro': ('c.pdf', _cad(RESIDENCIAL, [ficha('000101', bloco='A'), ficha('VG0104', bloco='VG')])),
                          'cadastro_adicional': ('d.pdf', _cad(LOJAS, [ficha('LJ0001', bloco='LJ')]))})
        assert r.status_code == 200, r.text
        saida = c.get('/api/conversoes/' + r.json()['id'] + '/excel')
        linhas = _linhas(BytesIO(saida.content))
        assert sorted(l['COMPLEMENTO'] for l in linhas) == ['BLA-UNI0101', 'BLLJ-UNI0001', 'BLVG-UNI0104']
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': PERFIL},
                   files={'inadimplencia': ('a.xlsx', fin), 'inadimplencia_adicional': ('b.xlsx', fin)})
        assert r.status_code == 422 and r.json()['detail'] == 'FONTE_COMPOSTA_DUPLICADA'
    assert not list(tmp_path.iterdir())
