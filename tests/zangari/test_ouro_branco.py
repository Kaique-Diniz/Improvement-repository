"""Ouro Branco (CONAC, Relação Analítica de Pendentes 1454 exportada em XLSX): variante XLSX do leitor ZANGARI,
prazo 60, unidades 402 e 502 excluídas (outro jurídico pela régua), BL00-UNI####, COTA MM/AAAA sem " - N".
Somente planilhas fictícias."""
from datetime import date, timedelta
from io import BytesIO
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.zangari_xlsx import LeitorZangariPendentesXLSX, eh_relatorio_xlsx, identificar_xlsx
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'ouro_branco'
REF = date(2026, 10, 15)
CPF = '111.444.777-35'
CABECALHO = ['Recibo', None, 'Vencimento', 'Emissão', 'Conta', 'Histórico', None, 'Valor', 'Total recibo', 'Total']


def _d(dias):
    return (REF - timedelta(days=dias)).strftime('%d/%m/%Y')


def recibo(numero, dias, itens, marca='J'):
    """Linhas de um recibo: a primeira com número, marca e datas; o total na última."""
    linhas = []
    for n, (conta, historico, valor) in enumerate(itens):
        primeira = [numero, marca, _d(dias), '12345'] if n == 0 else [None, None, None, None]
        linhas.append(primeira + [conta, historico, None, valor])
    linhas[-1].append(sum(v for _, _, v in itens))
    return linhas


def unidade(numero, recibos, nome='PESSOA FICTICIA DEVEDORA', doc=CPF, contatos=('Celular: (21) 90000-0001',), bloco='0'):
    linhas = [[f'Bloco: {bloco} Unidade: {numero} {nome} CPF: {doc}'], ['Endereço: Rua Ficticia 1 Apto. 101 - Rio']]
    for r in recibos:
        linhas += r
    linhas[-1] = linhas[-1] + [None] * (9 - len(linhas[-1])) + [sum(l[8] for l in linhas if len(l) > 8 and l[8])]
    if contatos:
        linhas += [['Contatos de cobrança do cliente'], list(contatos)]
    return linhas


def planilha(unidades, *, codigo='1454', nome='Ouro Branco', resumo=None, tipos=None, titulo='Relação Analítica de Pendentes'):
    wb = Workbook()
    ws = wb.active
    ws.title = 'Page 1'
    linhas = [[None, None, None, titulo], [None, None, None, 'Período de: 01/01/1900 até 15/10/2026 Posição'], [], [],
              CABECALHO, [f'Condomínio: {codigo} - {nome}']]
    total = 0
    recibos_por_marca = {}
    for u in unidades:
        linhas += u
        for l in u:
            if len(l) > 8 and l[8]:
                total += l[8]
        marcas = {l[1] for l in u if len(l) > 1 and l[1]}
        for m in marcas:
            qtd, valor = recibos_por_marca.get(m, (0, 0))
            soma = sum(x[8] for x in u if len(x) > 8 and x[8] and _marca_do_total(u, x) == m)
            recibos_por_marca[m] = (qtd + 1, valor + soma)
    qtd, valor = resumo or (len(unidades), total)
    linhas += [[f'Quantidade de Unidades inadimplentes do Condomínio: {qtd}', None, None, None, None, None, None,
                'Total:', valor], [],
               [None, None, None, None, None, 'Tipo do processo', 'Qtde de unidades', 'Valor total']]
    nomes = {'J': 'Jurídico', 'A': 'Acordo', 'AE': 'Acordo Extrajudicial'}
    for m, (q, v) in (tipos or recibos_por_marca).items():
        linhas.append([None, None, None, None, None, nomes[m], str(q), v])
    linhas += [['Legenda: (A) - Acordo (AE) - Acordo Extrajudicial (J) - Jurídico'],
               [None, None, None, None, None, None, 'Emitido em 28/10/2026 17:00:00']]
    for l in linhas:
        ws.append(l)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def _marca_do_total(u, linha_total):
    """Marca do recibo cujo total está em ``linha_total`` (última linha com número de recibo antes dela)."""
    marca = None
    for l in u:
        if len(l) > 1 and l[0] and str(l[0]).isdigit():
            marca = l[1]
        if l is linha_total:
            return marca
    return None


COTA = (('1', 'Cota Condominial 08/2026', 400.0), ('10', 'Fundo de Reserva 08/2026', 40.0))


def _relatorio_padrao():
    return planilha([unidade('501', [recibo('1000001', 61, COTA), recibo('1000002', 60, COTA)]),
                     unidade('402', [recibo('1000003', 90, COTA)], contatos=()),
                     unidade('502', [recibo('1000004', 90, COTA, marca='A')], contatos=())])


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_conac',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def _ler(conteudo):
    return LeitorZangariPendentesXLSX().ler(conteudo, contexto=ContextoLeitura(
        'cond_conac_ouro_branco', 'adm_conac', LeitorZangariPendentesXLSX.formato_id, 'a', '1454'))


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2) if r[29].value]


def test_perfil_zangari_conac_prazo_60_linha_617_e_exclusao_outro_juridico():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['codigo_administrativo'], p['dias'], p['origem_regua']['linha']) == (
        'zangari_pdf', 'adm_conac', '1454', 60, 617)
    (exc,) = p['exclusoes']
    assert {(c['bloco'], c['unidade']) for c in exc['condicoes']} == {('0', '402'), ('0', '502')}
    assert _perfil_saida().sufixo_parcela_vencimento is False


def test_variante_xlsx_identificada_pelo_titulo_codigo_e_nome():
    raw = _relatorio_padrao()
    assert eh_relatorio_xlsx(raw) and identificar_xlsx(raw) == ('1454', 'Ouro Branco')
    perfil, codigo, leitor = reconhecer(raw)
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1454', 'zangari_pendentes_xlsx_v1')


def test_leitura_confere_recibos_unidades_resumo_e_contatos():
    lote = _ler(_relatorio_padrao())
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('0', '501'), ('0', '402'), ('0', '502')]
    assert [str(b.composicao.total_original) for b in lote.boletos] == ['440.00'] * 4
    (p501, *_) = lote.pessoas
    assert p501.documento is not None and [(t.ddd, t.numero) for t in p501.contato.telefones] == [('21', '900000001')]
    marcas = {r.valores_originais[0] for r in lote.ressalvas if r.codigo.startswith('ZGR_MARCA_LEGENDA_')}
    assert marcas == {'Jurídico', 'Acordo'}


@pytest.mark.parametrize('mutacao,codigo', [
    ({'resumo': (3, 1.0)}, 'ZGR_RESUMO_GERAL_DIVERGENTE'),
    ({'tipos': {'J': (2, 1320.0)}}, 'ZGR_RESUMO_POR_TIPO_DIVERGENTE'),
    ({'codigo': '1455'}, 'CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')])
def test_resumos_e_identidade_divergentes_bloqueiam(mutacao, codigo):
    raw = planilha([unidade('501', [recibo('1000001', 61, COTA), recibo('1000002', 60, COTA)]),
                    unidade('402', [recibo('1000003', 90, COTA)], contatos=()),
                    unidade('502', [recibo('1000004', 90, COTA, marca='A')], contatos=())], **mutacao)
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(raw)
    assert erro.value.codigo == codigo


def test_total_de_recibo_divergente_bloqueia():
    u = unidade('501', [recibo('1000001', 61, COTA)])
    u[-3][8] = 439.0  # total do recibo
    with pytest.raises(ErroLeitura) as erro:
        _ler(planilha([u], resumo=(1, 440.0), tipos={'J': (1, 440.0)}))
    assert erro.value.codigo in ('ZGR_TOTAL_DO_RECIBO_DIVERGENTE', 'ZGR_TOTAL_DA_UNIDADE_DIVERGENTE')


def test_valor_com_mais_de_duas_casas_bloqueia():
    u = unidade('501', [recibo('1000001', 61, (('1', 'Cota Condominial 08/2026', 400.001),))])
    with pytest.raises(ErroLeitura) as erro:
        _ler(planilha([u]))
    assert erro.value.codigo == 'ZGR_VALOR_COM_MAIS_DE_DUAS_CASAS'


def test_outra_planilha_nao_e_reconhecida_como_zangari():
    assert not eh_relatorio_xlsx(planilha([], titulo='Outro relatório'))
    assert not eh_relatorio_xlsx(b'%PDF-1.4')


@pytest.mark.parametrize('numero,complemento', [('501', 'BL00-UNI0501'), ('1201', 'BL00-UNI1201')])
def test_codigos_do_template(numero, complemento):
    assert _perfil_saida().codificar(_unidade('0', numero), administradora_id='adm_conac') == (
        f'{complemento}-CONDOMINIO DO EDIFICIO OURO BRANCO', complemento)


@pytest.mark.parametrize('bloco,numero', [('1', '501'), ('0', 'LOJA'), ('0', '12345')])
def test_unidade_sem_formato_documentado_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_conac')


def test_conversao_prazo_60_exclui_402_e_502(tmp_path):
    r = analisar(_relatorio_padrao(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='ouro_ficticio',
                 destino=tmp_path, cadastro=None, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = linhas_xlsx(tmp_path)
    # 61 dias passa, 60 não (> 60); 402 e 502 ficam fora pela exclusão (outro jurídico), mesmo com 90 dias.
    venc = REF - timedelta(days=61)
    assert [(l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE']) for l in dividas] == [('BL00-UNI0501', f'COTA {venc:%m/%Y}')]
    l = dividas[0]
    assert (l['CEDENTE'], l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) == (
        'BL00-UNI0501-CONDOMINIO DO EDIFICIO OURO BRANCO', 'CONAC IMOVEIS', 'CONDOMINIO DO EDIFICIO OURO BRANCO')
    assert (l['NOME'], l['CPF']) == ('PESSOA FICTICIA DEVEDORA', '11144477735')


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('RelPendentes.xlsx', _relatorio_padrao())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'conversao_diagnostica_A', '2026-10-15', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 21/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
