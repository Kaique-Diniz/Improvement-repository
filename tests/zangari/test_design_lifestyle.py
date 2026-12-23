"""Design Lifestyle (CONAC, Relação Analítica de Pendentes 0393): prazo 60, BL00-UNI####, COTA/MULTA MM/AAAA sem " - N".
Somente documentos fictícios."""
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.domain.natureza_multa import natureza_cota_ou_multa
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from tests.zangari import fixtures
from .fixtures import CPF, EMITIDO, recibo, unidade

PERFIL = 'design_lifestyle'
COTA = (('1', 'CONDOMINIO', '400.00'), ('2', 'FUNDO DE RESERVA', '40.00'))
MULTAS = (('7', 'MULTA INFRACAO 03/04', '150.00'), ('8', 'MULTA POR INFRAÇÃO', '150.00'))


@pytest.fixture
def relatorio(monkeypatch):
    monkeypatch.setattr(fixtures, 'CONDOMINIO', 'Condomínio: 0393 - Design Lifestyle')
    return fixtures.relatorio


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_conac',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2) if r[29].value]


def test_perfil_zangari_conac_prazo_60_linha_119():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['codigo_administrativo'], p['dias'], p['origem_regua']['linha']) == (
        'zangari_pdf', 'adm_conac', '393', 60, 119)
    assert p['exclusoes'] == []
    assert _perfil_saida().sufixo_parcela_vencimento is False


def test_reconhecimento_pelo_codigo_e_nome_impressos(relatorio):
    perfil, codigo, leitor = reconhecer(relatorio([unidade('301', bloco='0')]))
    assert (perfil['id'], codigo, leitor) == (PERFIL, '0393', 'zangari_pendentes_pdf_v1')


def test_relatorio_nao_e_aceito_como_cadastro(relatorio):
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(relatorio([unidade('301', bloco='0')]), cadastro=True)
    assert erro.value.codigo == 'ZGR_RELATORIO_DE_PENDENTES_NAO_E_CADASTRO'


@pytest.mark.parametrize('numero,complemento', [('301', 'BL00-UNI0301'), ('904', 'BL00-UNI0904'), ('1201', 'BL00-UNI1201')])
def test_codigos_do_template(numero, complemento):
    assert _perfil_saida().codificar(_unidade('0', numero), administradora_id='adm_conac') == (
        f'{complemento}-DESIGN LIFESTYLE', complemento)


@pytest.mark.parametrize('bloco,numero', [('0', 'Loja'), ('1', '301'), ('00', '301'), ('0', '12345')])
def test_unidade_sem_formato_documentado_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_conac')


def test_sufixo_de_parcela_desligado_so_nos_rotulos_por_vencimento():
    base = json.loads(json.dumps([x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
                                  if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']][0]))
    with pytest.raises(ValueError):
        PerfilIdentificadores.model_validate(dict(base, rotulo_divida='natureza_bbz_ou_vencimento'))
    assert PerfilIdentificadores.model_validate(dict(base, rotulo_divida='vencimento_apresentacao'))


@pytest.mark.parametrize('descricoes,natureza', [(['MULTA INFRACAO 03/04'], 'MULTA'), (['Multa danos prédio', 'MULTA DESRESPEITO'], 'MULTA'),
                                                 (['CONDOMINIO', 'MULTA INFRACAO'], 'COTA'), (['COTA CONDOMINIAL'], 'COTA')])
def test_natureza_cota_ou_multa(descricoes, natureza):
    assert natureza_cota_ou_multa(descricoes) == natureza


def test_conversao_prazo_60_cota_e_multa_sem_sufixo(tmp_path, relatorio):
    multas = (('7', 'Multa Obras Irregulares 1/2', '150.00'),)
    cota = (('1', 'Cota Condominial', '400.00'), ('2', 'Fundo de Reserva 08/2026', '40.00'))
    raw = relatorio([unidade('301', [recibo('1000001', dias=90, itens=multas), recibo('1000002', dias=61, itens=cota),
                                     recibo('1000003', dias=60, itens=cota)], bloco='0', contatos=())])
    r = analisar(raw, PedidoDiagnostico(data_ref=EMITIDO, modo='A'), processamento_id='design_ficticio',
                 destino=tmp_path, cadastro=None, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    venc = lambda d: EMITIDO.fromordinal(EMITIDO.toordinal() - d)
    dividas = linhas_xlsx(tmp_path)
    # 60 dias exatos não passam (> 60); sem " - N", como nos templates; NU_PARCELA continua numerada.
    assert [l['NM_DIVIDA_CEDENTE'] for l in dividas] == [f'MULTA {venc(90):%m/%Y}', f'COTA {venc(61):%m/%Y}']
    assert [l['NU_PARCELA'] for l in dividas] in ([1, 2], ['1', '2'])
    l = dividas[0]
    assert (l['CEDENTE'], l['COMPLEMENTO'], l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) == (
        'BL00-UNI0301-DESIGN LIFESTYLE', 'BL00-UNI0301', 'CONAC IMOVEIS', 'CONDOMINIO DO EDIFICIO DESIGN LIFESTYLE')
    assert (l['NOME'], l['CPF']) == ('PESSOA FICTICIA DEVEDORA', CPF)


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, condominio, relatorio):
    raw = relatorio([unidade('301', [recibo('1000001', dias=61, itens=COTA)], bloco='0', contatos=())])
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': EMITIDO.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('p.pdf', raw)})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'NAO_EXECUTADA')
