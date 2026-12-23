"""Condomínio Spazio Dell'Acqua (Manager; relatórios BBZ 2304): identidade, prazo 60 da régua,
códigos do template e política BBZ 1.6.0 ("TX CONDOMINIO MÊS/AAAA"). Fixtures sintéticas."""
from datetime import date, timedelta
import json

import pytest
from openpyxl import load_workbook

from conversor.application.debt_descriptions import POLITICAS_BBZ
from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade

PERFIL = 'spazio_dell_acqua'
REF = date(2026, 12, 8)
SUFIXO = "CONDOMINIO SPAZIO DELL'ACQUA"


def _fin(unidades, **kw):
    p = PERFIS[PERFIL]
    return planilha(unidades, codigo=kw.get('codigo', p['codigo_origem_documentado']), nome=kw.get('nome', p['aliases'][0]))


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_manager',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_manager_prazo_60_da_regua_e_status_aprovados():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_manager')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('2304', 60, 147)
    assert (p['politica_cobranca_status'], p['integracao_status']) == ('CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')
    assert p['politica_descricoes'] == 'descricao_obrigacao_bbz_condominio@1.6.0'


def test_reconhece_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin([unidade('000011', bloco='LUG', recibos=[recibo('90000001')])]))
    assert (perfil['id'], codigo, leitor) == (PERFIL, '2304', 'bbz_inadimplencia_xlsx_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin([unidade('000011', bloco='LUG', recibos=[recibo('90000001')])], codigo='1718'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('bloco,numero,complemento', [
    ('LUG', '000011', 'BLLUG-UNI0011'), ('ORTA', '000022', 'BLORTA-UNI0022'), ('SAUR', '000104', 'BLSAUR-UNI0104'),
    ('COM', '000024', 'BLCOM-UNI0024'), ('GARD', '000111', 'BLGARD-UNI0111'), ('MAG', '000093', 'BLMAG-UNI0093'),
    ('VIC', '000063', 'BLVIC-UNI0063'), ('9', '000001', 'BL09-UNI0001')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_manager') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('ORT', '000022'), ('8', '000029'), ('LUG', 'V0029G'), ('LUG', '0012345')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_manager')


def test_politica_16_comprova_tx_condominio_sem_ponto_e_mantem_anteriores():
    assert 'descricao_obrigacao_bbz_condominio@1.5.0' in POLITICAS_BBZ
    ids = {r.id for r in POLITICAS_BBZ['descricao_obrigacao_bbz_condominio@1.6.0'].regras}
    assert {'tx_condominio_sem_ponto_documental', 'consumo_medido_spazio', 'energia_area_comum'} <= ids


def test_conversao_prazo_60_competencia_explicita_e_neutra(tmp_path):
    r = analisar(_fin([
        unidade('000011', bloco='LUG', recibos=[
            recibo('90000001', due=date(2026, 3, 5), componentes=[('TX CONDOMINIO FEVEREIRO/2026', '900.00'),
                                                                  ('FUNDO DE RESERVA', '90.00'),
                                                                  ('CONSUMO GAS PISCINA', '10.00')]),
            recibo('90000002', due=REF - timedelta(days=60), componentes=[('TX CONDOMINIO OUTUBRO/2026', '900.00')])]),
        unidade('000001', bloco='9', recibos=[recibo('90000003', due=date(2026, 9, 8),
                                                     componentes=[('TAXA CONDOMINIAL MENSAL', '250.00')])])]),
        PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL), processamento_id='ficticio', destino=tmp_path)
    assert r['perfil'] == PERFIL
    wb = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx', data_only=True)
    ws = wb['Dados']; h = [c.value for c in ws[1]]
    linhas = [dict(zip(h, (c.value for c in row))) for row in ws.iter_rows(min_row=2)]
    wb.close()
    # 60 dias exatos não passam (> 60); competência explícita prevalece sobre o vencimento (março).
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE']) for l in linhas] == [
        (f'BLLUG-UNI0011-{SUFIXO}', 'COTA 02/2026'), (f'BL09-UNI0001-{SUFIXO}', 'COTA 09/2026')]
    assert (linhas[0]['NM_CEDENTE_CEDENTE'], linhas[0]['PRODUTO_CEDENTE']) == ('MANAGER', SUFIXO)
