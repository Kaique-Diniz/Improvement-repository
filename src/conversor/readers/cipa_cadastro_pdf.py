"""CIPA (PDF): "Relatorio de Condomino" — cadastro complementar por segmento.

Sem código do condomínio: cada registro traz a unidade e o nome do segmento impressos
("APT 1203 - 1A - Soho Residence - 0,25% - Login: ..."); a identidade do arquivo é o único
segmento presente em todos os registros, conferido com o perfil (nunca o nome do arquivo).

Registro (uma pessoa): "NOME - [id]" (o id pode quebrar para a linha seguinte), unidades
(uma por linha; as adicionais trazem "Login:" à esquerda), tipo "Fisica"/"Juridico", campos
"Rotulo : valor" (CPF / CGC, E-Mail, ...), seções Dados Complementares, Enderecos, Telefones
(tabela), Contatos (pessoas de contato, preservadas sem transferência) e E-mails (tabela com
status). Registros e tabelas continuam entre páginas. A variante só de contatos (sem tipo de
pessoa nem campos) é aceita pelo mesmo leitor.
"""
from hashlib import sha256
from io import BytesIO
import json
import re

from pypdf import PdfReader

from conversor.adapters.document_probe import LimitesSondagem
from conversor.domain.canonical import (Contato, Documento, EvidenciaDocumento, LoteCanonico, Origem, Pessoa,
                                        RessalvaLeitura, Unidade, documento_validado)
from conversor.domain.identity import chave_unidade
from .bbz_cadastro import _telefone, email_valido
from .cipa_pdf import _bloco_numero
from .text_support import ErroLeitura, id_estavel

FORMATO = 'cipa_relatorio_condomino_pdf_v1'
TITULO = 'Relatorio de Condomino'
X_NOME, X_LOGIN, X_UNIDADE, X_SECAO = 31.0, 54.0, 275.0, 53.0
UNIDADE = re.compile(r'(?P<unidade>\S.*?) - (?P<segmento>[^-]+?) - (?P<fracao>[0-9.]+,[0-9]+) ?%(?: - Login: ?(?P<login>[0-9]*))?')
CABECALHO = re.compile(r'(?P<nome>.*?)\s*-?\s*\[(?P<id>[0-9]+)\]')
SECOES = {'Dados Complementares': 'complementares', 'Enderecos': 'enderecos', 'Telefones': 'telefones',
          'Contatos': 'contatos', 'E-mails': 'emails'}
CABECALHOS_TABELA = {
    'telefones': (('Telefone', 'Tipo de Telefone', 'Descricao', 'ID'),),
    'emails': (('Status',), ('E-mail', 'Descricao'), ('E-mail', 'Descricao', 'Status')),
    'contatos': (('Nome', 'E-Mail', 'Situacao'),),
}
COLUNAS_TELEFONE = (('telefone', 53), ('tipo', 155), ('descricao', 296), ('id', 454))
COLUNAS_EMAIL = (('email', 53), ('descricao', 428), ('status', 545))
TOLERANCIA_X = 4


def falha(codigo, pagina=None):
    raise ErroLeitura('CIPA_CADASTRO_' + codigo, pagina=pagina)


def _paginas(conteudo):
    limites = LimitesSondagem()
    if not conteudo.startswith(b'%PDF-') or len(conteudo) > limites.bytes_arquivo:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        pdf = PdfReader(BytesIO(conteudo), strict=False)
        if pdf.is_encrypted or not pdf.pages:
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        if len(pdf.pages) > limites.paginas:
            raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
        paginas, caracteres = [], 0
        for pi, pagina in enumerate(pdf.pages, 1):
            stream = pagina.get_contents()
            if stream is not None and len(stream.get_data()) > limites.bytes_stream_pdf:
                raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
            partes = []

            def visitor(texto, cm, tm, font, size):
                t = ' '.join(texto.split())
                if t:
                    x = tm[4]*cm[0]+tm[5]*cm[2]+cm[4]
                    y = tm[4]*cm[1]+tm[5]*cm[3]+cm[5]
                    if x < 0 or y < 0:
                        raise ErroLeitura('CIPA_CADASTRO_GEOMETRIA_INCOMPATIVEL', pagina=pi)
                    partes.append((t, round(x, 1), round(y, 1)))
            caracteres += len(pagina.extract_text(visitor_text=visitor) or '')
            if caracteres > limites.caracteres:
                raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
            if pi == 1 and TITULO not in {p[0] for p in partes}:
                raise ErroLeitura('FORMATO_DESCONHECIDO')
            paginas.append(partes)
        return paginas
    except ErroLeitura:
        raise
    except Exception:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None


def _linhas(partes):
    linhas, grupo = [], []
    for p in sorted(partes, key=lambda p: (-p[2], p[1])):
        if grupo and grupo[0][2] - p[2] > 0.5:
            linhas.append(sorted(grupo, key=lambda q: q[1]))
            grupo = []
        grupo.append(p)
    if grupo:
        linhas.append(sorted(grupo, key=lambda q: q[1]))
    return linhas


def _rotulo(texto):
    return texto.endswith(' :') or texto in ('CGC :', 'CPF :')


def _campos(linha):
    """[(rótulo, valor)] de uma linha "Rotulo : valor  Rotulo : valor"."""
    campos, atual = [], None
    for t, _, _ in linha:
        if _rotulo(t):
            atual = [t[:-2].strip(), []]
            campos.append(atual)
        elif atual is None:
            return None
        else:
            atual[1].append(t)
    return [(r, ' '.join(v)) for r, v in campos]


def _celulas(linha, colunas, pagina):
    celulas = {}
    for t, x, _ in linha:
        nomes = [n for n, cx in colunas if abs(cx - x) <= TOLERANCIA_X]
        if len(nomes) != 1 or nomes[0] in celulas:
            falha('CELULA_FORA_DA_COLUNA', pagina)
        celulas[nomes[0]] = t
    return celulas


class FonteCadastroCipa:
    def __init__(self, conteudo):
        self.digest = sha256(conteudo).hexdigest()
        self.paginas = _paginas(conteudo)
        self.registros = self._ler()
        segmentos = {u['segmento'] for r in self.registros for u in r['unidades']}
        if len(segmentos) != 1:
            falha('SEGMENTOS_MISTURADOS' if segmentos else 'SEM_REGISTROS')
        self.segmento = segmentos.pop()

    def _ler(self):
        registros, atual = [], None
        for pi, partes in enumerate(self.paginas, 1):
            linhas = _linhas(partes)
            textos = [[p[0] for p in l] for l in linhas]
            # Moldura: "Pagina : n", "Data/Hora : ...", título; "Nome" só na primeira página.
            if [t for t in textos[:2]] != [['Pagina :', str(pi)], textos[1]] or textos[1][:1] != ['Data/Hora :']:
                falha('PAGINACAO_INCOMPLETA', pi)
            inicio = 2
            if textos[2] == [TITULO]:
                inicio = 3
            elif TITULO in textos[1]:
                pass
            else:
                falha('TITULO_AUSENTE', pi)
            if pi == 1:
                if textos[inicio] != ['Nome']:
                    falha('CABECALHO_AUSENTE', pi)
                inicio += 1
            for linha, t in zip(linhas[inicio:], textos[inicio:]):
                x0, y = linha[0][1], linha[0][2]
                if abs(x0 - X_NOME) < 1:
                    if atual is not None and atual['estado'] == 'cabecalho' and atual['id'] is None:
                        atual['nome_partes'].append(t[0])
                    else:
                        atual = {'nome_partes': [t[0]], 'id': None, 'unidades': [], 'tipo': None, 'campos': [],
                                 'enderecos': [], 'telefones': [], 'emails': [], 'contatos': [],
                                 'estado': 'cabecalho', 'secao': None, 'pagina': pi, 'y': y, 'paginas': {pi}}
                        registros.append(atual)
                    m = CABECALHO.fullmatch(' '.join(atual['nome_partes']))
                    if m:
                        atual['id'], atual['nome'] = m['id'], ' '.join(m['nome'].split())
                    if len(t) > 2 or (len(t) == 2 and abs(linha[1][1] - X_UNIDADE) > 1):
                        falha('CABECALHO_INVALIDO', pi)
                    if len(t) == 2:
                        self._unidade(atual, t[1], pi)
                    continue
                if atual is None:
                    falha('CONTEUDO_SEM_REGISTRO', pi)
                atual['paginas'].add(pi)
                if atual['estado'] == 'cabecalho':
                    if (len(t) == 2 and abs(x0 - X_LOGIN) < 1 and re.fullmatch(r'Login: ?[0-9]*', t[0])
                            and abs(linha[1][1] - X_UNIDADE) < 1):
                        self._unidade(atual, t[1], pi)
                        continue
                    if len(t) == 1 and abs(x0 - X_UNIDADE) < 1 and UNIDADE.fullmatch(t[0]):
                        self._unidade(atual, t[0], pi)  # unidade quebrada abaixo do nome
                        continue
                    if atual['id'] is None or not atual['unidades']:
                        falha('CABECALHO_INCOMPLETO', pi)
                    atual['estado'] = 'corpo'
                if t in (['Fisica'], ['Juridico']) and abs(x0 - X_SECAO) < 1:
                    # Física: logo após o cabeçalho; jurídica: após o primeiro "Dados Complementares".
                    if atual['tipo'] is not None or atual['campos']:
                        falha('TIPO_DE_PESSOA_FORA_DE_POSICAO', pi)
                    atual['tipo'], atual['secao'] = t[0], None
                    continue
                if t[0] in SECOES and len(t) == 1 and abs(x0 - X_SECAO) < 1:
                    if t[0] == 'Dados Complementares' and atual['secao'] == 'complementares':
                        continue  # título repetido pelo gerador
                    atual['secao'] = SECOES[t[0]]
                    atual['cabecalhos_vistos'] = 0
                    continue
                secao = atual['secao']
                if secao in CABECALHOS_TABELA:
                    if tuple(t) in CABECALHOS_TABELA[secao] or (secao == 'contatos' and t[:2] == ['Sexo', 'Data Nasc.']):
                        continue
                    if secao == 'telefones':
                        atual['telefones'].append(_celulas(linha, COLUNAS_TELEFONE, pi) | {'pagina': pi, 'y': y})
                    elif secao == 'emails':
                        atual['emails'].append(_celulas(linha, COLUNAS_EMAIL, pi) | {'pagina': pi, 'y': y})
                    else:
                        atual['contatos'].append({'textos': t, 'pagina': pi, 'y': y})
                    continue
                campos = _campos(linha)
                if campos is None:
                    if not atual['campos']:
                        falha('LINHA_NAO_RECONHECIDA', pi)
                    # Valor quebrado (ex.: observação longa): continua o último campo.
                    rotulo, valor = atual['campos'][-1][:2]
                    atual['campos'][-1] = (rotulo, f'{valor} {" ".join(t)}'.strip(), *atual['campos'][-1][2:])
                    continue
                for rotulo, valor in campos:
                    if secao == 'enderecos':
                        if rotulo == 'Tipo do Endereco':
                            atual['enderecos'].append({})
                        if not atual['enderecos']:
                            falha('ENDERECO_SEM_TIPO', pi)
                        atual['enderecos'][-1][rotulo] = valor
                    atual['campos'].append((rotulo, valor, secao or 'pessoa', pi, y))
        for r in registros:
            if r['id'] is None or not r['unidades']:
                falha('CABECALHO_INCOMPLETO', r['pagina'])
        ids = [r['id'] for r in registros]
        if len(ids) != len(set(ids)):
            falha('REGISTRO_REPETIDO')
        return registros

    @staticmethod
    def _unidade(atual, texto, pagina):
        m = UNIDADE.fullmatch(texto)
        if m is None:
            falha('UNIDADE_INVALIDA', pagina)
        atual['unidades'].append({'unidade': ' '.join(m['unidade'].split()), 'segmento': ' '.join(m['segmento'].split()),
                                  'fracao': m['fracao'], 'pagina': pagina})


def identificar(conteudo):
    """Nome do segmento impresso em todos os registros; FORMATO_DESCONHECIDO se outro PDF."""
    return FonteCadastroCipa(conteudo).segmento


def reconhecer(conteudo, perfis, *, escolha=None):
    """(perfil, código do segmento, formato) pelo segmento impresso nos registros."""
    segmento = identificar(conteudo)
    achados = [(p, s) for p in perfis.values() if p.get('familia') == 'cipa_pdf'
               for s in p.get('fontes_compostas', {}).get('segmentos', ())
               if ' '.join(s['nome_documentado'].split()).casefold() == segmento.casefold()]
    if len(achados) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil, s = achados[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    return (dict(perfil, identificacao_diagnostica='segmento_impresso_nos_registros_do_cadastro'),
            s['codigo_origem'], FORMATO)


def _emails(texto):
    return [e.lower() for e in re.split(r'[;,\s]+', texto or '') if email_valido(e)]


class LeitorCadastroCipa:
    """Uma pessoa por registro e unidade; associação ao financeiro fica na aplicação (nome + unidade)."""
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        fonte = FonteCadastroCipa(conteudo)

        def origem(pagina, y):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=fonte.digest,
                          leitor_versao=contexto.leitor_versao or FORMATO + '@1', pagina=pagina,
                          identificador=f'p{pagina}_y{int(round(y))}')

        unidades, pessoas, ressalvas = {}, [], []
        for r in fonte.registros:
            o = origem(r['pagina'], r['y'])
            campos = {rotulo: valor for rotulo, valor, secao, *_ in r['campos'] if secao == 'pessoa'}
            bruto = campos.get('CGC') if r['tipo'] == 'Juridico' else campos.get('CPF')
            documento = Documento(tipo='cnpj' if r['tipo'] == 'Juridico' else 'cpf', valor=bruto) if bruto else None
            telefones, alertas = [], []
            for t in r['telefones']:
                lidos, valido = _telefone(t.get('telefone', ''))
                telefones += lidos
                if not valido:
                    alertas.append('CIPA_CADASTRO_TELEFONE_NAO_SEGMENTADO')
            # E-mail principal do registro e, depois, os da tabela com status Ativo (Inativo nunca é usado).
            emails = _emails(campos.get('E-Mail')) + [e for x in r['emails'] if x.get('status') == 'Ativo'
                                                      for e in _emails(x.get('email'))]
            telefones, emails = list(dict.fromkeys(telefones)), list(dict.fromkeys(emails))
            ficha = {'id': r['id'], 'nome': r['nome'], 'tipo': r['tipo'], 'documento': bruto or '',
                     'unidades': [{k: u[k] for k in ('unidade', 'segmento', 'fracao')} for u in r['unidades']],
                     'email_principal': campos.get('E-Mail', ''),
                     'telefones': [{k: t.get(k, '') for k in ('telefone', 'tipo', 'descricao')} for t in r['telefones']],
                     'emails': [{k: e.get(k, '') for k in ('email', 'status')} for e in r['emails']],
                     'contatos_de_terceiros': len(r['contatos'])}
            for u in r['unidades']:
                bloco, numero = _bloco_numero(u['unidade'])
                chave = chave_unidade(bloco, numero)
                uid = id_estavel('uni_real', contexto.condominio_id, contexto.codigo_condominio, chave)
                unidades.setdefault(uid, Unidade(id=uid, condominio_id=contexto.condominio_id,
                    administradora_id=contexto.administradora_id, bloco_original=bloco, unidade_original=numero,
                    chave_normalizada=chave, normalizador_versao='cipa_identidade_textual@1',
                    origem=origem(u['pagina'], r['y'])))
                pid = id_estavel('pessoa_cipa', uid, r['id'])
                evidencias = (EvidenciaDocumento(documento=documento, origem=o, titular_id=pid),) if documento else ()
                pessoas.append(Pessoa(id=pid, unidade_id=uid, nome=r['nome'], relacao_unidade='condomino_no_cadastro_cipa',
                    documento=documento if documento and documento_validado(documento) else None,
                    documento_origem=o if documento and documento_validado(documento) else None,
                    evidencias_documentais=evidencias, origem=o,
                    contato=Contato(telefones=tuple(telefones[:5]), emails=tuple(emails[:3]), origem=o)))
                ressalvas.append(RessalvaLeitura(codigo='CIPA_CADASTRO_FICHA_ORIGINAL', gravidade='informativo',
                    registro_id=uid, origens=(o,), valores_originais=(json.dumps(ficha, ensure_ascii=False),)))
                if len(telefones) > 5 or len(emails) > 3:
                    ressalvas.append(RessalvaLeitura(codigo='CONTATOS_EXCEDENTES_PRESERVADOS', gravidade='informativo',
                                                     registro_id=uid, origens=(o,)))
                for codigo in sorted(set(alertas)):
                    ressalvas.append(RessalvaLeitura(codigo=codigo, registro_id=uid, origens=(o,)))
        ressalvas.append(RessalvaLeitura(codigo='CIPA_CADASTRO_IDENTIDADE_E_COMPLETUDE', gravidade='informativo',
            origens=(origem(1, 0),), valores_originais=(json.dumps({'formato': FORMATO, 'segmento': fonte.segmento,
                'registros': len(fonte.registros), 'unidades': len(unidades), 'paginas': len(fonte.paginas),
                'variante': 'completa' if any(r['tipo'] for r in fonte.registros) else 'somente_contatos'}),)))
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas), boletos=(), ressalvas=tuple(ressalvas))
