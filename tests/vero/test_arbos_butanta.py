"""Arbos Butantã (LELLO_2, mesmo relatório do Vero): somente documentos fictícios."""
from datetime import date, timedelta
from decimal import Decimal
import json

import pytest
from openpyxl import load_workbook

from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.vero_xlsx import LeitorVeroXLSX
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from .fixtures import NOME, REF, financeiro, recibo

PID = 'arbos_butanta'
REF_ARBOS = '10326 - ARBOS BUTANTA'


def arbos(grupos=None, **kw):
    return financeiro(grupos if grupos is not None else [('000032', NOME, [recibo()])], referencia=REF_ARBOS, **kw)


def ler(raw):
    return LeitorVeroXLSX().ler(raw, contexto=ContextoLeitura('cond_lello_arbos_butanta', 'lello_2', 'x', 'teste', PID))


def executar(tmp_path, raw, condominio='auto', ref=REF):
    return analisar(raw, PedidoDiagnostico(data_ref=ref, modo='A', condominio=condominio), processamento_id='arbos_ficticio',
                    destino=tmp_path, historico=(), estado_historico='nao_disponivel')


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_unidade_de_seis_digitos_preservada_como_texto_sem_bloco():
    lote = ler(arbos([('000032', NOME, [recibo()]), ('000143', NOME + ' DOIS', [recibo(900002)])]))
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('', '000032'), ('', '000143')]
    assert lote.boletos[0].composicao.total_original == Decimal('100.10')


@pytest.mark.parametrize('unidade', ['A00004', '00032', '0000032', '00003A'])
def test_unidade_fora_da_gramatica_do_arbos_bloqueia(unidade):
    with pytest.raises(ErroLeitura) as erro:
        ler(arbos([(unidade, NOME, [recibo()])]))
    assert erro.value.codigo == 'VERO_UNIDADE_INVALIDA_OU_DUPLICADA'


def test_configuracoes_nao_se_misturam_entre_condominios():
    with pytest.raises(ErroLeitura) as erro:
        ler(financeiro([('000032', NOME, [recibo()])]))  # referência do Vero
    assert erro.value.codigo == 'VERO_IDENTIDADE_DIVERGENTE'


def test_reconhecimento_pela_referencia_impressa():
    perfil, _, leitor = reconhecer(arbos())
    assert perfil['id'] == PID and leitor == 'vero_inadimplencia_xlsx_v1'
    assert perfil['identificacao_diagnostica'] == 'referencia_impressa_no_documento'
    assert perfil['dias'] == 60 and perfil['origem_regua']['linha'] == 280
    with pytest.raises(ErroLeitura):
        reconhecer(arbos(), perfil_informado='vero_encanto')
    perfil, _, _ = reconhecer(arbos(), perfil_informado=PID)
    assert perfil['id'] == PID


def test_vero_continua_exigindo_confirmacao_ou_hash():
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(financeiro())
    assert erro.value.codigo == 'VERO_IDENTIDADE_PROVAVEL_CONFIRME_PERFIL'


def test_bloco_literal_so_para_unidade_sem_bloco():
    base = next(p for p in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
                if p['condominio_id'] == 'cond_lello_arbos_butanta')
    PerfilIdentificadores.model_validate(base)
    for ruim in ({'bloco_literal_sem_bloco': '0 0'}, {'codificador': 'bloco_unidade_sufixo', 'torres': {'A': '1'}}):
        with pytest.raises(ValueError):
            PerfilIdentificadores.model_validate(dict(base, **ruim))


def test_conversao_prazo_60_codigos_do_template(tmp_path):
    raw = arbos([('000032', NOME, [recibo(900001, dias=61), recibo(900002, dias=60)]),
                 ('010032', NOME + ' LARGO', [recibo(900003, dias=90)])])
    resultado = executar(tmp_path, raw)
    assert resultado['perfil'] == PID
    linhas = linhas_xlsx(tmp_path)
    venc = REF - timedelta(days=61)
    assert [(r['COMPLEMENTO'], r['NM_DIVIDA_CEDENTE'], r['NU_PARCELA']) for r in linhas if r['COMPLEMENTO'] == 'BL00-UNI0032'] == [
        ('BL00-UNI0032', f'COTA {venc:%m/%Y} - 1', 1)]
    r = next(r for r in linhas if r['COMPLEMENTO'] == 'BL00-UNI0032')
    assert r['CEDENTE'] == r['NM_CONTRATO_CEDENTE'] == 'BL00-UNI0032-CONDOMINIO EDIFICIO ARBOS BUTANTA'
    assert r['NM_CEDENTE_CEDENTE'] == 'LELLO_2' and r['PRODUTO_CEDENTE'] == 'CONDOMINIO EDIFICIO ARBOS BUTANTA'
    # "010032" excede a largura documentada (4): identificador provisório, nunca BL00-UNI10032.
    assert not any('UNI10032' in str(r['COMPLEMENTO']) for r in linhas)
    estados = {u['unidade_original']: u['estado'] for u in resultado['codificacao_template']['unidades'].values()}
    assert estados == {'000032': 'codificado_para_teste', '010032': 'provisorio'}


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
