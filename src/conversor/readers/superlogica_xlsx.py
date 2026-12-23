"""Superlógica exportado em XLSX: 003A Inadimplentes e 045A Contatos das unidades.

003A: cabeçalho por unidade ("NNN BLOCO BB  - NOME"), cabeçalho de colunas repetido, um
lançamento por boleto (código Superlógica), total por unidade e fechamento geral. Principal
é o valor original; juros, multa, atualização e honorários ficam separados e o total
atualizado só é conferido. Compet. comprova a competência. Tudo é reconciliado.

045A: um contato por unidade; documento é evidência da unidade (não titularidade individual).
Exportação reduzida (Euro, Edifício Machado de Assis): só Unidade, Nome, Tipo, Telefone, Celular, CPF/CNPJ, E-mail e
Forma entrega; as colunas ausentes ficam vazias (sem endereço do contato), nada é completado.
Nada é inferido: unidade fora do padrão documentado é registrada e não associada. Com
"proprietario_no_grupo" (perfil), a unidade impressa só na primeira linha vale para as linhas
seguintes sem unidade (dependentes, imobiliária etc.) e o único "Proprietário" do grupo é o
contato da unidade; mais de um "Proprietário" no mesmo grupo não associa ninguém (alerta).

Formato da unidade por perfil: "numero_bloco" ("101 BLOCO 01", Solar das Dunas, padrão) ou
"numero_letra" ("101 A", Edifício Bahia). No segundo, o cabeçalho do 003A pode terminar com o
código interno da unidade entre parênteses ("101 A  - NOME (386 )"), preservado na auditoria, e
unidades fora do padrão ("AL", "Vaga Garag 103-H") são lidas como texto, sem bloco, sem
codificação presumida e com alerta crítico (dívidas retidas para revisão). "numero_bloco_curto"
("131 17", Residencial Boghos II) segue o mesmo tratamento do segundo. "numero_sem_bloco" ("104",
"1104", Parque das Acácias): só o número de 3 ou 4 dígitos; bloco vazio, sem equivalência presumida.

Colunas do 003A: com "Atualiz." (10) ou sem ela (9, Parque das Acácias). O layout vem do cabeçalho
impresso, que deve ser exatamente um dos dois em todo o arquivo; sem a coluna, a atualização é zero.

Marcação "Jurídico" na coluna B do cabeçalho da unidade (003A): preservada como ressalva
informativa; não altera a seleção financeira (unidades em cobrança jurídica entram pelo prazo,
como nos templates).

Fonte composta (um relatório por torre): o perfil pode exigir o bloco impresso de cada
relatório; unidade de outro bloco bloqueia a leitura, e o identificador do boleto passa a
incluir o código do relatório, porque cada torre numera os seus boletos.
"""
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import re

from openpyxl import load_workbook

from conversor.adapters.document_probe import SondadorLocal
from conversor.domain.canonical import (Boleto, Composicao, Contato, Endereco, EvidenciaDocumento, ItemComposicao,
                                        LoteCanonico, Origem, Pessoa, RessalvaLeitura, Telefone, Unidade)
from conversor.domain.documents import CONTATO_UNIDADE
from conversor.domain.identity import chave_unidade
from conversor.domain.recognition import normalizar_assinatura
from .contact_segments import segmentar_emails, segmentar_telefones
from .passaredo_cadastro import normalizar_documento
from .text_support import ErroLeitura, dinheiro_brl, id_estavel

FORMATO = 'superlogica_inadimplentes_xlsx_v1'
FORMATO_CONTATOS = 'superlogica_contatos_xlsx_v1'
TITULO = re.compile(r'(003A|045A) (.+) \(([0-9]+)\)')
CABECALHO = ('Vencimento', 'Compet.', 'Atraso', 'Código', 'Principal', 'Juros', 'Multa', 'Atualiz.', 'Honorários', 'Total')
CABECALHO_SEM_ATUALIZACAO = ('Vencimento', 'Compet.', 'Atraso', 'Código', 'Principal', 'Juros', 'Multa', 'Honorários', 'Total')
# Largura da planilha -> (cabeçalho impresso esperado, campos monetários na ordem das colunas).
LAYOUTS = {10: (CABECALHO, ('principal', 'juros', 'multa', 'atualizacao', 'honorarios', 'total')),
           9: (CABECALHO_SEM_ATUALIZACAO, ('principal', 'juros', 'multa', 'honorarios', 'total'))}
CABECALHO_CONTATOS = ('Unidade', 'Nome', 'Tipo', 'Telefone', 'Celular', 'Endereço', 'Complemento', 'Bairro', 'Cidade',
                      'Estado', 'CEP', 'CPF/CNPJ', 'E-mail', 'Fração', 'Forma entrega')
CABECALHO_CONTATOS_SEM_ENDERECO = ('Unidade', 'Nome', 'Tipo', 'Telefone', 'Celular', 'CPF/CNPJ', 'E-mail', 'Forma entrega')
UNIDADE = r'([0-9]{3}(?:-[A-Z])?) BLOCO ([0-9]{2})'
CABECA_UNIDADE = re.compile(UNIDADE + r'\s+- (.+)')
# (número, bloco) em ambos os formatos.
FORMATOS_UNIDADE = {'numero_bloco': UNIDADE, 'numero_letra': r'([0-9]{3}) ([A-Z])',
                    'numero_bloco_curto': r'([0-9]{3}) ([0-9]{2})', 'numero_sem_bloco': r'([0-9]{3,4})()',
                    # "Casa 09" (Village Itanema): a palavra fica no texto original da unidade, sem bloco.
                    'casa_sem_bloco': r'(Casa [0-9]{2})()'}
CABECA_TEXTUAL = re.compile(r'(\S.*?)\s+- (.+?)(?:\s*\(([0-9]+)\s*\))?')


def _formato_unidade(formato):
    if formato not in FORMATOS_UNIDADE:
        falha('FORMATO_DE_UNIDADE_NAO_CONFIGURADO')
    return formato
DINHEIRO = re.compile(r'-?[0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2}')
MONETARIOS = ('principal', 'juros', 'multa', 'atualizacao', 'honorarios', 'total')
ANOTACAO_TELEFONE = re.compile(r'(.*[0-9])\s*\([1-9]\)')
FECHAMENTO = re.compile(r'([0-9]+) unidades? inadimplentes? \([0-9]+,[0-9]{2}%\)')


def falha(codigo, linha=None):
    raise ErroLeitura('SL_' + codigo, linha=linha)


def _planilha(conteudo, arquivo_id):
    probe = SondadorLocal().sondar(conteudo, arquivo_id=arquivo_id)
    if probe.tipo != 'xlsx' or probe.bloqueios or not probe.completo:
        falha('XLSX_NAO_EXTRAIVEL')
    book = load_workbook(BytesIO(conteudo), data_only=False, keep_links=False)
    try:
        if len(book.worksheets) != 1:
            falha('ABAS_INVALIDAS')
        s = book.worksheets[0]
        if any(c.data_type == 'f' for row in s.iter_rows() for c in row):
            falha('FORMULA_NAO_SUPORTADA')
        return [tuple(c.value for c in row) for row in s.iter_rows()]
    finally:
        book.close()


def identificar(conteudo):
    """(relatório, nome impresso, código do relatório) da célula A1; nada além disso."""
    if not conteudo.startswith(b'PK'):
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    probe = SondadorLocal().sondar(conteudo, arquivo_id='identificacao_superlogica')
    if probe.tipo != 'xlsx' or probe.bloqueios or not probe.completo:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        book = load_workbook(BytesIO(conteudo), read_only=True, data_only=False, keep_links=False)
        try:
            if len(book.worksheets) != 1:
                raise ErroLeitura('FORMATO_DESCONHECIDO')
            a1 = next(book.worksheets[0].iter_rows(min_row=1, max_row=1, max_col=1, values_only=True), (None,))[0]
        finally:
            book.close()
    except ErroLeitura:
        raise
    except Exception:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None
    m = TITULO.fullmatch(a1.strip()) if isinstance(a1, str) else None
    if m is None:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    return m[1], m[2], m[3]


def unidade_canonica(bloco, numero, contexto, origem):
    chave = chave_unidade(bloco, numero)
    return Unidade(id=id_estavel('uni_real', contexto.condominio_id, chave), condominio_id=contexto.condominio_id,
                   administradora_id=contexto.administradora_id, bloco_original=bloco, unidade_original=numero,
                   chave_normalizada=chave, normalizador_versao='superlogica_identidade_textual@1', origem=origem)


def _cabecalho(linhas, relatorio, subtitulo, contexto):
    m = TITULO.fullmatch(str(linhas[0][0] or '').strip()) if linhas else None
    if m is None or m[1] != relatorio or any(v is not None for v in linhas[0][1:]):
        falha('TITULO_INVALIDO', 1)
    if (m[2], m[3]) != (contexto.nome_impresso, contexto.codigo_relatorio):
        falha('IDENTIDADE_DIVERGENTE', 1)
    if str(linhas[1][0] or '').strip() != subtitulo:
        falha('SUBTITULO_INVALIDO', 2)


class ContextoSuperlogica:
    """ContextoLeitura + identidade impressa esperada (nome e código do relatório)."""

    def __init__(self, contexto, nome_impresso, codigo_relatorio):
        self._c, self.nome_impresso, self.codigo_relatorio = contexto, nome_impresso, codigo_relatorio

    def __getattr__(self, nome):
        return getattr(self._c, nome)


def _texto(v):
    return '' if v is None else str(v).strip()


class LeitorSuperlogica003A:
    formato_id = FORMATO

    def __init__(self, nome_impresso, codigo_relatorio, formato_unidade='numero_bloco', bloco_esperado=None,
                 fonte_composta=False):
        self.nome_impresso, self.codigo_relatorio = nome_impresso, codigo_relatorio
        self.formato_unidade = _formato_unidade(formato_unidade)
        self.bloco_esperado, self.fonte_composta = bloco_esperado, fonte_composta

    def _cabeca(self, texto):
        """(bloco, número, nome, código interno, padronizada) ou None."""
        if self.formato_unidade == 'numero_bloco':
            cab = CABECA_UNIDADE.fullmatch(texto)
            return (cab[2], cab[1], cab[3], None, True) if cab else None
        cab = CABECA_TEXTUAL.fullmatch(texto)
        if cab is None:
            return None
        rotulo = ' '.join(cab[1].split())
        u = re.fullmatch(FORMATOS_UNIDADE[self.formato_unidade], rotulo)
        return (u[2], u[1], cab[2], cab[3], True) if u else ('', rotulo, cab[2], cab[3], False)

    def ler(self, conteudo, *, contexto):
        ctx = ContextoSuperlogica(contexto, self.nome_impresso, self.codigo_relatorio)
        linhas = _planilha(conteudo, 'verificacao_superlogica_003a')
        digest = sha256(conteudo).hexdigest()
        _cabecalho(linhas, '003A', 'Inadimplentes', ctx)
        m = re.fullmatch(r'Valores atualizados até ([0-9]{2}/[0-9]{2}/[0-9]{4})', _texto(linhas[2][0]))
        if m is None:
            falha('DATA_BASE_INVALIDA', 3)
        data_base = datetime.strptime(m[1], '%d/%m/%Y').date()

        def origem(n, coluna='A_J'):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                          leitor_versao=contexto.leitor_versao or FORMATO + '@1', linha=n,
                          identificador=f'pasta1_{coluna}{n}', data_fonte=data_base)

        unidades, pessoas, boletos, notas, codigos = {}, {}, [], [], set()
        atual, fechado = None, False
        largura = len(linhas[3]) if len(linhas) > 3 else 0
        if largura not in LAYOUTS:
            falha('COLUNAS_INVALIDAS', 4)
        cabecalho_colunas, campos = LAYOUTS[largura]
        i_total = 4 + len(campos) - 1
        geral = dict.fromkeys(MONETARIOS, Decimal(0))
        for n, valores in enumerate(linhas[3:], 4):
            texto = tuple(_texto(v) for v in valores)
            if not any(texto):
                continue
            if fechado:
                falha('CONTEUDO_APOS_FECHAMENTO', n)
            if len(texto) != largura:
                falha('COLUNAS_INVALIDAS', n)
            if texto == cabecalho_colunas:
                if atual is None or atual['estado'] != 'cabecalho':
                    falha('CABECALHO_FORA_DE_SEQUENCIA', n)
                atual['estado'] = 'lancamentos'
                continue
            juridico = texto[1] == 'Jurídico'
            cab = self._cabeca(texto[0]) if not any(texto[2:]) and (juridico or not texto[1]) else None
            if cab:
                if atual is not None:
                    falha('UNIDADE_SEM_TOTAL', n)
                o = origem(n, 'A')
                bloco, numero, nome, _, padronizada = cab
                nome = ' '.join(nome.split())
                if self.bloco_esperado is not None and bloco != self.bloco_esperado:
                    falha('BLOCO_DIVERGENTE_DO_RELATORIO', n)
                u = unidade_canonica(bloco, numero, contexto, o)
                if u.id in unidades:
                    falha('UNIDADE_REPETIDA', n)
                unidades[u.id] = u
                pessoas[u.id] = Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(nome)), unidade_id=u.id,
                                       nome=nome, relacao_unidade='titular_informado_na_fonte', origem=o)
                notas.append(RessalvaLeitura(codigo='SL_UNIDADE_ORIGINAL', gravidade='informativo', registro_id=u.id,
                                             origens=(o,), valores_originais=(texto[0],)))
                if juridico:
                    notas.append(RessalvaLeitura(codigo='SL_UNIDADE_EM_COBRANCA_JURIDICA', gravidade='informativo',
                        registro_id=u.id, origens=(origem(n, 'B'),), valores_originais=(texto[1],)))
                if not padronizada:
                    # Crítico: as dívidas da unidade ficam retidas para revisão (decisão do responsável,
                    # 14/12/2026, Edifício Bahia); nada é codificado nem exportado por presunção.
                    notas.append(RessalvaLeitura(codigo='SL_UNIDADE_FORA_DO_PADRAO_DOCUMENTADO', gravidade='critico', registro_id=u.id,
                                                 origens=(o,), valores_originais=(numero,)))
                atual = {'unidade': u, 'estado': 'cabecalho', 'soma': dict.fromkeys(MONETARIOS, Decimal(0)), 'qtd': 0}
                continue
            if texto[:3] == ('', '', '') and texto[3] == 'Total':
                if atual is None or atual['estado'] != 'lancamentos' or not atual['qtd']:
                    falha('TOTAL_FORA_DE_SEQUENCIA', n)
                total = self._dinheiro(texto[4:], n, campos)
                if total != atual['soma']:
                    falha('TOTAL_UNIDADE_DIVERGENTE', n)
                notas.append(RessalvaLeitura(codigo='SL_TOTAL_UNIDADE_RECONCILIADO', gravidade='informativo',
                    registro_id=atual['unidade'].id, origens=(origem(n),), valores_originais=(texto[4], texto[i_total])))
                atual = None
                continue
            fim = FECHAMENTO.fullmatch(texto[0])
            if fim:
                if atual is not None:
                    falha('UNIDADE_SEM_TOTAL', n)
                if int(fim[1]) != len(unidades):
                    falha('CONTAGEM_DE_UNIDADES_DIVERGENTE', n)
                i_fim = largura - 3
                if (not DINHEIRO.fullmatch(texto[2]) or not DINHEIRO.fullmatch(texto[i_fim])
                        or any(texto[i] for i in range(1, largura) if i not in (2, i_fim))):
                    falha('FECHAMENTO_INVALIDO', n)
                if (dinheiro_brl(texto[2]), dinheiro_brl(texto[i_fim])) != (geral['principal'], geral['total']):
                    falha('FECHAMENTO_DIVERGENTE', n)
                notas.append(RessalvaLeitura(codigo='SL_FECHAMENTO_RECONCILIADO', gravidade='informativo',
                    origens=(origem(n),), valores_originais=(json.dumps({
                        'unidades': len(unidades), 'boletos': len(boletos), 'principal': str(geral['principal']),
                        'total_atualizado': str(geral['total']), 'data_base': data_base.isoformat()}),)))
                fechado = True
                continue
            if atual is None or atual['estado'] != 'lancamentos':
                falha('LANCAMENTO_FORA_DE_SEQUENCIA', n)
            try:
                vencimento = datetime.strptime(texto[0], '%d/%m/%y').date()
            except ValueError:
                falha('VENCIMENTO_INVALIDO', n)
            if not re.fullmatch(r'(0[1-9]|1[0-2])/[0-9]{4}', texto[1]):
                falha('COMPETENCIA_INVALIDA', n)
            if not (isinstance(valores[2], int) and isinstance(valores[3], int)) or valores[3] <= 0:
                falha('ATRASO_OU_CODIGO_INVALIDO', n)
            codigo = str(valores[3])
            if codigo in codigos:
                falha('CODIGO_REPETIDO', n)
            codigos.add(codigo)
            v = self._dinheiro(texto[4:], n, campos)
            if v['principal'] + v['juros'] + v['multa'] + v['atualizacao'] + v['honorarios'] != v['total']:
                falha('TOTAL_DO_LANCAMENTO_DIVERGENTE', n)
            for k in MONETARIOS:
                atual['soma'][k] += v[k]
                geral[k] += v[k]
            atual['qtd'] += 1
            u = atual['unidade']
            o = origem(n)
            mm, aaaa = texto[1].split('/')
            bid = (id_estavel('boleto_superlogica', contexto.condominio_id, self.codigo_relatorio, codigo)
                   if self.fonte_composta else id_estavel('boleto_superlogica', contexto.condominio_id, codigo))
            boletos.append(Boleto(id=bid, identificador=codigo, condominio_id=contexto.condominio_id, unidade_id=u.id,
                vencimento=vencimento, competencia=f'{aaaa}-{mm}', emissao=data_base,
                composicao=Composicao(total_original=v['principal'], itens=(ItemComposicao(
                    codigo='principal', valor=v['principal'], origem=o, descricao_original='Principal'),)),
                juros=v['juros'], multa=v['multa'], correcao=v['atualizacao'], origens=(o,)))
            notas.append(RessalvaLeitura(codigo='SL_LANCAMENTO_ORIGINAL', gravidade='informativo', registro_id=bid,
                origens=(o,), valores_originais=(json.dumps(dict(zip(cabecalho_colunas, texto)), ensure_ascii=False),)))
            if valores[2] != (data_base - vencimento).days:
                notas.append(RessalvaLeitura(codigo='SL_ATRASO_INFORMADO_DIVERGE_DA_DATA_BASE', gravidade='informativo',
                    registro_id=bid, origens=(o,), valores_originais=(texto[2],)))
        if not fechado:
            falha('FECHAMENTO_AUSENTE')
        if not boletos:
            falha('SEM_LANCAMENTOS')
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas.values()), boletos=tuple(boletos),
                            ressalvas=tuple(notas))

    @staticmethod
    def _dinheiro(valores, n, campos=MONETARIOS):
        if len(valores) != len(campos) or not all(DINHEIRO.fullmatch(c) for c in valores):
            falha('VALOR_INVALIDO', n)
        # Coluna ausente no layout impresso (ex.: sem "Atualiz.") vale zero.
        return dict(dict.fromkeys(MONETARIOS, Decimal(0)), **dict(zip(campos, map(dinheiro_brl, valores))))


def _endereco(texto):
    """Endereço do contato como impresso; não consulta CEP nem completa partes."""
    logradouro = ' '.join(texto[5].split())
    m = re.fullmatch(r'(.+?),\s*([0-9]+[A-Za-z]?|S/N)', logradouro, re.I)
    cep = texto[10] if re.fullmatch(r'[0-9]{5}-?[0-9]{3}', texto[10]) else ''
    return Endereco(logradouro=m[1] if m else logradouro, numero=m[2] if m else '', complemento=texto[6],
                    bairro=texto[7], cidade=texto[8], uf=texto[9] if re.fullmatch(r'[A-Z]{2}', texto[9]) else '',
                    cep=cep.replace('-', ''))


def _sem_ddd(texto):
    """Telefone de 8/9 dígitos só com separadores ("9999-9999", "9 9999-9999", "999999999")."""
    return bool(re.fullmatch(r'[0-9][0-9 \-]*[0-9]', texto)) and len(re.sub(r'\D', '', texto)) in (8, 9)


class LeitorSuperlogica045A:
    formato_id = FORMATO_CONTATOS

    def __init__(self, nome_impresso, codigo_relatorio, formato_unidade='numero_bloco', bloco_esperado=None,
                 fonte_composta=False, proprietario_no_grupo=False):
        self.nome_impresso, self.codigo_relatorio = nome_impresso, codigo_relatorio
        self.formato_unidade = _formato_unidade(formato_unidade)
        self.bloco_esperado, self.fonte_composta = bloco_esperado, fonte_composta
        self.proprietario_no_grupo = proprietario_no_grupo

    def ler(self, conteudo, *, contexto):
        ctx = ContextoSuperlogica(contexto, self.nome_impresso, self.codigo_relatorio)
        linhas = _planilha(conteudo, 'verificacao_superlogica_045a')
        digest = sha256(conteudo).hexdigest()
        _cabecalho(linhas, '045A', 'Contatos das unidades', ctx)
        cabecalho = tuple(_texto(v) for v in linhas[3]) if len(linhas) >= 4 else ()
        if cabecalho not in (CABECALHO_CONTATOS, CABECALHO_CONTATOS_SEM_ENDERECO) or any(_texto(v) for v in linhas[2]):
            falha('CABECALHO_INVALIDO', 4)
        # Posição de cada coluna do layout completo no impresso (ausente -> vazio).
        posicoes = [cabecalho.index(c) if c in cabecalho else None for c in CABECALHO_CONTATOS]
        com_endereco = cabecalho == CABECALHO_CONTATOS
        unidades, pessoas, notas, total_informado, registros = {}, [], [], None, 0
        grupo, ambiguas = None, {}
        for n, impressos in enumerate(linhas[4:], 5):
            valores = tuple(impressos[i] if i is not None and i < len(impressos) else None for i in posicoes)
            texto = tuple(_texto(v) for v in valores)
            if not any(texto):
                continue
            if total_informado is not None:
                falha('CONTEUDO_APOS_TOTAL', n)
            m = re.fullmatch(r'Total de Contatos: ([0-9]+)', texto[0])
            if m and not any(texto[1:]):
                total_informado = int(m[1])
                continue
            registros += 1
            o = Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                       leitor_versao=contexto.leitor_versao or FORMATO_CONTATOS + '@1', linha=n,
                       identificador=f'pasta1_A_O{n}')
            original = json.dumps({c: t for c, t, i in zip(CABECALHO_CONTATOS, texto, posicoes) if i is not None},
                                  ensure_ascii=False)
            if self.proprietario_no_grupo:
                # Unidade impressa somente na primeira linha do grupo; as seguintes a herdam.
                if texto[0]:
                    grupo = texto[0]
                elif grupo is not None:
                    texto = (grupo,) + texto[1:]
            u_m = re.fullmatch(FORMATOS_UNIDADE[self.formato_unidade], texto[0])
            if u_m is None or texto[2] != 'Proprietário' or not texto[1]:
                # Linha preservada e não associada: unidade/papel fora do padrão documentado.
                notas.append(RessalvaLeitura(codigo='SL_CONTATO_NAO_ASSOCIAVEL', gravidade='informativo', origens=(o,),
                                             valores_originais=(original,)))
                continue
            if self.bloco_esperado is not None and u_m[2] != self.bloco_esperado:
                falha('BLOCO_DIVERGENTE_DO_RELATORIO', n)
            u = unidade_canonica(u_m[2], u_m[1], contexto, o)
            if u.id in unidades and self.proprietario_no_grupo:
                ambiguas.setdefault(u.id, [unidades[u.id].origem]).append(o)
                notas.append(RessalvaLeitura(codigo='SL_CONTATO_NAO_ASSOCIAVEL', gravidade='informativo', origens=(o,),
                                             valores_originais=(original,)))
                continue
            if u.id in unidades:
                falha('CONTATO_UNIDADE_REPETIDA', n)
            unidades[u.id] = u
            documento = normalizar_documento(valores[11]) if texto[11] else None
            doc_origem = o.model_copy(update={'identificador': f'pasta1_L{n}'})
            if texto[11] and documento is None:
                notas.append(RessalvaLeitura(codigo='SL_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', registro_id=u.id,
                                             origens=(doc_origem,), valores_originais=(texto[11],)))
            # Anotação "(1)".."(9)" após o número (ordem do contato na fonte) não é dígito do telefone:
            # separada antes da segmentação e preservada na auditoria.
            brutos, anotados = [], []
            for t in texto[3:5]:
                m = ANOTACAO_TELEFONE.fullmatch(t)
                brutos.append(m[1] if m else t)
                if m:
                    anotados.append(t)
            if anotados:
                notas.append(RessalvaLeitura(codigo='SL_ANOTACAO_DE_TELEFONE_SEPARADA', gravidade='informativo',
                                             registro_id=u.id, origens=(o,), valores_originais=tuple(anotados)))
            telefones, pendentes = segmentar_telefones([t for t in brutos if t])
            # 8/9 dígitos sem DDD: DDD vazio, sem herdar código de outro contato.
            sem_ddd = [re.sub(r'\D', '', t) for t in pendentes if _sem_ddd(t)]
            pendentes = [t for t in pendentes if not _sem_ddd(t)]
            telefones += [d for d in sem_ddd if d not in telefones]
            if pendentes:
                notas.append(RessalvaLeitura(codigo='TELEFONE_INVALIDO_OU_SEM_DDD', registro_id=u.id, origens=(o,),
                                             valores_originais=tuple(pendentes)))
            emails, invalidos = segmentar_emails([re.sub(r'\s+', ';', texto[12])]) if texto[12] else ([], [])
            if len(telefones) > 5 or len(emails) > 3:
                notas.append(RessalvaLeitura(codigo='SL_CONTATOS_EXCEDENTES_PRESERVADOS', gravidade='informativo',
                    registro_id=u.id, origens=(o,), valores_originais=tuple(telefones[5:]) + tuple(emails[3:])))
            if invalidos:
                notas.append(RessalvaLeitura(codigo='EMAIL_NAO_SEGMENTADO', registro_id=u.id, origens=(o,),
                                             valores_originais=tuple(invalidos)))
            pessoas.append(Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(texto[1])), unidade_id=u.id,
                nome=' '.join(texto[1].split()), relacao_unidade=CONTATO_UNIDADE, origem=o,
                evidencias_documentais=(EvidenciaDocumento(documento=documento, origem=doc_origem),) if documento else (),
                contato=Contato(telefones=tuple(Telefone(ddd='' if len(d) < 10 else d[:2], numero=d if len(d) < 10 else d[2:])
                                                for d in telefones[:5]),
                                emails=tuple(e.lower() for e in emails[:3]),
                                **({'endereco': _endereco(texto)} if com_endereco else {}), origem=o)))
            notas.append(RessalvaLeitura(codigo='SL_CONTATO_ORIGINAL', gravidade='informativo', registro_id=u.id,
                                         origens=(o,), valores_originais=(original,)))
        if ambiguas:
            # Mais de um "Proprietário" no grupo: nenhum é escolhido por presunção.
            for uid, origens in ambiguas.items():
                del unidades[uid]
                notas.append(RessalvaLeitura(codigo='SL_PROPRIETARIOS_MULTIPLOS_NAO_ASSOCIADOS', gravidade='alerta',
                                             registro_id=uid, origens=tuple(origens)))
            pessoas = [p for p in pessoas if p.unidade_id not in ambiguas]
        if total_informado is None:
            falha('TOTAL_AUSENTE')
        if total_informado != registros:
            falha('TOTAL_DIVERGENTE')
        if not unidades:
            falha('CADASTRO_VAZIO')
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas), boletos=(), ressalvas=tuple(notas))
