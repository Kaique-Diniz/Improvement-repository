"""Vibra Estação Campo Belo (layout OMA, administradora BBZ 2): somente fontes fictícias.

Subcondomínio OMA pelo perfil (nome impresso, bloco 0, código 1425 do cadastro), prazo 30 da régua, códigos
BL00-UNI####-VIBRA ESTACAO CAMPO BELO e descrição COTA MM/AAAA do vencimento sem número, como o template.
"""
import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pydantic import ValidationError

from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import CPF, NOME, REF, cadastro, ficha, financeiro, recibo

PERFIL = 'vibra_estacao_campo_belo'
NOME_INAD = 'VIBRA ESTACAO CAMPO BELO'


def fin(grupos=None, nome=NOME_INAD):
    return financeiro(grupos if grupos is not None else [('0', '000103', NOME, [recibo()])], nome=nome)


def cad(fichas=None, codigo='1425', nome='VIBRA ESTACAO CAMPO BELO'):
    fichas = fichas if fichas is not None else [ficha(bloco='0', numero='000103', nome=NOME, documento=CPF)]
    return cadastro(fichas, total=len(fichas), codigo=codigo, nome=nome)


def _dados_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return p


def linhas(tmp):
    w = load_workbook(tmp / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_oma_bbz2_prazo_30_linha_568():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha']) == ('oma', 'adm_bbz', 30, 568)
    assert p['oma_subcondominio'] == {'nome_impresso': NOME_INAD, 'blocos_inadimplencia': ['0'],
                                      'cadastro': {'codigo': '1425', 'nome': 'vibra estacao campo belo'}}
    s = PerfilIdentificadores.model_validate(_dados_saida())
    assert (s.nome_cedente, s.rotulo_divida, s.sufixo_parcela_vencimento) == ('BBZ2', 'vencimento_apresentacao', False)


def test_reconhece_inadimplencia_e_cadastro_pela_identidade_impressa():
    perfil, _, leitor = reconhecer(fin())
    assert (perfil['id'], perfil['identificacao_diagnostica'], leitor) == (
        PERFIL, 'nome_impresso_no_documento', 'oma_inadimplencia_xlsx_v1')
    perfil, _, leitor = reconhecer(cad(), cadastro=True)
    assert (perfil['id'], perfil['identificacao_diagnostica'], leitor) == (
        PERFIL, 'codigo_e_nome_impressos_no_cadastro', 'oma_cadastro_pdf_v1')
    with pytest.raises(ErroLeitura, match='CONFLITANTE'):
        reconhecer(fin(), perfil_informado='ibirapuera_park_studios')


def test_outro_nome_ou_bloco_nao_e_lido_como_este():
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(fin(nome='VIBRA ESTACAO CAMPO BELO II'))
    assert erro.value.codigo == 'OMA_CONDOMINIO_NAO_CONFIGURADO'
    with pytest.raises(ErroLeitura):
        reconhecer(fin([('01', '000103', NOME, [recibo()])]))


def test_cadastro_de_outro_codigo_nao_e_aceito(tmp_path):
    with pytest.raises(ErroLeitura):
        analisar(fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vcb_outro', destino=tmp_path,
                 cadastro=cad(codigo='1426'), historico=(), estado_historico='nao_disponivel')


def test_conversao_prazo_30_codigos_e_descricao_sem_numero(tmp_path):
    raw = fin([('0', '000103', NOME, [recibo('2000001', 61), recibo('2000002', 31), recibo('2000003', 30)]),
               ('0', '001502', NOME, [recibo('2000004', 45)])])
    cadastro_ = cad([ficha(bloco='0', numero='000103', nome=NOME, documento=CPF),
                     ficha(bloco='0', numero='001502', nome=NOME, documento=CPF)])
    r = analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vcb_ficticio', destino=tmp_path,
                 cadastro=cadastro_, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    venc = lambda d: REF - timedelta(days=d)
    # 30 dias exatos não passam (> 30); o número da dívida fica só em NU_PARCELA.
    assert [(l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['NU_PARCELA']) for l in dividas] == [
        ('BL00-UNI0103-VIBRA ESTACAO CAMPO BELO', 'BL00-UNI0103', f'COTA {venc(61):%m/%Y}', 1),
        ('BL00-UNI0103-VIBRA ESTACAO CAMPO BELO', 'BL00-UNI0103', f'COTA {venc(31):%m/%Y}', 2),
        ('BL00-UNI1502-VIBRA ESTACAO CAMPO BELO', 'BL00-UNI1502', f'COTA {venc(45):%m/%Y}', 1)]
    d = dividas[0]
    assert (d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE'], d['NOME'], d['CPF']) == (
        'BBZ2', 'VIBRA ESTACAO CAMPO BELO', NOME, CPF)


def test_sem_numero_so_vale_para_rotulo_do_vencimento():
    # Competência comprovada também aceita (Edifício Bougainville, 22/12/2026); rótulo BBZ continua incompatível.
    dados = dict(_dados_saida(), rotulo_divida='natureza_bbz_ou_vencimento')
    with pytest.raises(ValidationError, match='SUFIXO_PARCELA_VENCIMENTO_INCOMPATIVEL'):
        PerfilIdentificadores.model_validate(dados)
    # Os demais perfis OMA continuam numerando a descrição.
    ibp = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
           if x['condominio_id'] == PERFIS['ibirapuera_park_studios']['condominio_id']]
    assert PerfilIdentificadores.model_validate(ibp[0]).sufixo_parcela_vencimento is True


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_e_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('r.xlsx', fin()), 'cadastro': ('u.pdf', cad())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-17', 'NAO_EXECUTADA')
