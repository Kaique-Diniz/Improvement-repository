"""Residencial Solar dos Mares (LOGO, Condomínio21): carta da LOGO e cadastro por unidade, somente fictícios."""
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
from .fixtures_logo import (BASE_SM, CPF_LOC, CPF_PROP, SACADO_SM, cadastro, componente, financeiro, pessoa,
                            unidade_cadastro)

PERFIL = 'residencial_solar_dos_mares'


def ctx():
    return ContextoLeitura('cond_logo_residencial_solar_dos_mares', 'adm_logo', 'x', 'teste', PERFIL)


def cota(mes, venc, valor='300.00'):
    return [componente(natureza='TAXA CONDOMINIAL', mes=mes, venc=venc, valor=valor),
            componente(natureza='TAXA FUNDO DE RESERVA', mes=mes, venc=venc, valor='15.00')]


def cenario():
    return financeiro([('01-0101', [(SACADO_SM, cota('07/2026', '05/08/2026')    # Mês Ref difere do vencimento
                                     + [componente(natureza='ACORDOS (02/10)', mes='08/2026', venc='10/08/2026', valor='200.00'),
                                        componente(natureza='TAXA SALÃO DE FESTAS', mes='08/2026', venc='20/08/2026', valor='90.00'),
                                        componente(natureza='TAXA CHURRASQUEIRA', mes='08/2026', venc='25/08/2026', valor='40.00'),
                                        componente(natureza='TAXA SALÃO DE FESTAS', mes='08/2026', venc='25/08/2026', valor='80.00')]
                                     + cota('09/2026', '14/09/2026'))]),
                       ('04-1203', [(SACADO_SM, cota('08/2026', '10/08/2026'))])])


def linhas(tmp):
    w = load_workbook(next(tmp.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_logo_prazo_31_linha_271():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['administradora_impressa'], p['dias'], p['origem_regua']['linha']) == (
        'condominio21', 'adm_logo', 'Logo Gestão Condominial', 31, 271)


def test_reconhece_carta_logo_e_cadastro_por_unidade():
    assert reconhecer(cenario())[0]['id'] == PERFIL
    perfil, pid, formato = reconhecer(cadastro(), cadastro=True)
    assert (pid, formato) == (PERFIL, LeitorUnidadesProprietariosC21.formato_id)


def test_carta_logo_unidade_bloco_e_data_base():
    lote = LeitorCondominio21PDF().ler(cenario(), contexto=ctx())
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('01', '0101'), ('04', '1203')]
    fechamento = json.loads(next(r for r in lote.ressalvas if r.codigo == 'C21_FECHAMENTO_RECONCILIADO').valores_originais[0])
    assert (fechamento['data_base'], fechamento['paginacao']) == ('2026-10-15', 'carta_logo')


def test_cadastro_so_proprietario_e_locatario_na_auditoria():
    c = LeitorUnidadesProprietariosC21().ler(cadastro([unidade_cadastro('01-0101'), unidade_cadastro('04-1203')]),
                                             contexto=ctx())
    assert [(r.unidade, r.nome, r.documento.valor) for r in c.registros] == [
        ('01-0101', SACADO_SM, '11144477735'), ('04-1203', SACADO_SM, '11144477735')]
    papeis = [json.loads(r.valores_originais[0])['papel'] for r in c.ressalvas if r.codigo == 'C21_UNIDADES_REGISTRO_ORIGINAL']
    assert sorted(papeis) == ['locatario', 'locatario', 'proprietario', 'proprietario']
    assert c.condominio_impresso


def test_cadastro_paginacao_por_bloco_conferida():
    def mutar(pi, conteudo):
        return [(x, y, 'Pág: 2/2') if t.startswith('Pág:') else (x, y, t) for x, y, t in conteudo]
    with pytest.raises(ErroLeitura) as e:
        LeitorUnidadesProprietariosC21().ler(cadastro(mutar=mutar), contexto=ctx())
    assert e.value.codigo == 'C21_UNIDADES_PAGINACAO_INCOMPLETA'


def test_cadastro_exige_um_proprietario_por_unidade():
    sem_dono = ('01-0101', [pessoa('Locatário:', 'PESSOA FICTICIA LOCATARIA', CPF_LOC)])
    with pytest.raises(ErroLeitura) as e:
        LeitorUnidadesProprietariosC21().ler(cadastro([sem_dono]), contexto=ctx())
    assert e.value.codigo == 'C21_UNIDADES_PAPEIS_INVALIDOS'


def test_conversao_descricao_pelo_mes_ref_e_contato_do_proprietario(tmp_path):
    r = analisar(cenario(), PedidoDiagnostico(data_ref=BASE_SM, modo='A'), processamento_id='solar_mares_ficticio',
                 destino=tmp_path, cadastro=cadastro([unidade_cadastro('01-0101'), unidade_cadastro('04-1203')]),
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 14/09 tem exatamente 31 dias em 15/10: fica fora (> 31).
    assert sorted((l['CEDENTE'], l['NM_DIVIDA_CEDENTE']) for l in dividas) == [
        ('BL01-UNI0101-1069-1', 'ACORDOS (02/10) (08/2026) - 2'),
        ('BL01-UNI0101-1069-1', 'COTA 07/2026 - 1'),
        ('BL01-UNI0101-1069-1', 'COTA 08/2026 - 4'),            # churrasqueira + salão: composição mista
        ('BL01-UNI0101-1069-1', 'TAXA SALÃO DE FESTAS (08/2026) - 3'),
        ('BL04-UNI1203-1069-1', 'COTA 08/2026 - 1')]
    assert {(l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE'], l['CPF']) for l in dividas} == {
        ('LOGO GESTAO CONDOMINIAL', 'RESIDENCIAL SOLAR DOS MARES', CPF_PROP.replace('.', '').replace('-', ''))}


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_e_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE_SM.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', cenario()), 'cadastro': ('c.pdf', cadastro())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
