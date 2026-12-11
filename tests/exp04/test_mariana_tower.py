"""Condomínio Mariana Tower (Graiche; inadimplência BBZ 1718 e cadastro do portal Webmínio):
identidade, prazo 30 da régua, códigos do template (bloco 0 com "BLO00", ESTAC e vagas VG).
Somente dados fabricados."""
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import FormatoTipoUnidade
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade
from tests.exp04.test_webminio_cadastro import cadastro_portal

PERFIL = 'mariana_tower'
REF = date(2026, 12, 8)
COTA = [('COND. NOVEMBRO/2026', '100.00'), ('FUNDO DE RESERVA', '10.00')]


def _fin(unidades, **kw):
    p = PERFIS[PERFIL]
    return planilha(unidades, codigo=kw.get('codigo', p['codigo_origem_documentado']), nome=kw.get('nome', p['aliases'][0]))


def _perfil_saida():
    import json
    from conversor.export.identifiers import PerfilIdentificadores
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_graiche',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_graiche_prazo_30_da_regua_e_status_aprovados():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_graiche')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1718', 30, 136)
    assert (p['politica_cobranca_status'], p['integracao_status']) == ('CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')
    assert p['cadastro_portal_webminio'] is True


def test_reconhece_inadimplencia_pelo_codigo_e_nome_e_portal_pelo_titulo():
    perfil, codigo, leitor = reconhecer(_fin([unidade('000011', bloco='0', recibos=[recibo('90000001')])]))
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1718', 'bbz_inadimplencia_xlsx_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin([unidade('000011', bloco='0', recibos=[recibo('90000001')])], codigo='1991'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'
    portal = cadastro_portal(titulo='MARIANA TOWER')
    assert reconhecer(portal, cadastro=True)[0]['id'] == PERFIL


@pytest.mark.parametrize('bloco,numero,esperado', [
    ('0', '000011', ('BLO00-UNI0011-CONDOMÍNIO MARIANA TOWER', 'BLO00-UNI0011')),
    ('0', '000159', ('BLO00-UNI0159-CONDOMÍNIO MARIANA TOWER', 'BLO00-UNI0159')),
    ('0', 'ESTAC', ('BLO00-UNIESTAC-CONDOMÍNIO MARIANA TOWER', 'BLO00-UNIESTAC')),
    ('VG', '1SS34G', ('BLOVG-UNI1SS34G-CONDOMÍNIO MARIANA TOWER', 'BLOVG-UNI1SS34G')),
    ('VG', '2SS29M', ('BLOVG-UNI2SS29M-CONDOMÍNIO MARIANA TOWER', 'BLOVG-UNI2SS29M')),
    ('VG', '2SS22P', ('BLOVG-UNI2SS22P-CONDOMÍNIO MARIANA TOWER', 'BLOVG-UNI2SS22P'))])
def test_codigos_do_template(bloco, numero, esperado):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_graiche') == esperado


@pytest.mark.parametrize('bloco,numero', [('0', 'HEAVEN'), ('0', '99LOJA'), ('0', 'estac'), ('0', '0012345'),
                                          ('VG', '1SS34X'), ('VG', '1SS4G'), ('VG', 'ESTAC'), ('A', '000011')])
def test_unidade_fora_do_formato_documentado_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_graiche')


@pytest.mark.parametrize('kw', [{'tipo': 'literal', 'padrao_literal': 'VG[0-9]{4}', 'literais_adicionais': ('ESTAC',)},
                                {'tipo': 'numerica', 'literais_adicionais': ('estac',)},
                                {'tipo': 'numerica', 'literais_adicionais': ('0001',)},
                                {'tipo': 'numerica', 'literais_adicionais': ('ESTAC', 'ESTAC')}])
def test_literais_adicionais_exigem_numerica_e_textos_explicitos(kw):
    with pytest.raises(ValueError, match='LITERAIS_ADICIONAIS_INVALIDOS'):
        FormatoTipoUnidade(bloco_original='X', bloco_cedente='X', bloco_complemento='X', **kw)


def test_conversao_prazo_estrito_30_competencia_codigos_e_sem_documento(tmp_path):
    r = analisar(_fin([
        unidade('000011', bloco='0', recibos=[recibo('90000001', due=REF - timedelta(days=31), componentes=COTA),
                                              recibo('90000002', due=REF - timedelta(days=30), componentes=COTA)]),
        unidade('1SS34G', bloco='VG', recibos=[recibo('90000003', due=REF - timedelta(days=45),
                                                      componentes=[('SISTEMA DE SPRINKLERS 08/12', '60.15')])])]),
        PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL), processamento_id='ficticio', destino=tmp_path)
    assert r['perfil'] == PERFIL
    wb = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx', data_only=True)
    ws = wb['Dados']; h = [c.value for c in ws[1]]
    linhas = [dict(zip(h, (c.value for c in row))) for row in ws.iter_rows(min_row=2)]
    wb.close()
    # 30 dias exatos não passam (> 30).
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE']) for l in linhas] == [
        ('BLO00-UNI0011-CONDOMÍNIO MARIANA TOWER', 'COTA 11/2026'),
        ('BLOVG-UNI1SS34G-CONDOMÍNIO MARIANA TOWER', f'COTA {REF - timedelta(days=45):%m/%Y}')]
    assert (linhas[0]['NM_CEDENTE_CEDENTE'], linhas[0]['PRODUTO_CEDENTE']) == ('GRAICHE', 'CONDOMÍNIO MARIANA TOWER')
    assert all(not l['CPF'] for l in linhas)
