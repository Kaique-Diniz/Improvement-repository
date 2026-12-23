"""Openhouse Loft Panamby (LELLO, relatório do Vero, códigos legados preservados): somente documentos fictícios."""
from datetime import timedelta
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.vero_xlsx import LeitorVeroXLSX
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import NOME, REF, financeiro, recibo

PID = 'openhouse_loft_panamby'
CID = 'cond_lello_openhouse_loft_panamby'
REF_LELLO = '8977 - EDIFICIO OPENHOUSE LOFT PANAMBY'


def openhouse(grupos=None):
    return financeiro(grupos if grupos is not None else [('ELE202', NOME, [recibo(dias=32)])], referencia=REF_LELLO)


def saida():
    return next(p for p in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if p['condominio_id'] == CID)


def unidade(codigo):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=CID, administradora_id='lello', bloco_original='', unidade_original=codigo,
                   chave_normalizada='k', normalizador_versao='v', origem=o)


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2) if r[29].value]


def test_perfil_lello_prazo_31_linha_70():
    p = PERFIS[PID]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha'], p['referencia_lello']) == (
        'lello_vero', 'lello', 31, 70, REF_LELLO)


def test_reconhecimento_e_unidades_textuais():
    perfil, _, _ = reconhecer(openhouse())
    assert perfil['id'] == PID
    lote = LeitorVeroXLSX().ler(openhouse([('ACT082', NOME, [recibo()]), ('V0029M', NOME + ' DOIS', [recibo(900002)])]),
                                contexto=ContextoLeitura(CID, 'lello', 'x', 'teste', PID))
    assert sorted((u.bloco_original, u.unidade_original, p.nome) for u, p in zip(lote.unidades, lote.pessoas)) == [
        ('', 'ACT082', NOME), ('', 'V0029M', NOME + ' DOIS')]


@pytest.mark.parametrize('codigo', ['ABC082', 'ACT82', 'V0029X', 'ACT0082'])
def test_unidade_fora_da_gramatica_bloqueia(codigo):
    with pytest.raises(ErroLeitura) as erro:
        LeitorVeroXLSX().ler(openhouse([(codigo, NOME, [recibo()])]), contexto=ContextoLeitura(CID, 'lello', 'x', 'teste', PID))
    assert erro.value.codigo == 'VERO_UNIDADE_INVALIDA_OU_DUPLICADA'


@pytest.mark.parametrize('codigo,esperado', [
    ('ACT082', ('BLOACTT-UNID0082-712', 'BL0-UNIACT082')),   # legado do template mais recente
    ('ELE181', ('BLOELEG-UNI0181-712', 'BLOELE-UNI0181')),   # legado inclusive no complemento
    ('ELE202', ('BL0-UNIELE202-712', 'BL0-UNIELE202')),      # padrão
    ('V0029M', ('BL0-UNIV0029M-712', 'BL0-UNIV0029M')),      # nunca vista: padrão
])
def test_codigo_legado_ou_padrao(codigo, esperado):
    assert PerfilIdentificadores.model_validate(saida()).codificar(unidade(codigo), administradora_id='lello') == esperado


def test_excecoes_legadas_com_colisao_ou_fora_do_bloco_tipo_unidade_bloqueiam():
    base = saida()
    dup = dict(base, excecoes_legadas=base['excecoes_legadas'] + [dict(base['excecoes_legadas'][0], unidade_original='ACT999')])
    with pytest.raises(ValueError, match='EXCECOES_LEGADAS'):
        PerfilIdentificadores.model_validate(dup)
    # Código legado igual ao padrão de outra unidade: a outra unidade não é codificada.
    colide = dict(base, excecoes_legadas=[{'bloco_original': '', 'unidade_original': 'ACT082',
                                           'cedente': 'BL0-UNIELE202-712', 'complemento': 'BL0-UNIACT082'}])
    perfil = PerfilIdentificadores.model_validate(colide)
    with pytest.raises(ErroLeitura) as erro:
        perfil.codificar(unidade('ELE202'), administradora_id='lello')
    assert erro.value.codigo == 'COLISAO_COM_CODIGO_LEGADO'


def test_conversao_prazo_31_cota_sem_numero(tmp_path):
    raw = openhouse([('ACT082', NOME, [recibo(900001, dias=40), recibo(900002, dias=32), recibo(900003, dias=31)])])
    r = analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='open_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PID
    assert [(l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE'])
            for l in linhas_xlsx(tmp_path)] == [
        ('BLOACTT-UNID0082-712', 'BL0-UNIACT082', f'COTA {REF - timedelta(days=40):%m/%Y}', 'LELLO', 'OPENHOUSE LOFT PANAMBY'),
        ('BLOACTT-UNID0082-712', 'BL0-UNIACT082', f'COTA {REF - timedelta(days=32):%m/%Y}', 'LELLO', 'OPENHOUSE LOFT PANAMBY')]


@pytest.mark.parametrize('condominio', ['auto', PID])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.xlsx', openhouse())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
