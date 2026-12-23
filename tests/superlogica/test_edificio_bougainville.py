"""Edifício Bougainville (Euro Condomínios): "Relatório de Inadimplentes" do portal da administradora em PDF e
Superlógica W045A em PDF sem Fração, com "n de N" e rodapé impresso. Somente documentos fictícios."""
from datetime import date, timedelta
from decimal import Decimal
import re

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.euro_inadimplencia_pdf import LeitorEuroInadimplenciaPDF, identificar
from conversor.readers.superlogica_pdf import LeitorSuperlogicaW045AEuro, _telefones, leitor
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.demo import pdf
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'edificio_bougainville'
REF = date(2026, 10, 15)
NOME = 'CONDOMINIO EDIFICIO BOUGAINVILLE'
SUFIXO = 'CONDOMINIO EDIFICIO BOUGAINVILLE'
CPF = '52998224725'
X = (40, 110, 180, 230, 300, 370, 440, 510, 580, 650)
COLUNAS = ('Venc.', 'Compet.', 'Atraso', 'Código', 'Principal', 'Juros', 'Multa', 'Atualiz.', 'Honorários', 'Total')


def lanc(codigo, dias, comp, principal, juros='0.00'):
    return dict(codigo=codigo, venc=REF - timedelta(days=dias), dias=dias, comp=comp, principal=Decimal(principal),
                juros=Decimal(juros))


def unidades():
    # 0101: compet. 06/2026 vencida em 07/07 (100 dias) e cota de 05/10 (10 dias, fora do prazo).
    return [('0101', 'PESSOA FICTICIA UM', [lanc('9000001', 100, '06/2026', '1000.00', '30.00'),
                                            lanc('9000002', 10, '09/2026', '1000.00')]),
            ('0902', 'PESSOA FICTICIA DOIS / OUTRA PESSOA', [lanc('9000003', 45, '08/2026', '987.65', '12.35')])]


def financeiro(unidades_=None, *, atraso_extra=0, subtotal_errado=False, nome=NOME):
    linhas, geral = [[(200, f'Relatório de Inadimplentes - {nome}')]], [Decimal(0)] * 6
    for rotulo, pessoa, lancs in unidades_ or unidades():
        linhas += [[(40, f'{rotulo} - {pessoa}')], list(zip(X, COLUNAS))]
        soma = [Decimal(0)] * 6
        for i, l in enumerate(lancs):
            v = [l['principal'], l['juros'], Decimal('0.00'), Decimal('0.00'), Decimal('10.00')]
            v.append(sum(v))
            soma = [a + b for a, b in zip(soma, v)]
            dias = l['dias'] + (atraso_extra if i == 0 else 0)
            linhas.append(list(zip(X, (f"{l['venc']:%d/%m/%Y}", l['comp'], str(dias), l['codigo'], *map(str, v)))))
        if subtotal_errado:
            soma[0] += 1
        linhas.append(list(zip(X[4:], map(str, soma))))
        geral = [a + b for a, b in zip(geral, soma)]
    linhas += [[(300, str(geral[0])), (650, str(geral[5]))], [(40, f'Unidades Inadimplentes: {len(unidades_ or unidades())}')]]
    return pdf([[(x, 800 - i * 14, t) for i, linha in enumerate(linhas) for x, t in linha]])


RODAPE = [(131, 58.8, 'Bougainville (Campo Grande)'), (131, 50.3, 'RUA FICTICIA, 1 , BAIRRO FICTICIO CEP. 00000-000'),
          (131, 41.8, 'CAMPO GRANDE / MS - Tel: (00) 0000-0000')]


def contatos(registros=None, *, rodape_pagina2=None):
    """registros: (unidade ou '', nome, papel, telefones, documento, email). Duas páginas, o mesmo rodapé."""
    registros = registros or [('0101', 'PESSOA FICTICIA UM', 'Proprietário', '+55 67999990001;+55 6733330001', CPF,
                               'um@exemplo.invalid'),
                              ('', 'RESIDENTE FICTICIO', 'Residente', '+55 67999990009', '', ''),
                              ('0902', 'PESSOA FICTICIA DOIS', 'Proprietário', '+55 67999990002', '', 'dois@exemplo.invalid')]
    paginas = [[(31.2, 566.2, 'W045A Bougainville (Campo Grande) (991)'), (31.2, 548.6, 'Contatos das unidades')]
               + [(x, 507.8, t) for x, t in ((31.2, 'Unidade'), (96.2, 'Nome/Telefone/Celular'), (258.7, 'Tipo'),
                                             (372.4, 'Endereço'), (575.5, 'CPF/CNPJ'), (656.7, 'E-mail'))], []]
    y = 490.0
    for i, (rotulo, nome, papel, fones, doc, email) in enumerate(registros):
        pagina = paginas[0 if i < 2 else 1]
        if i == 2:
            y = 560.0
        linha = [(96.2, nome), (258.7, papel), (372.4, 'RUA FICTICIA, 1')] + ([(31.2, rotulo)] if rotulo else []) \
            + ([(575.5, doc)] if doc else []) + ([(656.7, email)] if email else [])
        pagina += [(x, y, t) for x, t in linha]
        pagina += [(96.2, y - 11.3, fones), (372.4, y - 11.3, 'BAIRRO FICTICIO  - CAMPO GRANDE  - MS - 79000-000')]
        y -= 22.6
    paginas[1].append((31.2, y, f'Total de Contatos: {len(registros)}'))
    for n, pagina in enumerate(paginas, 1):
        pagina += (rodape_pagina2 if n == 2 and rodape_pagina2 else RODAPE) + [(763.9, 24.8, f'{n} de 2')]
    return pdf(paginas)


CTX = ContextoLeitura('cond', 'adm', 'f', 'x', 'p')


def test_perfil_euro_prazo_30_linha_578_e_saida_sem_sufixo():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['superlogica_pdf_variante'], p['dias'], p['origem_regua']['linha'], p['codigo_relatorio'],
            p['nome_impresso'], p['euro_nome_impresso'], p['exclusoes']) == (
        'superlogica_pdf', 'euro', 30, 578, '991', 'Bougainville (Campo Grande)', NOME, [])
    import json
    s = next(x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if x['condominio_id'] == p['condominio_id'])
    s = PerfilIdentificadores.model_validate(s)
    assert (s.rotulo_divida, s.sufixo_parcela_vencimento, s.nome_cedente) == ('competencia_ou_identificador', False,
                                                                              'EURO ADMINISTRADORA')


def test_relatorio_reconciliado_com_data_base_derivada_do_atraso():
    assert identificar(financeiro()) == NOME
    lote = LeitorEuroInadimplenciaPDF(NOME).ler(financeiro(), contexto=CTX)
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('', '0101'), ('', '0902')]
    assert sorted((b.identificador, b.competencia, str(b.composicao.total_original), str(b.juros), b.emissao)
                  for b in lote.boletos) == [('9000001', '2026-06', '1000.00', '30.00', REF),
                                             ('9000002', '2026-09', '1000.00', '0.00', REF),
                                             ('9000003', '2026-08', '987.65', '12.35', REF)]
    (base,) = [r for r in lote.ressalvas if r.codigo == 'EURO_DATA_BASE_DERIVADA_DO_ATRASO']
    assert base.valores_originais == (REF.isoformat(),)


@pytest.mark.parametrize('kwargs, codigo', [
    ({'atraso_extra': 1}, 'EURO_DATA_BASE_INCONSISTENTE'),
    ({'subtotal_errado': True}, 'EURO_TOTAL_UNIDADE_DIVERGENTE'),
    ({'nome': 'OUTRO CONDOMINIO FICTICIO'}, 'EURO_IDENTIDADE_DIVERGENTE')])
def test_inconsistencias_encerram_a_leitura(kwargs, codigo):
    with pytest.raises(ErroLeitura) as e:
        LeitorEuroInadimplenciaPDF(NOME).ler(financeiro(**kwargs), contexto=CTX)
    assert e.value.codigo == codigo


def test_w045a_euro_contatos_do_proprietario_telefones_e_cep():
    lote = LeitorSuperlogicaW045AEuro('Bougainville (Campo Grande)', '991').ler(contatos(), contexto=CTX)
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('', '0101'), ('', '0902')]
    um = next(p for p in lote.pessoas if p.nome == 'PESSOA FICTICIA UM')
    assert [(t.ddd, t.numero) for t in um.contato.telefones] == [('67', '999990001'), ('67', '33330001')]
    assert (um.contato.endereco.cidade, um.contato.endereco.uf, um.contato.endereco.cep) == ('CAMPO GRANDE', 'MS', '79000000')
    assert re.sub(r"\D", "", um.evidencias_documentais[0].documento.valor) == CPF
    assert sum(r.codigo == 'SL_CONTATO_NAO_ASSOCIAVEL' for r in lote.ressalvas) == 1  # Residente preservado
    (rodape,) = [r for r in lote.ressalvas if r.codigo == 'SL_PDF_RODAPE_IMPRESSO']
    assert rodape.valores_originais == tuple(t for _, _, t in RODAPE)


def test_w045a_euro_rodape_divergente_encerra_a_leitura():
    with pytest.raises(ErroLeitura) as e:
        LeitorSuperlogicaW045AEuro('Bougainville (Campo Grande)', '991').ler(
            contatos(rodape_pagina2=RODAPE[:2] + [(131, 41.8, 'OUTRO RODAPE')]), contexto=CTX)
    assert e.value.codigo == 'SL_PDF_RODAPE_DIVERGENTE'


def test_telefones_separados_por_ponto_e_virgula_so_na_variante_euro():
    assert _telefones('+55 67999990001;+55 6733330001', True) == ([('67', '999990001'), ('67', '33330001')], [])
    assert _telefones('+55 67999990001;+55 6733330001')[0] == []  # variantes anteriores inalteradas


def test_reconhece_pelo_titulo_e_pelo_w045a():
    assert reconhecer(financeiro())[0]['id'] == PERFIL
    assert reconhecer(contatos(), cadastro=True)[0]['id'] == PERFIL
    with pytest.raises(ErroLeitura) as e:
        reconhecer(financeiro(), cadastro=True)
    assert e.value.codigo == 'INADIMPLENCIA_NO_CAMPO_DE_CADASTRO'
    assert type(leitor(PERFIS[PERFIL], False)) is LeitorEuroInadimplenciaPDF


def test_conversao_competencia_sem_sufixo_e_prazo_30(tmp_path):
    r = analisar(financeiro(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='bgv_ficticio', destino=tmp_path,
                 cadastro=contatos(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert sorted((d['CEDENTE'], d['NM_DIVIDA_CEDENTE'], d['NU_PARCELA'], d['VENCIMENTO'].date()) for d in dividas) == [
        (f'BL00-UNI0101-{SUFIXO}', 'COTA 06/2026', 1, REF - timedelta(days=100)),
        (f'BL00-UNI0902-{SUFIXO}', 'COTA 08/2026', 1, REF - timedelta(days=45))]
    um = next(d for d in dividas if d['COMPLEMENTO'] == 'BL00-UNI0101')
    assert (um['CPF'], um['NOME'], um['EMAIL1']) == (CPF, 'PESSOA FICTICIA UM', 'um@exemplo.invalid')


def test_http(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('i.pdf', financeiro()), 'cadastro': ('c.pdf', contatos())})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-15', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
