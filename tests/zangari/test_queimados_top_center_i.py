"""Queimados Top Center I (CONAC, Relação Analítica de Pendentes 1560 em PDF): unidades impressas com prefixo e
número ("Lj 03", "Sbl 20") declarados no perfil, prazo 30, BL0{bloco}-LJ####/SBL####-QUEIMADOS TOP CENTER I,
COTA MM/AAAA sem " - N". Somente documentos fictícios."""
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.zangari_pdf import LeitorZangariPendentes
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from tests.zangari import fixtures
from .fixtures import EMITIDO, recibo, unidade

PERFIL = 'queimados_top_center_i'
SUFIXO = 'QUEIMADOS TOP CENTER I'
COTA = (('9', 'Cota condominial 08/2026', '400.00'), ('117', 'Fundo de reserva 08/2026', '40.00'))


@pytest.fixture
def relatorio(monkeypatch):
    monkeypatch.setattr(fixtures, 'CONDOMINIO', 'Condominio: 1560 - Queimados Top Center I/II')
    return fixtures.relatorio


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_conac',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def _ler(raw, prefixos=('Lj', 'Sbl')):
    return LeitorZangariPendentes(prefixos).ler(raw, contexto=ContextoLeitura(
        'c', 'adm_conac', LeitorZangariPendentes.formato_id, 'a', '1560'))


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2) if r[29].value]


def test_perfil_zangari_conac_prazo_30_linha_42_prefixos_declarados():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['codigo_administrativo'], p['dias'], p['origem_regua']['linha'],
            p['zangari_prefixos_unidade'], p['exclusoes']) == ('zangari_pdf', 'adm_conac', '1560', 30, 42, ['Lj', 'Sbl'], [])
    assert _perfil_saida().sufixo_parcela_vencimento is False


def test_unidade_com_prefixo_preserva_o_texto_original(relatorio):
    lote = _ler(relatorio([unidade('Lj 03', bloco='2'),
                             unidade('Sbl 20', [recibo('1000002')], bloco='1', nome='OUTRA PESSOA FICTICIA')]))
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('2', 'Lj 03'), ('1', 'Sbl 20')]
    assert [p.nome for p in lote.pessoas] == ['PESSOA FICTICIA DEVEDORA', 'OUTRA PESSOA FICTICIA']


def test_sem_prefixo_declarado_o_numero_vira_parte_do_nome(relatorio):
    # Comportamento anterior preservado para os outros perfis: a unidade é só a primeira palavra.
    lote = _ler(relatorio([unidade('Lj 03', bloco='2')]), prefixos=())
    assert lote.unidades[0].unidade_original == 'Lj' and lote.pessoas[0].nome.startswith('03 ')


def test_prefixo_nao_declarado_nao_e_absorvido(relatorio):
    lote = _ler(relatorio([unidade('Sala 03', bloco='2')]))
    assert lote.unidades[0].unidade_original == 'Sala'


@pytest.mark.parametrize('prefixos', [('lj',), ('Lj', 'Lj'), ('Lj 1',), ('Prefixo',)])
def test_prefixos_invalidos_sao_recusados(prefixos):
    with pytest.raises(ErroLeitura) as erro:
        LeitorZangariPendentes(prefixos)
    assert erro.value.codigo == 'ZGR_PREFIXOS_DE_UNIDADE_INVALIDOS'


def test_reconhecimento_pelo_codigo_e_nome_impressos(relatorio):
    perfil, codigo, leitor = reconhecer(relatorio([unidade('Lj 03', bloco='2')]))
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1560', 'zangari_pendentes_pdf_v1')


@pytest.mark.parametrize('bloco,numero,complemento', [
    ('2', 'Lj 03', 'BL02-LJ0003'), ('1', 'Sbl 20', 'BL01-SBL0020'), ('2', 'Sbl 06', 'BL02-SBL0006'), ('1', 'Lj 21', 'BL01-LJ0021')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_conac') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('3', 'Lj 03'), ('2', 'Sala 03'), ('2', 'Lj'), ('2', 'LJ 03'), ('2', 'Lj 12345')])
def test_unidade_sem_formato_documentado_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_conac')


def test_conversao_prazo_30_marca_a_incluida(tmp_path, relatorio):
    raw = relatorio([unidade('Lj 03', [recibo('1000001', dias=31, itens=COTA, marca='A'), recibo('1000002', dias=30, itens=COTA)],
                             bloco='2'),
                     unidade('Sbl 20', [recibo('1000003', dias=45, itens=COTA)], bloco='1', contatos=())],
                    tipos={'Acordo': (1, sum(v for _, _, v in recibo(itens=COTA)['itens']))})
    r = analisar(raw, PedidoDiagnostico(data_ref=EMITIDO, modo='A'), processamento_id='qtc_ficticio', destino=tmp_path,
                 cadastro=None, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    venc = lambda d: EMITIDO.fromordinal(EMITIDO.toordinal() - d)
    dividas = linhas_xlsx(tmp_path)
    # 31 e 45 dias passam (> 30), 30 não; a marca A fica só na auditoria.
    assert [(l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE']) for l in dividas] == [
        (f'BL02-LJ0003-{SUFIXO}', 'BL02-LJ0003', f'COTA {venc(31):%m/%Y}'),
        (f'BL01-SBL0020-{SUFIXO}', 'BL01-SBL0020', f'COTA {venc(45):%m/%Y}')]
    assert (dividas[0]['NM_CEDENTE_CEDENTE'], dividas[0]['PRODUTO_CEDENTE']) == ('CONAC IMOVEIS', 'CONDOMINIO QUEIMADOS TOP CENTER I')


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, condominio, relatorio):
    raw = relatorio([unidade('Lj 03', [recibo('1000001', dias=31, itens=COTA)], bloco='2', contatos=())])
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': EMITIDO.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('RelPendentes.pdf', raw)})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'conversao_diagnostica_A', '2026-05-05', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 21/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
