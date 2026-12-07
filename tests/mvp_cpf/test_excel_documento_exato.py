"""Regressões da precisão documental OOXML; fontes exclusivamente sintéticas.

As duas reproduções primárias vêm da auditoria AUD-CPF-01, sem alterar seus
léxicos, a construção da célula D3 ou a asserção de rejeição.
"""
from io import BytesIO
import json
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

import pytest

from conversor.domain.canonical import documento_validado
from conversor.domain.documents import resolver_documento
from conversor.readers.itajuba_cadastro import LeitorCadastroItajuba
from conversor.readers.passaredo_cadastro import normalizar_documento
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from tests.itajuba.fixtures import cadastro, ficha

CPF_FMT = '00000000000'
CNPJ_FMT = '00000000000000'

def sintetico_fracionario(literal):
    def mask(book,sheet):sheet['D3'].number_format=CPF_FMT
    source=cadastro([ficha(documento=191)],mutar=mask);dest=BytesIO()
    q='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    with ZipFile(BytesIO(source))as src,ZipFile(dest,'w',ZIP_DEFLATED)as out:
        for entry in src.infolist():
            raw=src.read(entry.filename)
            if entry.filename=='xl/worksheets/sheet1.xml':
                tree=ET.fromstring(raw);cell=next(c for c in tree.iter(q+'c')if c.get('r')=='D3')
                cell.find(q+'v').text=literal;raw=ET.tostring(tree,encoding='utf-8')
            out.writestr(entry,raw)
    return dest.getvalue()


@pytest.mark.parametrize('literal',['191.00000000000001','191.0000000000000000001'],ids=['fracao-17-digitos','fracao-22-digitos'])
def test_fonte_fracionaria_exata_nao_deve_virar_documento(literal):
    parser=LeitorCadastroItajuba();raw=sintetico_fracionario(literal)
    ctx=ContextoLeitura('condominio_itajuba','bn_planner',parser.formato_id,'cadastro','itajuba')
    lote=parser.ler(raw,contexto=ctx)
    assert not bool(resolver_documento(lote.pessoas[0]).valor), 'FONTE_FRACIONARIA_PROMOVIDA_APOS_ARREDONDAMENTO'


def ler(raw):
    parser = LeitorCadastroItajuba()
    return parser.ler(raw, contexto=ContextoLeitura('condominio_itajuba',
        'bn_planner', parser.formato_id, 'cadastro', 'sintetico'))


def alterar_xml(raw, alterar):
    dest = BytesIO()
    with ZipFile(BytesIO(raw)) as src, ZipFile(dest, 'w', ZIP_DEFLATED) as out:
        for entry in src.infolist():
            content = src.read(entry.filename)
            if entry.filename == 'xl/worksheets/sheet1.xml':
                tree = ET.fromstring(content)
                q = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
                cell = next(c for c in tree.iter(q + 'c') if c.get('r') == 'D3')
                alterar(tree, cell, q)
                content = ET.tostring(tree, encoding='utf-8')
            out.writestr(entry, content)
    return dest.getvalue()


def fonte(literal, mask):
    def formatar(book, sheet):
        sheet['D3'].number_format = mask
    raw = cadastro([ficha(documento=191)], mutar=formatar)
    return alterar_xml(raw, lambda tree, cell, q: setattr(cell.find(q + 'v'), 'text', literal))


MASCARAS = [CPF_FMT, '000"."000"."000"-"00', r'000\.000\.000\-00',
    CNPJ_FMT, '00"."000"."000"/"0000"-"00', r'00\.000\.000\/0000\-00']


@pytest.mark.parametrize('mask', MASCARAS, ids=['cpf-digitos', 'cpf-aspas', 'cpf-escape',
    'cnpj-digitos', 'cnpj-aspas', 'cnpj-escape'])
@pytest.mark.parametrize('literal', ['191', '191.0000', '1.91000e2'])
def test_inteiros_exatos_preservam_zeros_e_lexico(literal, mask):
    lote = ler(fonte(literal, mask))
    esperado = '00000000000191' if mask in MASCARAS[3:] else '00000000191'
    assert resolver_documento(lote.pessoas[0]).valor == esperado
    assert documento_validado(lote.pessoas[0].documento) == esperado
    recuperado = next(n for n in lote.ressalvas if n.codigo == 'ITAJUBA_DOCUMENTO_RECUPERADO_MASCARA_EXCEL')
    assert recuperado.valores_originais == (literal, mask)
    original = next(n for n in lote.ressalvas if n.codigo == 'ITAJUBA_CADASTRO_ORIGINAL')
    assert json.loads(original.valores_originais[0])['CPF/CNPJ'] == literal


@pytest.mark.parametrize('mask', [CPF_FMT, CNPJ_FMT], ids=['cpf', 'cnpj'])
@pytest.mark.parametrize('literal', ['191.00000000000001', '191.0000000000000000001',
    '191.25', '-191', '190', '191.0000000000000000000000000000000000000001'])
def test_numerico_invalido_nao_gera_documento_e_preserva_origem(literal, mask):
    lote = ler(fonte(literal, mask))
    assert not resolver_documento(lote.pessoas[0]).valor
    assert not any(n.codigo == 'ITAJUBA_DOCUMENTO_RECUPERADO_MASCARA_EXCEL' for n in lote.ressalvas)
    original = next(n for n in lote.ressalvas if n.codigo == 'ITAJUBA_CADASTRO_ORIGINAL')
    assert json.loads(original.valores_originais[0])['CPF/CNPJ'] == literal


@pytest.mark.parametrize('mask', [CPF_FMT, CNPJ_FMT])
@pytest.mark.parametrize('raw', ['NaN', 'Infinity', '-Infinity', '-0', ' 191 ',
    '191,00', '1_91', '191.00000000000001', '191.0000000000000000001',
    '1e99999999999999999999', '0.' + '0' * 127 + '1'])
def test_lexico_invalido_sem_inferencia(raw, mask):
    assert normalizar_documento(191.0, formato_excel=mask, numero_original=raw) is None


@pytest.mark.parametrize('value', [191.0, float('nan'), float('inf'), float('-inf'), -191, 191.25])
def test_sem_prova_exata_nao_recupera_float_ou_numero_invalido(value):
    assert normalizar_documento(value, formato_excel=CPF_FMT) is None


@pytest.mark.parametrize('mask', ['General', '0', '00000000000;@', '[Red]00000000000', '0000000000'])
def test_formato_nao_autorizado_nao_prova_zeros(mask):
    assert not resolver_documento(ler(fonte('191', mask)).pessoas[0]).valor


@pytest.mark.parametrize('texto', ['00000000191', '000.000.001-91', '00000000000191',
    '00.000.000/0001-91', '191'])
def test_texto_nao_e_reconstruido(texto):
    def formatar(book, sheet):
        sheet['D3'].number_format = CPF_FMT
    lote = ler(cadastro([ficha(documento=texto)], mutar=formatar))
    assert bool(resolver_documento(lote.pessoas[0]).valor) == (texto != '191')


@pytest.mark.parametrize('alteracao', ['celula-duplicada', 'linha-divergente', 'valor-duplicado', 'formula'])
def test_xml_documental_ambiguo_bloqueia_ou_retem(alteracao):
    def alterar(tree, cell, q):
        if alteracao == 'celula-duplicada':
            row = next(r for r in tree.iter(q + 'row') if r.get('r') == '3')
            row.append(ET.fromstring(ET.tostring(cell)))
        elif alteracao == 'linha-divergente':
            cell.set('r', 'D4')
        elif alteracao == 'valor-duplicado':
            ET.SubElement(cell, q + 'v').text = '191'
        else:
            ET.SubElement(cell, q + 'f').text = '191'
    try:
        lote = ler(alterar_xml(fonte('191', CPF_FMT), alterar))
    except ErroLeitura:
        return
    assert not resolver_documento(lote.pessoas[0]).valor


def test_xml_sem_valor_nao_autoriza_recuperacao():
    raw = alterar_xml(fonte('191', CPF_FMT), lambda tree, cell, q: cell.remove(cell.find(q + 'v')))
    assert not resolver_documento(ler(raw).pessoas[0]).valor


def test_comprovante_de_outra_celula_nao_e_aceito():
    assert normalizar_documento(191.0, formato_excel=CPF_FMT, numero_original='272') is None

@pytest.mark.parametrize('literal', ['NaN', 'Infinity', '-Infinity'])
def test_xlsx_nao_finito_bloqueia_ou_retem(literal):
    try:
        lote = ler(fonte(literal, CPF_FMT))
    except ErroLeitura:
        return
    assert not resolver_documento(lote.pessoas[0]).valor


@pytest.mark.parametrize('caso', ['duplicado', 'dtd', 'arquivo-grande'])
def test_limites_e_defesas_existentes_continuam_antes_da_recuperacao(caso):
    raw = fonte('191', CPF_FMT)
    if caso == 'arquivo-grande':
        raw += b'\0' * (20 * 1024 * 1024)
    else:
        dest = BytesIO()
        with ZipFile(BytesIO(raw)) as src, ZipFile(dest, 'w', ZIP_DEFLATED) as out:
            for entry in src.infolist():
                content = src.read(entry.filename)
                if caso == 'dtd' and entry.filename == 'xl/worksheets/sheet1.xml':
                    content = b'<!DOCTYPE worksheet [<!ENTITY sint "191">]>' + content
                out.writestr(entry, content)
            if caso == 'duplicado':
                with pytest.warns(UserWarning, match='Duplicate name'):
                    out.writestr('xl/workbook.xml', src.read('xl/workbook.xml'))
        raw = dest.getvalue()
    with pytest.raises(ErroLeitura, match='ITAJUBA_CADASTRO_NAO_EXTRAIVEL'):
        ler(raw)


@pytest.mark.parametrize('modo', ['relativo', 'renomeado', 'externo', 'travessia', 'relacao-duplicada'])
def test_relacao_documental_local_e_inequivoca(modo):
    from conversor.readers.itajuba_cadastro import _numeros_documentais_originais
    raw = fonte('191', CPF_FMT)
    dest = BytesIO()
    with ZipFile(BytesIO(raw)) as src, ZipFile(dest, 'w', ZIP_DEFLATED) as out:
        for entry in src.infolist():
            name = entry.filename
            content = src.read(name)
            if name == 'xl/_rels/workbook.xml.rels':
                tree = ET.fromstring(content)
                rel = next(r for r in tree if r.get('Type', '').endswith('/worksheet'))
                if modo == 'relativo':
                    rel.set('Target', 'worksheets/sheet1.xml')
                elif modo == 'renomeado':
                    rel.set('Target', '/xl/worksheets/cadastro.xml')
                elif modo == 'externo':
                    rel.set('TargetMode', 'External')
                    rel.set('Target', 'https://example.invalid/nao-acessar.xml')
                elif modo == 'travessia':
                    rel.set('Target', '../sheet1.xml')
                else:
                    tree.append(ET.fromstring(ET.tostring(rel)))
                content = ET.tostring(tree, encoding='utf-8')
            if modo == 'renomeado' and name == 'xl/worksheets/sheet1.xml':
                name = 'xl/worksheets/cadastro.xml'
            out.writestr(name, content)
    if modo in ('relativo', 'renomeado'):
        assert resolver_documento(ler(dest.getvalue()).pessoas[0]).valor == '00000000191'
    else:
        # Chamada isolada do extrator: nenhuma URL é aberta por ele. O leitor
        # público aplica antes seus controles ZIP/XML e de workbook existentes.
        with pytest.raises(ErroLeitura, match='ITAJUBA_CADASTRO_XML_DOCUMENTAL_INVALIDO'):
            _numeros_documentais_originais(dest.getvalue())
