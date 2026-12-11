"""Jardins do Brasil Subcondomínio Residencial 06 - Reserva JB (BBZ 1116): identidade, prazo 31,
códigos do template (letra final, bloco 0, loja e vaga sem prefixo de bloco). Fixtures sintéticas."""
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import FormatoTipoUnidade
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade

PERFIL = 'jardins_do_brasil_reserva'
REF = date(2026, 12, 11)
COTA = [('COTA CONDOMINIAL NOV/26', '100.00'), ('FUNDO DE RESERVA', '10.00'), ('MEDIDOR GÁS VEDRANO 3/12', '5.00')]


def _fin(unidades, **kw):
    p = PERFIS[PERFIL]
    return planilha(unidades, codigo=kw.get('codigo', p['codigo_origem_documentado']), nome=kw.get('nome', p['aliases'][0]))


def _linhas(destino):
    wb = load_workbook(destino / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx', data_only=True)
    try:
        ws = wb['Dados']; h = [c.value for c in ws[1]]
        return [dict(zip(h, (c.value for c in row))) for row in ws.iter_rows(min_row=2)]
    finally:
        wb.close()


def _perfil_saida():
    from conversor.web.service import PERFIS_SAIDA_PATH
    import json
    from conversor.export.identifiers import PerfilIdentificadores
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_bbz_com_prazo_31_e_status_aprovados():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and p['familia'] == 'bbz_exp04' and p['administradora_id'] == 'adm_bbz'
    assert (p['codigo_origem_documentado'], p['dias']) == ('1116', 31)
    assert (p['politica_cobranca_status'], p['integracao_status']) == ('CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')
    assert p['politica_descricoes'] == 'descricao_obrigacao_bbz_condominio@1.5.0'


def test_reconhece_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin([unidade('00705B', bloco='A', recibos=[recibo('90000001')])]))
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1116', 'bbz_inadimplencia_xlsx_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin([unidade('00705B', bloco='A', recibos=[recibo('90000001')])], codigo='1146'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('bloco,numero,esperado', [
    ('A', '00705B', ('BLA-UNI0705B-SUBCONDOMINIO RESIDENCIAL 06', 'BLA-UNI0705B')),
    ('B', '01004A', ('BLB-UNI1004A-SUBCONDOMINIO RESIDENCIAL 06', 'BLB-UNI1004A')),
    ('0', '1116', ('BL00-UNI1116-SUBCONDOMINIO RESIDENCIAL 06', 'BL00-UNI1116')),
    ('LJ', 'LJ0003', ('BLLJ-UNILJ0003-SUBCONDOMINIO RESIDENCIAL 06', 'BLLJ-UNILJ0003')),
    ('VG', 'VG0068', ('VG0068-SUBCONDOMINIO RESIDENCIAL 06', 'VG0068'))])
def test_codigos_do_template(bloco, numero, esperado):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz') == esperado


@pytest.mark.parametrize('bloco,numero', [('A', '00705E'), ('A', '00705'), ('A', '0070B5'), ('B', 'LJ0003'),
                                          ('VG', 'VG068'), ('C', '00705B'), ('LJ', 'lj0003')])
def test_unidade_fora_do_formato_documentado_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')


@pytest.mark.parametrize('kw,erro', [
    ({'tipo': 'literal', 'padrao_literal': 'VG[0-9]{4}', 'letras_sufixo': 'A'}, 'LETRAS_SUFIXO_INVALIDAS'),
    ({'tipo': 'numerica', 'letras_sufixo': 'AA'}, 'LETRAS_SUFIXO_INVALIDAS'),
    ({'tipo': 'numerica', 'letras_sufixo': 'a'}, 'LETRAS_SUFIXO_INVALIDAS'),
    ({'tipo': 'numerica', 'sem_prefixo_bloco': True}, 'SEM_PREFIXO_DE_BLOCO_EXIGE_PADRAO_LITERAL')])
def test_formato_novo_exige_configuracao_explicita(kw, erro):
    with pytest.raises(ValueError, match=erro):
        FormatoTipoUnidade(bloco_original='X', bloco_cedente='X', bloco_complemento='X', **kw)


def test_conversao_prazo_estrito_31_competencia_e_codigos(tmp_path):
    r = analisar(_fin([
        unidade('00705B', bloco='A', recibos=[recibo('90000001', due=REF - timedelta(days=32), componentes=COTA),
                                              recibo('90000002', due=REF - timedelta(days=31), componentes=COTA)]),
        unidade('VG0068', bloco='VG', recibos=[recibo('90000003', due=REF - timedelta(days=40),
                                                      componentes=[('UNIFICAÇÃO CONSTRUTORA', '50.00')])])]),
        PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL), processamento_id='ficticio', destino=tmp_path)
    assert r['perfil'] == PERFIL
    linhas = _linhas(tmp_path)
    # 31 dias exatos não passam (> 31).
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE']) for l in linhas] == [
        ('BLA-UNI0705B-SUBCONDOMINIO RESIDENCIAL 06', 'COTA 11/2026'),
        ('VG0068-SUBCONDOMINIO RESIDENCIAL 06', f'COTA {REF - timedelta(days=40):%m/%Y}')]
    assert (linhas[0]['NM_CEDENTE_CEDENTE'], linhas[0]['PRODUTO_CEDENTE']) == (
        'BBZ', 'JARDINS DO BRASIL SUBCONDOMINIO RESIDENCIAL 06')
    assert str(linhas[0]['VL_PARCELA']) in ('115', '115.0', '115.00')
