"""Shopping Maria Paula (CONDOFY): unidades "Loja N"/"Sala N" e CRM Sila com nome fantasia, só fictícios."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.application.condofy import associar
from conversor.readers.condofy_devedores_pdf import LeitorCondofyDevedoresPDF
from conversor.readers.condofy_sila_pessoas_pdf import LeitorPessoasSilaCondofy
from conversor.readers.text_support import ContextoLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar
from tests.web.test_classic_local import ORIGIN, boot
from . import fixtures_horizons as fh
from .fixtures import NORMAIS, cota, relatorio

PERFIL = 'shopping_maria_paula'
BASE_MP = date(2026, 10, 15)
CNPJ_MP = '05241769000115'
CPF_DONO = '529.982.247-25'
CPF_INQUILINO = '111.444.777-35'


def ctx():
    return ContextoLeitura('cond_condofy_shopping_maria_paula', 'condofy', 'x', 'teste', PERFIL)


def cenario():
    return relatorio([(NORMAIS, [('Loja 3', 'PESSOA FICTICIA LOJISTA', [cota('Normal', '10-06-2026'), cota('Normal', '10-10-2026')]),
                                 ('Sala 2', 'PESSOA FICTICIA SALA', [cota('Normal', '10-07-2026')])])],
                     nome='Shopping Maria Paula', cnpj=CNPJ_MP)


def cadastro(monkeypatch):
    # Mesmo leiaute de tela do CRM Sila (fixtures do Horizons), com código PAULA e unidades textuais.
    monkeypatch.setattr(fh, 'CODIGO', 'PAULA')
    pessoas = [fh.pessoa('FANTASIA FICTICIA (L 3)', 'Loja', documento=CPF_DONO, tipo='Proprietário e Usuário'),
               fh.pessoa('INQUILINO FICTICIO', 'Sala', documento=CPF_INQUILINO, tipo='Usuário'),
               fh.pessoa('OUTRO FICTICIO', 'Quiosque', documento=CPF_INQUILINO, tipo='Proprietário')]
    conteudo = fh.sila_parte(pessoas, inicio=1, total=3, pagina=1, paginas=1, nome_cond='Shopping Maria Paula')
    return conteudo


def _unidades_textuais(monkeypatch):
    # "Loja" + "3" e "Sala" + "2" como no CRM (prefixo e número em pedaços), "Quiosque" sozinho.
    original = fh._registro

    def registro(p, y0, k):
        itens = original(p, y0, k)
        if p['numero'] in ('Loja', 'Sala'):
            itens.append((k * 418.0, y0 - 3.3, {'Loja': '3', 'Sala': '2'}[p['numero']]))
        return itens
    monkeypatch.setattr(fh, '_registro', registro)


def linhas(tmp):
    w = load_workbook(next(tmp.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_prazo_60_linha_339():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['dias'], p['origem_regua']['linha'], p['sila_codigo'], p['politica_cadastro_condofy']) == (
        'condofy_pdf', 60, 339, 'PAULA', 'proprietario_da_unidade')


def test_sila_com_loja_sala_e_quiosque(monkeypatch):
    _unidades_textuais(monkeypatch)
    cad = LeitorPessoasSilaCondofy('PAULA').ler(cadastro(monkeypatch), contexto=ctx())
    assert [(r.unidade, r.original['tipo']) for r in cad.registros] == [
        ('Loja 3', 'Proprietário e Usuário'), ('Sala 2', 'Usuário'), ('Quiosque', 'Proprietário')]


def test_so_proprietario_fornece_documento(monkeypatch):
    _unidades_textuais(monkeypatch)
    lote = LeitorCondofyDevedoresPDF().ler(cenario(), contexto=ctx())
    cad = LeitorPessoasSilaCondofy('PAULA').ler(cadastro(monkeypatch), contexto=ctx())
    lote, pessoas, resumo, _ = associar(lote, cad, politica='proprietario_da_unidade')
    por_unidade = {u.unidade_original: next(p for p in lote.pessoas if p.unidade_id == u.id) for u in lote.unidades}
    assert por_unidade['Loja 3'].documento.valor == '52998224725'
    assert por_unidade['Loja 3'].nome == 'PESSOA FICTICIA LOJISTA'
    assert por_unidade['Sala 2'].documento is None
    assert [r.codigo for r in lote.ressalvas].count('CONDOFY_CADASTRO_SEM_PROPRIETARIO') == 1


def test_conversao_loja_e_sala(tmp_path, monkeypatch):
    _unidades_textuais(monkeypatch)
    r = analisar(cenario(), PedidoDiagnostico(data_ref=BASE_MP, modo='A'), processamento_id='mpaula_ficticio',
                 destino=tmp_path, cadastro=cadastro(monkeypatch), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 15/10, > 60 dias: 10-06 (127) e 10-07 (97) entram; 10-10 fica fora.
    assert sorted((l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['CPF'] or '') for l in dividas) == [
        ('BL-UNILJ03-989', 'BL-UNILJ03', 'COTA 06/2026', '52998224725'),
        ('BL-UNISL02-989', 'BL-UNISL02', 'COTA 07/2026', '')]


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, monkeypatch, condominio):
    _unidades_textuais(monkeypatch)
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE_MP.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', cenario()), 'cadastro': ('c.pdf', cadastro(monkeypatch))})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_numericos_no_mesmo_bloco_exigem_prefixos_exclusivos():
    import json
    from pathlib import Path
    from pydantic import ValidationError
    from conversor.export.identifiers import PerfilIdentificadores
    saida = next(s for s in json.loads(Path('src/conversor/web/perfis_saida.json').read_text(encoding='utf-8'))
                 if s['id'] == 'condofy_shopping_maria_paula_template_diagnostico')
    PerfilIdentificadores.model_validate(saida)
    for mudar in ({'prefixo_original': None}, {'prefixo_cedente': 'UNILJ', 'prefixo_complemento': 'UNILJ'}):
        ruim = dict(saida, formatos_unidade=[saida['formatos_unidade'][0], {**saida['formatos_unidade'][1], **mudar}])
        with pytest.raises(ValidationError):
            PerfilIdentificadores.model_validate(ruim)


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
