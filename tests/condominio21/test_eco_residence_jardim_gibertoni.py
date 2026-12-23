"""Eco Residence Jardim Gibertoni (DOMO, Condomínio21): carta da DOMO e cadastro por unidade, somente fictícios."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.condominio21_pdf import LeitorCondominio21PDF
from conversor.readers.condominio21_unidades import LeitorUnidadesProprietariosC21
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.demo import pdf
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures_domo import CPF_PROP, NOME_ECO, NOME_SABIA, SACADO_SM, cadastro, componente, financeiro, unidade_cadastro

PERFIL = 'eco_residence_jardim_gibertoni'
BASE = date(2026, 8, 18)


def ctx():
    return ContextoLeitura('cond_domo_eco_residence_jardim_gibertoni', 'adm_domo', 'x', 'teste', PERFIL)


def cota(mes, venc):
    return [componente(natureza='Despesas Ordinárias', mes=mes, venc=venc, valor='420.00'),
            componente(natureza='Fundo de Reserva', mes=mes, venc=venc, valor='42.00')]


def pintura(mes, venc):
    return [componente(natureza='Fundo Financeiro - Pintura Externa', mes=mes, venc=venc, valor='150.00')]


def cenario():
    return financeiro([('101', [(SACADO_SM, cota('06/2026', '15/06/2026') + pintura('06/2026', '25/06/2026')
                                 + cota('07/2026', '07/07/2026') + cota('07/2026', '08/07/2026'))]),
                       ('1204', [(SACADO_SM, pintura('05/2026', '25/05/2026'))])], nome=NOME_ECO, base=BASE)


def linhas(tmp):
    w = load_workbook(next(tmp.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_domo_prazo_41_linha_636():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['administradora_impressa'], p['aliases'], p['dias'],
            p['origem_regua']['linha'], p['exclusoes']) == (
        'condominio21', 'adm_domo', 'DOMO GESTÃO DE CONDOMÍNIOS', [NOME_ECO], 41, 636, [])


def test_reconhece_pelo_condominio_impresso():
    assert reconhecer(cenario())[1:] == (PERFIL, LeitorCondominio21PDF.formato_id)
    assert reconhecer(cadastro(nome=NOME_ECO), cadastro=True)[1:] == (PERFIL, LeitorUnidadesProprietariosC21.formato_id)
    # Mesma carta com outro condomínio impresso: outro perfil, nunca este.
    assert reconhecer(financeiro([('214', [(SACADO_SM, cota('06/2026', '20/06/2026'))])]))[1] == 'lotes_recanto_do_sabia'


def test_documento_de_outro_condominio_nao_e_lido_neste_contexto():
    with pytest.raises(ErroLeitura):
        LeitorCondominio21PDF().ler(financeiro([('101', [(SACADO_SM, cota('06/2026', '20/06/2026'))])], nome=NOME_SABIA),
                                    contexto=ctx())
    with pytest.raises(ErroLeitura):
        LeitorUnidadesProprietariosC21().ler(cadastro(nome=NOME_SABIA), contexto=ctx())


def test_pdf_sem_camada_de_texto_e_recusado():
    # "Microsoft: Print To PDF" com glifos desenhados: nenhum texto extraível, nenhuma reconstrução.
    vazio = pdf([[]])
    with pytest.raises(ErroLeitura) as e:
        reconhecer(vazio)
    assert e.value.codigo in ('PDF_NAO_EXTRAIVEL_COM_SEGURANCA', 'FORMATO_DESCONHECIDO')


def test_conversao_prazo_41_cota_numerada_por_unidade(tmp_path):
    r = analisar(cenario(), PedidoDiagnostico(data_ref=BASE, modo='A'), processamento_id='eco_ficticio', destino=tmp_path,
                 cadastro=cadastro([unidade_cadastro('101'), unidade_cadastro('1204')], nome=NOME_ECO),
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 07/07 tem 42 dias em 18/08 (> 41) e entra; 08/07 tem 41 e fica fora. Pintura Externa também vira COTA.
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE']) for l in dividas] == [
        ('BL00-UNI0101-ECO RESIDENCE JARDIM GIBERTONI', 'COTA 06/2026 - 1'),
        ('BL00-UNI0101-ECO RESIDENCE JARDIM GIBERTONI', 'COTA 06/2026 - 2'),
        ('BL00-UNI0101-ECO RESIDENCE JARDIM GIBERTONI', 'COTA 07/2026 - 3'),
        ('BL00-UNI1204-ECO RESIDENCE JARDIM GIBERTONI', 'COTA 05/2026 - 1')]
    assert {(l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE'], l['COMPLEMENTO'][:8], l['CPF']) for l in dividas} == {
        ('DOMO', 'ECO RESIDENCE JARDIM GIBERTONI', 'BL00-UNI', CPF_PROP.replace('.', '').replace('-', ''))}


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_e_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', cenario()), 'cadastro': ('c.pdf', cadastro(nome=NOME_ECO))})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'conversao_diagnostica_A', '2026-08-18', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 21/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
