"""Condomínio de Lotes Recanto do Sabiá (DOMO, Condomínio21): carta da DOMO e cadastro por lote, somente fictícios."""
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.condominio21_pdf import LeitorCondominio21PDF
from conversor.readers.condominio21_unidades import LeitorUnidadesProprietariosC21
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from . import fixtures_logo
from .fixtures_domo import BASE_SABIA, CPF_LOC, CPF_PROP, SACADO_SM, cadastro, componente, financeiro, pessoa, unidade_cadastro

PERFIL = 'lotes_recanto_do_sabia'


def ctx():
    return ContextoLeitura('cond_domo_lotes_recanto_do_sabia', 'adm_domo', 'x', 'teste', PERFIL)


def cota(mes, venc, rocada=False):
    return ([componente(natureza='Taxa de Condomínio', mes=mes, venc=venc, valor='180.00'),
             componente(natureza='Fundo de Reserva', mes=mes, venc=venc, valor='18.00')]
            + ([componente(natureza='Roçada Lote', mes=mes, venc=venc, valor='45.00')] if rocada else []))


def cenario():
    return financeiro([('214', [(SACADO_SM, cota('08/2026', '20/08/2026') + cota('09/2026', '20/09/2026', rocada=True)
                                 + cota('09/2026', '21/09/2026') + cota('10/2026', '20/10/2026'))]),
                       ('37', [(SACADO_SM, cota('07/2026', '20/07/2026'))])])


def linhas(tmp):
    w = load_workbook(next(tmp.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_domo_prazo_31_linha_669():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['administradora_impressa'], p['aliases'], p['dias'],
            p['origem_regua']['linha'], p['exclusoes']) == (
        'condominio21', 'adm_domo', 'DOMO GESTÃO DE CONDOMÍNIOS', ['CONDOMÍNIO DE LOTES RECANTO DO SABIÁ'], 31, 669, [])


def test_reconhece_carta_domo_e_cadastro_por_lote():
    assert reconhecer(cenario())[1:] == (PERFIL, LeitorCondominio21PDF.formato_id)
    assert reconhecer(cadastro(), cadastro=True)[1:] == (PERFIL, LeitorUnidadesProprietariosC21.formato_id)


def test_carta_domo_lote_sem_bloco_e_data_base():
    lote = LeitorCondominio21PDF().ler(cenario(), contexto=ctx())
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('', '214'), ('', '37')]
    fechamento = json.loads(next(r for r in lote.ressalvas if r.codigo == 'C21_FECHAMENTO_RECONCILIADO').valores_originais[0])
    assert (fechamento['data_base'], fechamento['paginacao']) == ('2026-10-23', 'carta_domo')


@pytest.mark.parametrize('lote', ['214 A', 'L-214', '12345', '01-0214'])
def test_lote_fora_da_gramatica_e_rejeitado(lote):
    with pytest.raises(ErroLeitura) as e:
        LeitorCondominio21PDF().ler(financeiro([(lote, [(SACADO_SM, cota('07/2026', '20/07/2026'))])]), contexto=ctx())
    assert e.value.codigo == 'C21_UNIDADE_NAO_DOCUMENTADA'


def test_carta_logo_nao_e_lida_como_domo():
    logo = fixtures_logo.financeiro([('01-0101', [(SACADO_SM, cota('07/2026', '20/07/2026'))])])
    with pytest.raises(ErroLeitura):
        LeitorCondominio21PDF().ler(logo, contexto=ctx())


def test_cadastro_por_lote_so_proprietario():
    c = LeitorUnidadesProprietariosC21().ler(cadastro([unidade_cadastro('214'), unidade_cadastro('37')]), contexto=ctx())
    assert [(r.unidade, r.nome, r.documento.valor) for r in c.registros] == [
        ('214', SACADO_SM, '11144477735'), ('37', SACADO_SM, '11144477735')]
    papeis = [json.loads(r.valores_originais[0])['papel'] for r in c.ressalvas if r.codigo == 'C21_UNIDADES_REGISTRO_ORIGINAL']
    assert sorted(papeis) == ['locatario', 'locatario', 'proprietario', 'proprietario']


def test_cadastro_paginacao_unica_conferida():
    def mutar(pi, conteudo):
        return [(x, y, 'Pág: 1/2') if t.startswith('Pág:') else (x, y, t) for x, y, t in conteudo]
    unidades = [unidade_cadastro(str(n)) for n in range(1, 8)]
    with pytest.raises(ErroLeitura) as e:
        LeitorUnidadesProprietariosC21().ler(cadastro(unidades, mutar=mutar), contexto=ctx())
    assert e.value.codigo == 'C21_UNIDADES_PAGINACAO_INCOMPLETA'


def test_cadastro_exige_um_proprietario_por_lote():
    sem_dono = ('214', [pessoa('Locatário:', 'PESSOA FICTICIA LOCATARIA', CPF_LOC)])
    with pytest.raises(ErroLeitura) as e:
        LeitorUnidadesProprietariosC21().ler(cadastro([sem_dono]), contexto=ctx())
    assert e.value.codigo == 'C21_UNIDADES_PAPEIS_INVALIDOS'


def test_cadastro_com_bloco_continua_no_layout_padrao():
    # O cadastro da LOGO (com "Bloco:") não é aceito no contexto da DOMO, e vice-versa.
    with pytest.raises(ErroLeitura):
        LeitorUnidadesProprietariosC21().ler(fixtures_logo.cadastro(), contexto=ctx())
    with pytest.raises(ErroLeitura):
        LeitorUnidadesProprietariosC21().ler(cadastro(), contexto=ContextoLeitura(
            'cond_logo_residencial_solar_dos_mares', 'adm_logo', 'x', 'teste', 'residencial_solar_dos_mares'))


def test_conversao_prazo_31_cota_pelo_mes_ref_e_contato_do_proprietario(tmp_path):
    r = analisar(cenario(), PedidoDiagnostico(data_ref=BASE_SABIA, modo='A'), processamento_id='sabia_ficticio',
                 destino=tmp_path, cadastro=cadastro([unidade_cadastro('214'), unidade_cadastro('37')]),
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 21/09 tem 32 dias em 23/10 (> 31) e entra; 20/10 fica fora. Dois boletos de 09/2026: ambos COTA.
    assert [(l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE']) for l in dividas] == [
        ('BL00-UNI0214-LOTES RECANTO DO SABIA', 'BL00-UNI0214', 'COTA 08/2026 - 1'),
        ('BL00-UNI0214-LOTES RECANTO DO SABIA', 'BL00-UNI0214', 'COTA 09/2026 - 2'),
        ('BL00-UNI0214-LOTES RECANTO DO SABIA', 'BL00-UNI0214', 'COTA 09/2026 - 3'),
        ('BL00-UNI0037-LOTES RECANTO DO SABIA', 'BL00-UNI0037', 'COTA 07/2026 - 1')]
    assert {(l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE'], l['CPF']) for l in dividas} == {
        ('DOMO', 'CONDOMINIO DE LOTES RECANTO DO SABIA', CPF_PROP.replace('.', '').replace('-', ''))}


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_e_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE_SABIA.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', cenario()), 'cadastro': ('c.pdf', cadastro())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'conversao_diagnostica_A', '2026-10-23', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 21/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
