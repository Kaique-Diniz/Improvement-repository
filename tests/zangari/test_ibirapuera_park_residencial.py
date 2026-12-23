"""Ibirapuera Park - Residencial (OMA): Relação Analítica de Pendentes 1991 em PDF protegido, lido só com senha vazia e
EXTRACT explícito porque o perfil declara a exceção. Somente documentos fictícios."""
from io import BytesIO
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader, PdfWriter
from pypdf.constants import UserAccessPermissions

from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.zangari_pdf import LeitorZangariPendentes
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from tests.zangari import fixtures
from .fixtures import CPF, EMITIDO, recibo, unidade

PERFIL = 'ibirapuera_park_residencial'
CTX = ContextoLeitura('cond', 'adm', 'f', 'x', 'p')


def proteger(conteudo, permissoes=None):
    w = PdfWriter(clone_from=PdfReader(BytesIO(conteudo)))
    kw = {} if permissoes is None else {'permissions_flag': permissoes}
    w.encrypt(user_password='', owner_password='dono-ficticio', algorithm='RC4-128', **kw)
    out = BytesIO(); w.write(out); return out.getvalue()


@pytest.fixture
def relatorio(monkeypatch):
    monkeypatch.setattr(fixtures, 'CONDOMINIO', 'Condomínio: 1991 - IBIRAPUERA PARK - RES')
    # 000111: cota de 42 dias (marca J, incluída) e de 11 dias (fora do prazo).
    return lambda: fixtures.relatorio([unidade('000111', [
        recibo('2000001', 42, (('1', 'COTA ORD. OUTUBRO', '900.00'),), marca='J'),
        recibo('2000002', 11, (('1', 'COTA ORD. NOVEMBRO', '900.00'),))])])


def test_perfil_prazo_30_linha_132_e_excecao_declarada():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['codigo_administrativo'], p['zangari_pdf_protegido_sem_senha'],
            p['dias'], p['origem_regua']['linha'], p['exclusoes']) == ('zangari_pdf', 'oma', '1991', True, 30, 132, [])
    (s,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if x['condominio_id'] == p['condominio_id']]
    s = PerfilIdentificadores.model_validate(s)
    assert (s.sufixo_cedente, s.rotulo_divida, s.nome_cedente) == ('IBIRAPUERA PARK - RESIDENCIAL', 'vencimento_apresentacao', 'OMA')


def test_protegido_so_com_a_excecao_do_leitor(relatorio):
    fechado = proteger(relatorio())
    with pytest.raises(ErroLeitura) as e:
        LeitorZangariPendentes().ler(fechado, contexto=CTX)
    assert e.value.codigo == 'ZGR_PDF_NAO_EXTRAIVEL'
    lote = LeitorZangariPendentes(permitir_protegido=True).ler(fechado, contexto=CTX)
    assert len(lote.boletos) == 2


def test_protegido_sem_permissao_de_extracao_falha(relatorio):
    fechado = proteger(relatorio(), UserAccessPermissions.PRINT)
    with pytest.raises(ErroLeitura) as e:
        LeitorZangariPendentes(permitir_protegido=True).ler(fechado, contexto=CTX)
    assert e.value.codigo == 'ZGR_PDF_EXTRACAO_NAO_AUTORIZADA'


def test_protegido_de_perfil_sem_a_excecao_e_recusado(monkeypatch):
    monkeypatch.setattr(fixtures, 'CONDOMINIO', 'Condominio: 1922 - Tricolor')
    fechado = proteger(fixtures.relatorio([unidade('901')]))
    with pytest.raises(ErroLeitura) as e:
        reconhecer(fechado)
    assert e.value.codigo == 'INADIMPLENCIA_PROTEGIDA_NAO_HABILITADA_PARA_O_PERFIL'


def test_conversao_protegida_prazo_30_marca_j_incluida(tmp_path, relatorio):
    fechado = proteger(relatorio())
    assert reconhecer(fechado)[0]['id'] == PERFIL
    r = analisar(fechado, PedidoDiagnostico(data_ref=EMITIDO, modo='A'), processamento_id='ibp_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    venc = EMITIDO.toordinal() - 42
    from datetime import date
    mes = date.fromordinal(venc).strftime('%m/%Y')
    assert [(d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['CPF']) for d in dividas] == [
        ('BL00-UNI0111-IBIRAPUERA PARK - RESIDENCIAL', 'BL00-UNI0111', f'COTA {mes} - 1', CPF)]


def test_http(tmp_path, relatorio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': EMITIDO.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('i.pdf', proteger(relatorio()))})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-23', 'conversao_diagnostica_A', '2026-11-16', 'NAO_EXECUTADA')
    assert set(h['fontes']) == {'inadimplencia', 'template', 'cadastro'}
    assert [a['data'] for a in h['homologacoes_anteriores']] == ['2026-12-22']
    assert any('homologada pelo responsável em 22/12/2026 (sem cadastro) e em 23/12/2026' in r
               for r in PERFIS[PERFIL]['ressalvas'])
