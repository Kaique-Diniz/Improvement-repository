"""Cadastro de portal Webmínio (lista de unidades) — somente dados fabricados."""
from datetime import timedelta
from io import BytesIO

import pytest
from openpyxl import load_workbook
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.webminio_cadastro import FORMATO, LeitorCadastroWebminio, identificar
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade
from tests.exp04.fixtures import NOME, REF

TITULO = 'PANORAMA DIADEMA CONDOMINIO CLUBE'
URL = 'https://servc0-0.webware.com.br/bin/aplic/u_unidade.asp#'
# Colunas na mesma geometria do layout impresso (página 842 x 1191).
XU, XN, XE, XT = 113, 204, 387, 672


def pdf(paginas, *, titulo=TITULO, titulo_impresso=None):
    writer = PdfWriter()
    for i, registros in enumerate(paginas, 1):
        page = writer.add_blank_page(width=842, height=1191)
        font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'),
            NameObject('/BaseFont'): NameObject('/Helvetica'), NameObject('/Encoding'): NameObject('/WinAnsiEncoding')})
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): font})})
        moldura = [(24, 1169, '01/12/2026, 10:06'), (385, 1169, titulo_impresso or titulo),
                   (24, 17, URL), (802, 17, f'{i}/{len(paginas)}')]
        comandos = []
        for x, y, texto in moldura + list(registros):
            escapado = texto.encode('cp1252').replace(b'\\', b'\\\\').replace(b'(', b'\\(').replace(b')', b'\\)')
            comandos.append(f'BT /F1 9 Tf 1 0 0 1 {x} {y} Tm '.encode() + b'(' + escapado + b') Tj ET')
        stream = DecodedStreamObject()
        stream.set_data(b'\n'.join(comandos))
        page[NameObject('/Contents')] = writer._add_object(stream)
    writer.add_metadata({'/Title': titulo})
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def colunas(y, bloco=False):
    return ([(64, y, 'Bloco')] if bloco else []) + [(XU, y, 'Unidade'), (XN, y, 'Nome'), (XE, y, 'E-mail'), (XT, y, 'Telefone')]


def linha(y, unidade_texto, nome, email=None, telefone=None):
    out = [(XU, y, unidade_texto), (XN, y, nome)]
    if email:
        out.append((XE, y, email))
    if telefone:
        out.append((XT, y, telefone))
    return out


def rodape(y, n, bloco):
    return [(179, y, str(n)), (XN, y, 'Unidades'), (258, y, f'no Bloco : {bloco}')]


def cadastro_portal(*, nome=NOME, contagem_a1=2, total=(3, 2), titulo=TITULO, titulo_impresso=None, extra=None):
    pagina1 = (
        [(629, 1042, 'USUARIO FICTICIO - ESCRITORIO'), (279, 1086, 'No que podemos te ajudar?')]
        + colunas(996)
        + linha(962, 'Apart: 000001', nome, 'titular@example.invalid', '9000-0001')
        + rodape(900, 1, '0')
        + colunas(773, bloco=True) + [(71, 758, ': A1')]
        + linha(723, 'Apart: 000101', 'PESSOA FICTICIA COM NOME', 'outra@example.invalid')
        + [(XN, 707, 'QUEBRADO EM DUAS LINHAS')]
        + (extra or [])
    )
    pagina2 = (linha(1100, 'Apart: 000102', 'TERCEIRA PESSOA FICTICIA', None, '(11)900000002')
               + rodape(1040, contagem_a1, 'A1')
               + [(313, 990, f'Total Geral de {total[0]} Unidades em {total[1]} Blocos.')]
               + [(55, 950, 'Webminio - Copyright 1998-2026')])
    return pdf([pagina1, pagina2], titulo=titulo, titulo_impresso=titulo_impresso)


def contexto():
    p = PERFIS['panorama_diadema_club']
    return ContextoLeitura(p['condominio_id'], p['administradora_id'], FORMATO, 'cadastro', '')


def test_leitor_preserva_unidades_nomes_quebrados_contatos_e_blocos():
    lote = LeitorCadastroWebminio().ler(cadastro_portal(), contexto=contexto())
    assert [(u.bloco_original, u.unidade_original, u.chave_normalizada) for u in lote.unidades] == [
        ('0', '000001', '0/1'), ('A1', '000101', 'A1/101'), ('A1', '000102', 'A1/102')]
    pessoas = {p.unidade_id: p for p in lote.pessoas}
    p0, p1, p2 = (pessoas[u.id] for u in lote.unidades)
    assert p0.nome == NOME and p0.contato.emails == ('titular@example.invalid',)
    # Telefone de 8 dígitos sem DDD: DDD vazio, número textual preservado.
    assert [(t.ddd, t.numero) for t in p0.contato.telefones] == [('', '90000001')]
    assert p1.nome == 'PESSOA FICTICIA COM NOME QUEBRADO EM DUAS LINHAS' and not p1.contato.telefones
    assert [(t.ddd, t.numero) for t in p2.contato.telefones] == [('11', '900000002')] and not p2.contato.emails
    assert all(p.documento is None and not p.evidencias_documentais for p in lote.pessoas)
    codigos = {r.codigo for r in lote.ressalvas}
    assert {'BBZ_CADASTRO_FICHA_ORIGINAL', 'BBZ_CADASTRO_IDENTIDADE_E_COMPLETUDE',
            'CADASTRO_PORTAL_SEM_DOCUMENTO_CODIGO_E_PAPEL'} <= codigos
    identidade = identificar(cadastro_portal())
    assert identidade['blocos'] == [{'bloco': '0', 'unidades': 1}, {'bloco': 'A1', 'unidades': 2}]
    assert identidade['codigo'] is None and identidade['impresso_em_original'] == '01/12/2026, 10:06'


def test_reconhecimento_somente_por_titulo_interno_de_perfil_habilitado():
    perfil, codigo, formato = reconhecer(cadastro_portal(), cadastro=True)
    assert perfil['id'] == 'panorama_diadema_club' and formato == FORMATO and codigo == ''
    assert perfil['identificacao_diagnostica'] == 'titulo_documento_portal'
    # Título de condomínio sem habilitação explícita: formato continua desconhecido.
    with pytest.raises(ErroLeitura, match='FORMATO_DESCONHECIDO'):
        reconhecer(cadastro_portal(titulo='CONDOMINIO INTEGRALMENTE FICTICIO'), cadastro=True)
    with pytest.raises(ErroLeitura, match='IDENTIDADE_DOCUMENTAL_CONFLITANTE'):
        reconhecer(cadastro_portal(), cadastro=True, perfil_informado='on_brooklin')


@pytest.mark.parametrize('kwargs,codigo', [
    (dict(contagem_a1=3), 'WEBMINIO_CADASTRO_CONTAGEM_BLOCO_DIVERGENTE'),
    (dict(total=(4, 2)), 'WEBMINIO_CADASTRO_CONTAGEM_UNIDADES_DIVERGENTE'),
    (dict(titulo_impresso='OUTRO CONDOMINIO FICTICIO'), 'WEBMINIO_CADASTRO_IDENTIDADE_INCOMPLETA'),
    (dict(extra=[(XE, 600, 'TEXTO SOLTO FORA DE LINHA')]), 'WEBMINIO_CADASTRO_LINHA_NAO_RECONHECIDA'),
])
def test_estrutura_inconsistente_bloqueia_sem_associacao_parcial(kwargs, codigo):
    with pytest.raises(ErroLeitura, match=codigo):
        LeitorCadastroWebminio().ler(cadastro_portal(**kwargs), contexto=contexto())


def financeiro():
    p = PERFIS['panorama_diadema_club']
    return planilha([dict(unidade('000001', bloco='0', recibos=[recibo(str(900000 + i), due=REF - timedelta(days=d),
        componentes=[('COTA CONDOMINIAL 09/2026', '110.00'), ('DESCONTO COTA CONDOMINIAL', '-10.00')])
        for i, d in enumerate((40, 35))]), nome=NOME)], codigo=p['codigo_origem_documentado'], nome=p['aliases'][0])


def test_nome_conferido_aproveita_telefone_e_email_no_xlsx(tmp_path):
    result = analisar(financeiro(), PedidoDiagnostico(data_ref=REF, modo='A', condominio='panorama_diadema_club'),
        processamento_id='ficticio', destino=tmp_path / 'saida', cadastro=cadastro_portal())
    resumo = result['cadastro_panorama_diadema_club']
    assert resumo['reconhecido'] and resumo['formato'] == FORMATO
    assert (resumo['associacoes_vinculadas'], resumo['titulares_divergentes'], resumo['unidades_cadastrais_lidas']) == (1, 0, 3)
    assert (resumo['telefones_aproveitados'], resumo['emails_aproveitados']) == (1, 1)
    assert result['revisao_cadastral_panorama_diadema_club'] == []
    assert any(f['leitor'] == FORMATO + '@1' for f in result['fontes'] if f['papel'] == 'cadastro')
    workbook = load_workbook(tmp_path / 'saida' / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx', data_only=True)
    try:
        sheet = workbook['Dados']
        header = [c.value for c in sheet[1]]
        linhas = [dict(zip(header, [c.value for c in row])) for row in sheet.iter_rows(min_row=2)]
    finally:
        workbook.close()
    assert len(header) == 30 and len(linhas) == 2
    assert all(l['NOME'] == NOME and l['DDD1'] in (None, '') and l['FONE1'] == '90000001'
               and l['EMAIL1'] == 'titular@example.invalid' and l['CPF'] in (None, '') for l in linhas)


def test_nome_divergente_retem_contatos_e_lista_para_revisao_sem_alterar_dividas(tmp_path):
    base = analisar(financeiro(), PedidoDiagnostico(data_ref=REF, modo='A', condominio='panorama_diadema_club'),
        processamento_id='ficticio', destino=tmp_path / 'sem')
    result = analisar(financeiro(), PedidoDiagnostico(data_ref=REF, modo='A', condominio='panorama_diadema_club'),
        processamento_id='ficticio', destino=tmp_path / 'com', cadastro=cadastro_portal(nome='NOVO PROPRIETARIO FICTICIO'))
    resumo = result['cadastro_panorama_diadema_club']
    assert (resumo['associacoes_vinculadas'], resumo['associacoes_retidas'], resumo['titulares_divergentes']) == (0, 1, 1)
    assert (resumo['telefones_aproveitados'], resumo['emails_aproveitados']) == (0, 0)
    [revisao] = result['revisao_cadastral_panorama_diadema_club']
    assert revisao == {'unidade': '0/1', 'motivo': 'TITULAR_DIVERGENTE_ENTRE_FONTES', 'responsavel_inadimplencia': NOME,
                       'responsavel_cadastro': 'NOVO PROPRIETARIO FICTICIO', 'lancamentos': 2}
    assert result['resumo']['elegivel'] == base['resumo']['elegivel'] == 2
