"""AlmahCondos em PDF: "RELATÓRIO DE INADIMPLÊNCIA" e "PROPRIETÁRIOS E LOCATÁRIOS".

Identidade: título do relatório, nome do condomínio impresso (filtro "Condomínio" na inadimplência; linha
NOME/CNPJ e filtro "Condomínios" no cadastro) e rodapé "Emitido em ... AlmahCondos" em todas as páginas.
Nome de arquivo nunca é usado; o emissor impresso no rodapé não é lido nem preservado.

Leitura geométrica e fechada (textos em negrito vêm duplicados com 0,3 pt de deslocamento e são
deduplicados). Na inadimplência, cada boleto ocupa até três linhas: tipo/documento/competência/vencimento/
valores/status; unidade, número do documento e mês de referência; "NN:" e parcela. Colunas: VL ORIG (valor
original), VL PAGTO (sempre zero: pagamento parcial não é suportado), MULTA, JUROS, VL TOTAL, ACORDO e STATUS.
Cada grupo termina num subtotal (quantidade e somas) e o relatório num TOTAL e em "N registro(s)
encontrado(s)"; tudo é conferido.

Tipos de boleto:
- APARTAMENTO "BL" com "REF. MÊS": valor original e competência impressos.
- APARTAMENTO "BC" com "REF. ACORDO" (parcela de acordo): lida com auditoria e alerta crítico, ficando
  retida para revisão (nenhuma regra de cobrança de acordo foi validada).
- AGRUPAMENTO: um boleto que reúne lançamentos de unidades (ex.: apartamento e vaga "VE-01"), listados logo
  abaixo com documento, competência, vencimento e valor próprios. Cada componente vira uma dívida da sua
  unidade (como nos templates do condomínio); a soma dos componentes tem de ser igual ao valor original do
  agrupamento. Multa e juros são do agrupamento e não são rateados: ficam na auditoria.

O relatório não traz o nome do devedor; ele vem do cadastro (aplicação). O cadastro lista, por unidade
("APARTAMENTO |0101", "APARTAMENTO |VE-01"), fração, dia de vencimento, proprietário com CPF/CNPJ, endereço,
telefone e e-mail, forma de envio, cargo, acesso e entrada; locatários vêm num bloco abaixo da unidade. Só
estrutura e preserva; a escolha do responsável fica na aplicação.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import re

from pypdf import PdfReader

from conversor.adapters.document_probe import SondadorLocal
from conversor.domain.canonical import (Boleto, Composicao, ItemComposicao, LoteCanonico, Origem, RessalvaLeitura,
                                        Telefone, Unidade)
from conversor.domain.identity import chave_unidade
from .brcondominio_pdf import PessoaUnidade, _fones
from .contact_segments import segmentar_emails
from .passaredo_cadastro import normalizar_documento
from .text_support import ContextoLeitura, ErroLeitura, id_estavel

FAMILIA = 'almah_pdf'
FORMATO = 'almah_relatorio_inadimplencia_pdf_v1'
FORMATO_CADASTRO = 'almah_proprietarios_locatarios_pdf_v1'
# Variantes do mesmo sistema (Hannover, 18/12/2026): inadimplência emitida com "Multas e Juros: Não" (sem as
# colunas MULTA e JUROS, boleto em duas linhas) e cadastro "PROPRIETÁRIOS" (sem locatários). O perfil declara a
# variante e o documento tem de confirmá-la pelo título, filtro e cabeçalho de colunas.
FORMATO_SEM_ENCARGOS = 'almah_relatorio_inadimplencia_sem_encargos_pdf_v1'
FORMATO_PROPRIETARIOS = 'almah_proprietarios_pdf_v1'
# Nebraska (18/12/2026): inadimplência emitida com "Correção Monetária: Sim" (coluna CORREÇÃO; documento,
# competência e parcela quebradas em até cinco linhas).
FORMATO_COM_CORRECAO = 'almah_relatorio_inadimplencia_com_correcao_pdf_v1'
FORMATO_UNIDADE_NA_LINHA = 'almah_relatorio_inadimplencia_unidade_na_linha_pdf_v1'
SISTEMA = 'AlmahCondos'
TITULOS = {'RELATÓRIO DE INADIMPLÊNCIA': 'inadimplencia', 'PROPRIETÁRIOS E LOCATÁRIOS': 'cadastro',
           'PROPRIETÁRIOS': 'cadastro'}
CABECALHO = ('CLI/UNID', 'DOC', 'COMPTO.', 'VENC', 'VL ORIG', 'VL', 'MULTA', 'JUROS', 'VL TOTAL', 'ACORDO', 'STATUS')
CABECALHO_COM_CORRECAO = ('CLI/UNID', 'DOC', 'COMPTO.', 'VENC', 'VL ORIG', 'VL', 'MULTA', 'JUROS', 'CORREÇÃO', 'VL TOTAL',
                          'ACORDO', 'STATUS')
CABECALHO_SEM_ENCARGOS = ('CLI/UNID', 'DOC', 'COMPTO.', 'VENC', 'VL ORIG', 'VL PAGTO', 'VL TOTAL', 'ACORDO', 'STATUS')
MONETARIAS = ('orig', 'pagto', 'multa', 'juros', 'total')
DINHEIRO = re.compile(r'[0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2}')
DATA = re.compile(r'[0-9]{2}/[0-9]{2}/[0-9]{4}')
EMITIDO = re.compile(r'Emitido em ([0-9]{2}/[0-9]{2}/[0-9]{4}) [0-9]{2}:[0-9]{2}\b')
PAGINACAO = re.compile(r'([0-9]+) de ([0-9]+)')
# Unidade impressa: número ("0101") ou texto curto com hífen ("VE-01", "VE-01M"), sempre preservado como texto.
UNIDADE = re.compile(r'[A-Z0-9]{1,6}(?:-[A-Z0-9]{1,6}){0,2}')  # "0101", "VE-01", "VE-01-M01"
TIPOS_TOPO = ('APARTAMENTO', 'AGRUPAMENTO')
STATUS_VENCIDO = 'Vencido'


def falha(codigo, pagina=None, linha=None):
    raise ErroLeitura('ALMAH_' + codigo, pagina=pagina, linha=linha)


def _dinheiro(texto, pagina=None):
    if not DINHEIRO.fullmatch(texto):
        falha('VALOR_INVALIDO', pagina)
    return Decimal(texto.replace('.', '').replace(',', '.'))


def _data(texto, pagina=None, codigo='DATA_INVALIDA'):
    try:
        return datetime.strptime(texto, '%d/%m/%Y').date()
    except (TypeError, ValueError):
        falha(codigo, pagina)


def _paginas(conteudo):
    """[(página, total, [(y, [(x, texto), ...]), ...])]: negrito duplicado removido, linhas por y (tolerância 1 pt)."""
    probe = SondadorLocal().sondar(conteudo, arquivo_id='verificacao_almah')
    if probe.tipo != 'pdf_texto' or probe.bloqueios or not probe.completo:
        falha('PDF_NAO_EXTRAIVEL')
    saida = []
    try:
        with BytesIO(conteudo) as stream:
            pdf = PdfReader(stream, strict=True)
            total = len(pdf.pages)
            for pi, page in enumerate(pdf.pages, 1):
                largura, altura = float(page.mediabox.width), float(page.mediabox.height)
                partes = []

                def visitor(text, cm, tm, font, size):
                    valor = text.replace('\r', '').replace('\n', '').strip()
                    if valor:
                        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                        if not (0 <= x < largura and 0 <= y <= altura):
                            falha('GEOMETRIA_INCOMPATIVEL', pi)
                        partes.append((x, y, valor))
                page.extract_text(visitor_text=visitor)
                unicos = []
                for x, y, t in sorted(partes, key=lambda p: (p[2], round(p[1], 1), p[0])):
                    # Negrito simulado: o mesmo texto repetido na mesma altura, até 0,5 pt à direita.
                    if unicos and unicos[-1][2] == t and abs(unicos[-1][1] - y) < 0.05 and 0 <= x - unicos[-1][0] <= 0.5:
                        continue
                    unicos.append((x, y, t))
                grupos = []
                for x, y, t in sorted(unicos, key=lambda p: (-p[1], p[0])):
                    if grupos and grupos[-1][0] - y <= 1.0:
                        grupos[-1][1].append((x, t))
                    else:
                        grupos.append((y, [(x, t)]))
                saida.append((pi, total, [(y, sorted(frs)) for y, frs in grupos]))
    except ErroLeitura:
        raise
    except Exception:
        falha('PDF_INVALIDO')
    return saida


def _texto(frs):
    return ' '.join(t for _, t in frs)


def _y_rodape(linhas):
    """Altura do rodapé: a linha "AlmahCondos" mais baixa da página (o corpo pode descer até perto dela)."""
    ys = [y for y, frs in linhas if y < 40.0 and any(t == SISTEMA for _, t in frs)]
    return min(ys) if ys else None


def _rodape(pi, total, linhas):
    """Data de emissão do rodapé (sem o emissor); confere sistema e paginação."""
    yr = _y_rodape(linhas)
    rodape = [frs for y, frs in linhas if yr is not None and abs(y - yr) <= 1.5]
    textos = [t for frs in rodape for _, t in frs]
    emitido = [EMITIDO.match(t) for t in textos if t.startswith('Emitido em')]
    paginacao = PAGINACAO.fullmatch(' '.join(t for t in textos if re.fullmatch(r'[0-9]+|de|[0-9]+ de [0-9]+', t)))
    if (len(emitido) != 1 or emitido[0] is None or SISTEMA not in textos or paginacao is None
            or (int(paginacao[1]), int(paginacao[2])) != (pi, total)):
        falha('RODAPE_INVALIDO', pi)
    return _data(emitido[0][1], pi, 'RODAPE_INVALIDO')


def identificar(conteudo):
    """(nome do condomínio impresso, papel) pela primeira página; não lê lançamentos."""
    try:
        pi, total, linhas = _paginas(conteudo)[0]
    except ErroLeitura:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None
    textos = [_texto(frs) for _, frs in linhas]
    papel = next((TITULOS[t] for t in textos if t in TITULOS), None)
    if papel is None or not any(t == SISTEMA for _, frs in linhas for _, t in frs):
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    _rodape(pi, total, linhas)
    return (_nome_inadimplencia(linhas, pi) if papel == 'inadimplencia' else _nome_cadastro(linhas, pi)), papel


def eh_almah(conteudo):
    if not conteudo.startswith(b'%PDF-'):
        return None
    try:
        return identificar(conteudo)
    except ErroLeitura:
        return None


def _nome_inadimplencia(linhas, pi):
    for _, frs in linhas:
        if frs and frs[0][1] == 'Condomínio' and frs[0][0] < 100:
            nome = ' '.join(t for x, t in frs if 100 <= x < 300)
            if nome:
                return nome
    falha('CONDOMINIO_NAO_IMPRESSO', pi)


def _nome_cadastro(linhas, pi):
    filtro = cabecalho = None
    for i, (_, frs) in enumerate(linhas):
        if frs and frs[0][1] == 'Condomínios':
            filtro = ' '.join(t for x, t in frs[1:])
        if frs and [t for _, t in frs][:2] == ['NOME', 'CNPJ'] and i + 1 < len(linhas):
            cabecalho = linhas[i + 1][1][0][1]
    if not filtro or filtro != cabecalho:
        falha('CONDOMINIO_NAO_IMPRESSO', pi)
    return filtro


# ---------------------------------------------------------------- inadimplência

def _zonas(cabecalho, pi):
    marcas = [(x, t) for x, t in cabecalho]
    if tuple(t for _, t in marcas) != CABECALHO:
        falha('CABECALHO_DE_COLUNAS_INVALIDO', pi)
    x = dict((t, xx) for xx, t in marcas)
    # Colunas de texto alinhadas à esquerda do rótulo; valores monetários centrados/à direita: pontos médios.
    limites = [('cli', x['DOC'] - 2), ('doc', x['COMPTO.'] - 2), ('comp', x['VENC'] - 2),
               ('venc', (x['VENC'] + x['VL ORIG']) / 2), ('orig', (x['VL ORIG'] + x['VL']) / 2),
               ('pagto', (x['VL'] + x['MULTA']) / 2), ('multa', (x['MULTA'] + x['JUROS']) / 2),
               ('juros', (x['JUROS'] + x['VL TOTAL']) / 2), ('total', (x['VL TOTAL'] + x['ACORDO']) / 2),
               ('acordo', (x['ACORDO'] + x['STATUS']) / 2), ('status', 10_000.0)]
    return limites


def _campos(frs, limites):
    campos = {}
    for x, t in frs:
        zona = next(nome for nome, limite in limites if x < limite)
        campos.setdefault(zona, []).append((x, t))
    return campos


def _so(campos, zona):
    valores = [t for _, t in campos.get(zona, ())]
    return valores[0] if len(valores) == 1 else (None if not valores else '\x00')


def _filtro_encargos(linhas):
    return next((frs[1][1] for _, frs in linhas if len(frs) > 1 and frs[0][1] == 'Multas e Juros'), None)


def _admin(linhas, titulo):
    """Cabeçalho da administradora (linhas acima do título da 1ª página), repetido no topo das demais."""
    y_titulo = next((y for y, frs in linhas if _texto(frs) == titulo), None)
    return [_texto(frs) for y, frs in linhas if y_titulo is not None and y > y_titulo + 0.5]


class LeitorAlmahInadimplencia:
    formato_id = FORMATO
    monetarias = MONETARIAS
    max_linhas = 3

    def __init__(self, nome_impresso):
        self.nome_impresso = nome_impresso

    def ler(self, conteudo, *, contexto):
        paginas = _paginas(conteudo)
        digest = sha256(conteudo).hexdigest()
        emissao = corte = None
        registros, atual, grupo, subtotais, total_geral, rodape_registros, rodape_unidades = [], None, [], [], None, None, None
        for pi, total_paginas, linhas in paginas:
            data = _rodape(pi, total_paginas, linhas)
            if emissao not in (None, data):
                falha('EMISSAO_DIVERGENTE', pi)
            emissao = data
            textos = [_texto(frs) for _, frs in linhas]
            if pi == 1:
                if 'RELATÓRIO DE INADIMPLÊNCIA' not in textos:
                    falha('FORMATO_DESCONHECIDO', pi)
                if _nome_inadimplencia(linhas, pi) != self.nome_impresso:
                    falha('IDENTIDADE_DIVERGENTE', pi)
                if _filtro_encargos(linhas) != 'Sim':
                    falha('FILTRO_DE_ENCARGOS_INCOMPATIVEL', pi)
                admin = _admin(linhas, 'RELATÓRIO DE INADIMPLÊNCIA')
                for _, frs in linhas:
                    if frs and frs[0][1] == 'Boletos em' and len(frs) > 1 and DATA.fullmatch(frs[1][1]):
                        corte = _data(frs[1][1], pi)
            inicio = next((i for i, (_, frs) in enumerate(linhas) if frs and frs[0][1] == 'CLI/UNID'), None)
            if inicio is None and pi > 1 and [_texto(frs) for _, frs in linhas[:len(admin)]] == admin:
                # Página seguinte sem cabeçalho de colunas: só o cabeçalho da administradora, colunas da anterior.
                corpo = linhas[len(admin):]
            else:
                if inicio is None or inicio + 1 >= len(linhas) or _texto(linhas[inicio + 1][1]) != 'PAGTO':
                    falha('CABECALHO_DE_COLUNAS_INVALIDO', pi)
                limites = _zonas(linhas[inicio][1], pi)
                corpo = linhas[inicio + 2:]
            for n, (y, frs) in enumerate(corpo, 1):
                if y <= _y_rodape(linhas) + 1.5:
                    break
                texto = _texto(frs)
                o = Origem(arquivo_id=contexto.arquivo_id, sha256=digest, pagina=pi,
                           leitor_versao=contexto.leitor_versao or self.formato_id + '@1', linha=n,
                           identificador=f'pagina{pi}_linha{n}', data_fonte=emissao)
                if m := re.fullmatch(r'([0-9]+) registro\(s\) encontrado\(s\)', texto):
                    rodape_registros = int(m[1])
                    continue
                if re.fullmatch(r'[0-9]+ Unidade\(s\) Inadimplente\(s\) \([0-9]+,[0-9]{2} %\)', texto):
                    rodape_unidades = texto
                    continue
                if total_geral is not None or rodape_registros is not None:
                    falha('CONTEUDO_APOS_TOTAL', pi, n)
                c = _campos(frs, limites)
                if _so(c, 'venc') == 'TOTAL':
                    total_geral = self._somas(c, pi)
                    continue
                if (set(c) <= {'venc', *MONETARIAS} and _so(c, 'venc') and re.fullmatch(r'[0-9]+', _so(c, 'venc'))):
                    subtotais.append((int(_so(c, 'venc')), self._somas(c, pi), list(grupo), o))
                    grupo, atual = [], None
                    continue
                if inicio_registro := self._inicio(c):
                    tipo, componente, impressa = inicio_registro
                    venc = _so(c, 'venc')
                    if not venc or not DATA.fullmatch(venc):
                        falha('LINHA_NAO_RECONHECIDA', pi, n)
                    atual = {'tipo': tipo, 'componente': componente, 'doc_tipo': _so(c, 'doc'),
                             'comp_rotulo': _so(c, 'comp'), 'vencimento': _data(venc, pi, 'VENCIMENTO_INVALIDO'),
                             'valores': {k: _so(c, k) for k in MONETARIAS if k in c},
                             'acordo': _so(c, 'acordo'), 'status': _so(c, 'status'),
                             'linhas': [{k: [t for _, t in v] for k, v in c.items()}], 'origem': o, 'pagina': pi, 'linha': n,
                             'unidade_impressa': impressa}
                    if impressa is not None:
                        atual['linhas'][0].pop('cli')
                    if componente:
                        if not registros or registros[-1]['tipo'] != 'AGRUPAMENTO' or registros[-1] is not grupo[-1]:
                            falha('COMPONENTE_FORA_DE_AGRUPAMENTO', pi, n)
                        registros[-1].setdefault('componentes', []).append(atual)
                    else:
                        registros.append(atual)
                        grupo.append(atual)
                    continue
                if atual is None:
                    falha('LINHA_NAO_RECONHECIDA', pi, n)
                atual['linhas'].append({k: [t for _, t in v] for k, v in c.items()})
                if len(atual['linhas']) > self.max_linhas:
                    falha('LINHA_NAO_RECONHECIDA', pi, n)
        if emissao is None or total_geral is None or rodape_registros is None:
            falha('TOTAL_AUSENTE')
        if grupo:
            falha('GRUPO_SEM_SUBTOTAL')
        itens = [self._interpretar(r) for r in registros]
        for qtd, somas, membros, o in subtotais:
            if qtd != len(membros) or somas != self._soma_itens([itens[registros.index(m)] for m in membros]):
                falha('SUBTOTAL_DIVERGENTE', o.pagina, o.linha)
        if total_geral != self._soma_itens(itens):
            falha('TOTAL_DIVERGENTE')
        if rodape_registros != len(itens):
            falha('CONTAGEM_DE_REGISTROS_DIVERGENTE')
        documentos = [d for i in itens for d in [i['documento'], *(k['documento'] for k in i['componentes'])]]
        if len(set(documentos)) != len(documentos):
            falha('DOCUMENTO_REPETIDO')
        return self._lote(itens, contexto, digest, emissao, corte, rodape_unidades)

    @staticmethod
    def _inicio(c):
        """(tipo, é componente, unidade impressa na linha) quando a linha abre um registro."""
        tipo = _so(c, 'cli')
        if tipo in TIPOS_TOPO:
            # Componente de agrupamento: tipo recuado (x ~52) em relação ao boleto (x ~46).
            return tipo, c['cli'][0][0] > 50.0, None
        return None

    def _somas(self, c, pi):
        if any(len(c.get(k, ())) != 1 for k in self.monetarias):
            falha('TOTAL_INVALIDO', pi)
        return {k: _dinheiro(c[k][0][1], pi) for k in self.monetarias}

    def _soma_itens(self, itens):
        return {k: sum((i['valores'][k] for i in itens), Decimal(0)) for k in self.monetarias}

    @staticmethod
    def _interpretar(r):
        pi, n = r['pagina'], r['linha']
        segunda = r['linhas'][1] if len(r['linhas']) > 1 else {}
        terceira = r['linhas'][2] if len(r['linhas']) > 2 else {}
        quarta = r['linhas'][3] if len(r['linhas']) > 3 else {}
        unico = lambda d, k: d.get(k, [None])[0] if len(d.get(k, [])) <= 1 else '\x00'
        documento = unico(segunda, 'doc')
        if (r['tipo'] not in (*TIPOS_TOPO, 'UNIDADE') or r['doc_tipo'] not in ('BL', 'BC') or not documento
                or not re.fullmatch(r'[0-9]{4,10}', documento)):
            falha('BOLETO_INVALIDO', pi, n)
        if set(r['valores']) != set(MONETARIAS) or r['status'] != STATUS_VENCIDO:
            falha('BOLETO_INCOMPLETO_OU_STATUS_NAO_SUPORTADO', pi, n)
        valores = {k: _dinheiro(v, pi) for k, v in r['valores'].items()}
        if valores['pagto'] != 0:
            falha('BOLETO_COM_PAGAMENTO_NAO_SUPORTADO', pi, n)
        if valores['orig'] <= 0 or valores['orig'] + valores['multa'] + valores['juros'] != valores['total']:
            falha('TOTAL_DO_BOLETO_DIVERGENTE', pi, n)
        acordo = r['comp_rotulo'] == 'REF. ACORDO'
        if acordo != (r['doc_tipo'] == 'BC') or r['comp_rotulo'] not in ('REF. MÊS', 'REF. ACORDO'):
            falha('BOLETO_INVALIDO', pi, n)
        comp2, comp3 = unico(segunda, 'comp'), unico(terceira, 'comp')
        nn = unico(terceira, 'doc')
        if r.get('unidade_impressa') is not None and r['tipo'] == 'UNIDADE':
            # Unidade na linha do boleto: "NN:" na terceira linha e o número na quarta, sozinho.
            if nn != 'NN:' or set(quarta) != {'doc'} or not unico(quarta, 'doc'):
                falha('BOLETO_INVALIDO', pi, n)
            nn = 'NN: ' + unico(quarta, 'doc')
        elif quarta:
            falha('BOLETO_INVALIDO', pi, n)
        original = {'tipo': r['tipo'], 'documento_tipo': r['doc_tipo'], 'documento': documento, 'nn': nn,
                    'referencia': r['comp_rotulo'], 'referencia_valor': comp2, 'parcela': comp3,
                    'vencimento': r['vencimento'].isoformat(), 'status': r['status'],
                    'status_complemento': unico(segunda, 'status'), 'acordo': r['acordo'],
                    **{k: str(v) for k, v in valores.items()}}
        competencia = None
        if acordo:
            if not comp2 or not re.fullmatch(r'[0-9]{1,10} Parc:', comp2) or not comp3 or not re.fullmatch(r'[0-9]{2}/[0-9]{2}', comp3):
                falha('ACORDO_INVALIDO', pi, n)
        else:
            if not comp2 or not re.fullmatch(r'(0[1-9]|1[0-2])/[0-9]{4}', comp2):
                falha('COMPETENCIA_INVALIDA', pi, n)
            competencia = f'{comp2[3:]}-{comp2[:2]}'
        componentes = []
        if r['tipo'] == 'AGRUPAMENTO':
            if unico(segunda, 'cli') or acordo or not r.get('componentes') or terceira:
                falha('AGRUPAMENTO_INVALIDO', pi, n)
            for k in r['componentes']:
                kpi, kn = k['pagina'], k['linha']
                k2 = k['linhas'][1] if len(k['linhas']) == 2 else falha('COMPONENTE_INVALIDO', kpi, kn)
                unidade, doc, comp = unico(k2, 'cli'), unico(k2, 'doc'), unico(k2, 'comp')
                if k.get('unidade_impressa') is not None:
                    # Unidade impressa na linha do componente; a segunda linha não traz unidade.
                    unidade = '\x00' if unidade else '|' + k['unidade_impressa']
                if (k['doc_tipo'] != 'BL' or k['comp_rotulo'] != 'REF. MÊS' or set(k['valores']) != {'orig'}
                        or k['status'] or k['acordo'] or not unidade or not unidade.startswith('|')
                        or not UNIDADE.fullmatch(unidade[1:]) or not doc or not re.fullmatch(r'[0-9]{4,10}', doc)
                        or not comp or not re.fullmatch(r'(0[1-9]|1[0-2])/[0-9]{4}', comp)):
                    falha('COMPONENTE_INVALIDO', kpi, kn)
                if k['vencimento'] != r['vencimento']:
                    falha('COMPONENTE_COM_VENCIMENTO_DIVERGENTE', kpi, kn)
                componentes.append({'unidade': unidade[1:], 'documento': doc, 'competencia': f'{comp[3:]}-{comp[:2]}',
                                    'vencimento': k['vencimento'], 'valor': _dinheiro(k['valores']['orig'], kpi),
                                    'origem': k['origem'], 'original': {'unidade': unidade, 'documento_tipo': k['doc_tipo'],
                                        'documento': doc, 'referencia': k['comp_rotulo'], 'referencia_valor': comp,
                                        'vencimento': k['vencimento'].isoformat(), 'orig': k['valores']['orig']}})
            if sum((k['valor'] for k in componentes), Decimal(0)) != valores['orig']:
                falha('AGRUPAMENTO_COM_SOMA_DIVERGENTE', pi, n)
            unidade = None
        else:
            if r.get('componentes'):
                falha('COMPONENTE_FORA_DE_AGRUPAMENTO', pi, n)
            unidade = unico(segunda, 'cli')
            if r.get('unidade_impressa') is not None:
                unidade = '\x00' if unidade else r['unidade_impressa']
            if not unidade or not UNIDADE.fullmatch(unidade) or not nn or not re.fullmatch(r'NN: [0-9]{1,12}', nn):
                falha('BOLETO_INVALIDO', pi, n)
            if not acordo and (not comp3 or not re.fullmatch(r'Parc: [0-9]{2}/[0-9]{2}', comp3)):
                falha('BOLETO_INVALIDO', pi, n)
        return {'tipo': r['tipo'], 'acordo': acordo, 'unidade': unidade, 'documento': documento,
                'competencia': competencia, 'vencimento': r['vencimento'], 'valores': valores,
                'origem': r['origem'], 'original': original, 'componentes': componentes}

    def _lote(self, itens, contexto, digest, emissao, corte, rodape_unidades):
        unidades, boletos, notas = {}, [], []

        def unidade(texto, origem):
            if texto not in unidades:
                chave = chave_unidade('', texto)
                unidades[texto] = Unidade(id=id_estavel('uni_real', contexto.condominio_id, chave),
                    condominio_id=contexto.condominio_id, administradora_id=contexto.administradora_id,
                    bloco_original='', unidade_original=texto, chave_normalizada=chave,
                    normalizador_versao='almah_identidade_textual@1', origem=origem)
            return unidades[texto]

        def boleto(u, documento, vencimento, competencia, valor, multa, juros, origem, descricao, correcao=None):
            bid = id_estavel('boleto_almah', contexto.condominio_id, documento)
            boletos.append(Boleto(id=bid, identificador=documento, condominio_id=contexto.condominio_id,
                unidade_id=u.id, vencimento=vencimento, competencia=competencia, emissao=None,
                composicao=Composicao(total_original=valor, itens=(ItemComposicao(
                    codigo='valor_original', valor=valor, origem=origem, descricao_original=descricao),)),
                multa=multa, juros=juros, correcao=correcao, origens=(origem,)))
            return bid

        for i in itens:
            o, v = i['origem'], i['valores']
            if i['tipo'] == 'AGRUPAMENTO':
                for k in i['componentes']:
                    u = unidade(k['unidade'], k['origem'])
                    bid = boleto(u, k['documento'], k['vencimento'], k['competencia'], k['valor'], None, None,
                                 k['origem'], 'VL ORIG (componente de agrupamento)')
                    notas.append(RessalvaLeitura(codigo='ALMAH_COMPONENTE_DE_AGRUPAMENTO', gravidade='informativo',
                        registro_id=bid, origens=(k['origem'], o), valores_originais=(json.dumps(
                            {'componente': k['original'], 'agrupamento': i['original'],
                             'encargos_do_agrupamento_nao_rateados': True}, ensure_ascii=False),)))
                continue
            u = unidade(i['unidade'], o)
            bid = boleto(u, i['documento'], i['vencimento'], i['competencia'], v['orig'], v.get('multa'), v.get('juros'),
                         o, 'VL ORIG', v.get('correcao'))
            notas.append(RessalvaLeitura(codigo='ALMAH_BOLETO_ORIGINAL', gravidade='informativo', registro_id=bid,
                origens=(o,), valores_originais=(json.dumps(dict(i['original'], unidade=i['unidade']), ensure_ascii=False),)))
            if i.get('sem_referencia'):
                notas.append(RessalvaLeitura(codigo='ALMAH_BOLETO_SEM_REFERENCIA_IMPRESSA', gravidade='informativo',
                    registro_id=bid, origens=(o,), valores_originais=(i['original']['referencia'],)))
            if i.get('bc_sem_acordo'):
                notas.append(RessalvaLeitura(codigo='ALMAH_DOCUMENTO_BC_SEM_ACORDO_RETIDO', gravidade='critico',
                    registro_id=bid, origens=(o,), valores_originais=(json.dumps(
                        {k: i['original'][k] for k in ('documento_tipo', 'documento', 'referencia')}, ensure_ascii=False),)))
            if i['acordo']:
                notas.append(RessalvaLeitura(codigo='ALMAH_PARCELA_DE_ACORDO_RETIDA', gravidade='critico',
                    registro_id=bid, origens=(o,), valores_originais=(json.dumps(
                        {k: i['original'][k] for k in ('documento', 'referencia_valor', 'parcela', 'status_complemento')},
                        ensure_ascii=False),)))
        if not boletos:
            falha('SEM_BOLETOS')
        notas.append(RessalvaLeitura(codigo='ALMAH_FECHAMENTO_RECONCILIADO', gravidade='informativo',
            origens=(itens[-1]['origem'],), valores_originais=(json.dumps(
                {'registros': len(itens), 'emissao': emissao.isoformat(),
                 'boletos_em_atraso_ate': corte.isoformat() if corte else None, 'rodape_unidades': rodape_unidades,
                 **{k: str(sum((i['valores'][k] for i in itens), Decimal(0))) for k in self.monetarias}}, ensure_ascii=False),)))
        return LoteCanonico(unidades=tuple(unidades.values()), boletos=tuple(boletos), ressalvas=tuple(notas))


class LeitorAlmahInadimplenciaSemEncargos(LeitorAlmahInadimplencia):
    """Relatório emitido com "Multas e Juros: Não": sem colunas MULTA/JUROS, multa e juros ausentes (não zero).

    Boleto em duas linhas: unidade | "BL nnnn" "NN:" | "REF. MÊS MM/AAAA" | vencimento | VL ORIG | VL PAGTO |
    VL TOTAL | status; e nosso número | "Parc: nn/nn". Só boleto "BL" com "REF. MÊS" é suportado nesta variante
    (agrupamento, acordo ou tipo impresso falham fechado até haver exemplo real). Páginas seguintes repetem só o
    cabeçalho da administradora, conferido com o da 1ª página.
    """
    formato_id = FORMATO_SEM_ENCARGOS
    monetarias = ('orig', 'pagto', 'total')

    def ler(self, conteudo, *, contexto):
        paginas = _paginas(conteudo)
        digest = sha256(conteudo).hexdigest()
        emissao = corte = limites = admin = None
        registros, grupo, subtotais, total_geral, rodape_registros, rodape_unidades = [], [], [], None, None, None
        for pi, total_paginas, linhas in paginas:
            data = _rodape(pi, total_paginas, linhas)
            if emissao not in (None, data):
                falha('EMISSAO_DIVERGENTE', pi)
            emissao = data
            if pi == 1:
                if 'RELATÓRIO DE INADIMPLÊNCIA' not in [_texto(frs) for _, frs in linhas]:
                    falha('FORMATO_DESCONHECIDO', pi)
                if _nome_inadimplencia(linhas, pi) != self.nome_impresso:
                    falha('IDENTIDADE_DIVERGENTE', pi)
                if _filtro_encargos(linhas) != 'Não':
                    falha('FILTRO_DE_ENCARGOS_INCOMPATIVEL', pi)
                admin = _admin(linhas, 'RELATÓRIO DE INADIMPLÊNCIA')
                for _, frs in linhas:
                    if frs and frs[0][1] == 'Boletos em' and len(frs) > 1 and DATA.fullmatch(frs[1][1]):
                        corte = _data(frs[1][1], pi)
                inicio = next((i for i, (_, frs) in enumerate(linhas) if frs and frs[0][1] == 'CLI/UNID'), None)
                if inicio is None or tuple(t for _, t in linhas[inicio][1]) != CABECALHO_SEM_ENCARGOS:
                    falha('CABECALHO_DE_COLUNAS_INVALIDO', pi)
                x = {t: xx for xx, t in linhas[inicio][1]}
                limites = [('cli', x['DOC'] - 2), ('doc', x['COMPTO.'] - 2), ('comp', x['VENC'] - 2),
                           ('venc', (x['VENC'] + x['VL ORIG']) / 2), ('orig', (x['VL ORIG'] + x['VL PAGTO']) / 2),
                           ('pagto', (x['VL PAGTO'] + x['VL TOTAL']) / 2), ('total', (x['VL TOTAL'] + x['ACORDO']) / 2),
                           ('acordo', (x['ACORDO'] + x['STATUS']) / 2), ('status', 10_000.0)]
                corpo = linhas[inicio + 1:]
            else:
                if [_texto(frs) for _, frs in linhas[:len(admin)]] != admin or any(
                        frs and frs[0][1] == 'CLI/UNID' for _, frs in linhas):
                    falha('CABECALHO_DE_PAGINA_INVALIDO', pi)
                corpo = linhas[len(admin):]
            for n, (y, frs) in enumerate(corpo, 1):
                if y <= _y_rodape(linhas) + 1.5:
                    break
                texto = _texto(frs)
                o = Origem(arquivo_id=contexto.arquivo_id, sha256=digest, pagina=pi,
                           leitor_versao=contexto.leitor_versao or self.formato_id + '@1', linha=n,
                           identificador=f'pagina{pi}_linha{n}', data_fonte=emissao)
                if m := re.fullmatch(r'([0-9]+) registro\(s\) encontrado\(s\)', texto):
                    rodape_registros = int(m[1])
                    continue
                if re.fullmatch(r'[0-9]+ Unidade\(s\) Inadimplente\(s\) \([0-9]+,[0-9]{2} %\)', texto):
                    rodape_unidades = texto
                    continue
                if total_geral is not None or rodape_registros is not None:
                    falha('CONTEUDO_APOS_TOTAL', pi, n)
                c = _campos(frs, limites)
                if _so(c, 'venc') == 'TOTAL' and set(c) == {'venc', *self.monetarias}:
                    total_geral = self._somas(c, pi)
                    continue
                if set(c) == {'venc', *self.monetarias} and re.fullmatch(r'[0-9]+', _so(c, 'venc') or ''):
                    subtotais.append((int(_so(c, 'venc')), self._somas(c, pi), list(grupo), o))
                    grupo = []
                    continue
                if 'cli' in c:
                    registro = {'linhas': [c], 'origem': o, 'pagina': pi, 'linha': n}
                    registros.append(registro)
                    grupo.append(registro)
                    continue
                if not registros or len(registros[-1]['linhas']) != 1 or registros[-1] is not (grupo or [None])[-1]:
                    falha('LINHA_NAO_RECONHECIDA', pi, n)
                registros[-1]['linhas'].append(c)
        if emissao is None or total_geral is None or rodape_registros is None:
            falha('TOTAL_AUSENTE')
        if grupo:
            falha('GRUPO_SEM_SUBTOTAL')
        itens = [self._interpretar_compacto(r) for r in registros]
        for qtd, somas, membros, o in subtotais:
            if qtd != len(membros) or somas != self._soma_itens([itens[registros.index(m)] for m in membros]):
                falha('SUBTOTAL_DIVERGENTE', o.pagina, o.linha)
        if total_geral != self._soma_itens(itens):
            falha('TOTAL_DIVERGENTE')
        if rodape_registros != len(itens):
            falha('CONTAGEM_DE_REGISTROS_DIVERGENTE')
        documentos = [i['documento'] for i in itens]
        if len(set(documentos)) != len(documentos):
            falha('DOCUMENTO_REPETIDO')
        return self._lote(itens, contexto, digest, emissao, corte, rodape_unidades)

    def _interpretar_compacto(self, r):
        """Juntando os textos de cada coluna nas duas linhas: "BL nnnn NN: nnnn" e, na competência, "REF. MÊS
        MM/AAAA Parc: nn/nn", "REF. ACORDO nnnn Parc: nn/nn" (status "Vencido Acordo") ou só "Parc: nn/nn" (boleto
        sem referência impressa: competência ausente, preservada como tal)."""
        pi, n = r['pagina'], r['linha']
        if len(r['linhas']) != 2:
            falha('BOLETO_INCOMPLETO', pi, n)
        um = {k: [t for _, t in v] for k, v in r['linhas'][0].items()}
        juntos = {}
        for c in r['linhas']:
            for k, v in c.items():
                juntos.setdefault(k, []).extend(t for _, t in v)
        texto = {k: ' '.join(v) for k, v in juntos.items()}
        if (set(um) != {'cli', 'doc', 'comp', 'venc', *self.monetarias, 'status'} or set(juntos) != set(um)
                or any(len(um[k]) != 1 for k in ('cli', 'venc', *self.monetarias))):
            falha('BOLETO_NAO_SUPORTADO_SEM_ENCARGOS', pi, n)
        unidade = um['cli'][0]
        md = re.fullmatch(r'BL ([0-9]{4,10}) NN: ([0-9]{1,24})', texto['doc'])
        mc = re.fullmatch(r'REF\. MÊS ((0[1-9]|1[0-2])/([0-9]{4})) (Parc: [0-9]{2}/[0-9]{2})', texto['comp'])
        ma = re.fullmatch(r'REF\. ACORDO ([0-9]{1,10}) (Parc: [0-9]{2}/[0-9]{2})', texto['comp'])
        ms = re.fullmatch(r'(Parc: [0-9]{2}/[0-9]{2})', texto['comp'])
        if not UNIDADE.fullmatch(unidade) or not md or not (mc or ma or ms):
            falha('BOLETO_NAO_SUPORTADO_SEM_ENCARGOS', pi, n)
        acordo = ma is not None
        if texto['status'] != STATUS_VENCIDO + (' Acordo' if acordo else '') or not DATA.fullmatch(um['venc'][0]):
            falha('BOLETO_INCOMPLETO_OU_STATUS_NAO_SUPORTADO', pi, n)
        valores = {k: _dinheiro(um[k][0], pi) for k in self.monetarias}
        if valores['pagto'] != 0:
            falha('BOLETO_COM_PAGAMENTO_NAO_SUPORTADO', pi, n)
        if valores['orig'] <= 0 or valores['total'] != valores['orig']:
            falha('TOTAL_DO_BOLETO_DIVERGENTE', pi, n)
        vencimento = _data(um['venc'][0], pi, 'VENCIMENTO_INVALIDO')
        parcela = (mc or ma)[4 if mc else 2] if (mc or ma) else ms[1]
        original = {'unidade': unidade, 'documento_tipo': 'BL', 'documento': md[1], 'nn': md[2],
                    'referencia': texto['comp'], 'referencia_valor': texto['comp'], 'parcela': parcela,
                    'vencimento': vencimento.isoformat(), 'status': texto['status'],
                    'status_complemento': 'Acordo' if acordo else None, **{k: str(v) for k, v in valores.items()},
                    'multa_e_juros': 'nao_emitidos_no_relatorio'}
        return {'tipo': 'APARTAMENTO', 'acordo': acordo, 'sem_referencia': ms is not None, 'unidade': unidade,
                'documento': md[1], 'competencia': f'{mc[3]}-{mc[2]}' if mc else None, 'vencimento': vencimento,
                'valores': valores, 'origem': r['origem'], 'original': original, 'componentes': []}

class LeitorAlmahInadimplenciaUnidadeNaLinha(LeitorAlmahInadimplencia):
    """Com encargos, sem o rótulo APARTAMENTO (Square Residence, 18/12/2026).

    A unidade abre o boleto na própria linha (x ~46; componente recuado, x > 50, alinhado à direita) e o nosso número
    ocupa uma quarta linha abaixo de "NN:". AGRUPAMENTO, subtotais, total e contagens como na variante padrão.
    """
    formato_id = FORMATO_UNIDADE_NA_LINHA
    max_linhas = 4

    @staticmethod
    def _inicio(c):
        cli, venc = c.get('cli', []), _so(c, 'venc')
        if len(cli) != 1 or not venc or not DATA.fullmatch(venc):
            return None
        x, texto = cli[0]
        if texto == 'AGRUPAMENTO' and x < 50.0:
            return 'AGRUPAMENTO', False, None
        if texto not in TIPOS_TOPO and UNIDADE.fullmatch(texto):
            return 'UNIDADE', x > 50.0, texto
        return None


def _filtro(linhas, rotulo):
    return next((frs[1][1] for _, frs in linhas if len(frs) > 1 and frs[0][1] == rotulo), None)


class LeitorAlmahInadimplenciaComCorrecao(LeitorAlmahInadimplencia):
    """Relatório emitido com "Multas e Juros: Sim" e "Correção Monetária: Sim".

    O boleto começa na linha com vencimento e status; documento, competência e parcela quebram em até cinco
    linhas e são lidos juntando, em ordem, os textos de cada coluna: tipo e unidade ("ÚNICO 1001"); "BL nnnn NN:
    nnnn"; e "MM/AAAA Parc: nn/nn", "REF. MÊS MM/AAAA Parc: nn/nn" ou "REF. ACORDO nnnn Parc: nn/nn". VL TOTAL =
    VL ORIG + MULTA + JUROS + CORREÇÃO, VL PAGTO zero; subtotais, TOTAL e contagem conferidos. Parcela de acordo e
    documento BC sem acordo (natureza não validada) são lidos com auditoria e retidos com alerta crítico.
    Agrupamento ou outro tipo falham fechado nesta variante.
    """
    formato_id = FORMATO_COM_CORRECAO
    monetarias = ('orig', 'pagto', 'multa', 'juros', 'correcao', 'total')
    tipos = ('ÚNICO',)

    def ler(self, conteudo, *, contexto):
        paginas = _paginas(conteudo)
        digest = sha256(conteudo).hexdigest()
        emissao = corte = limites = admin = None
        registros, grupo, subtotais, total_geral, rodape_registros, rodape_unidades = [], [], [], None, None, None
        for pi, total_paginas, linhas in paginas:
            data = _rodape(pi, total_paginas, linhas)
            if emissao not in (None, data):
                falha('EMISSAO_DIVERGENTE', pi)
            emissao = data
            if pi == 1:
                if 'RELATÓRIO DE INADIMPLÊNCIA' not in [_texto(frs) for _, frs in linhas]:
                    falha('FORMATO_DESCONHECIDO', pi)
                if _nome_inadimplencia(linhas, pi) != self.nome_impresso:
                    falha('IDENTIDADE_DIVERGENTE', pi)
                if _filtro(linhas, 'Multas e Juros') != 'Sim' or _filtro(linhas, 'Correção') != 'Sim':
                    falha('FILTRO_DE_ENCARGOS_INCOMPATIVEL', pi)
                admin = _admin(linhas, 'RELATÓRIO DE INADIMPLÊNCIA')
                for _, frs in linhas:
                    if frs and frs[0][1] == 'Boletos em' and len(frs) > 1 and DATA.fullmatch(frs[1][1]):
                        corte = _data(frs[1][1], pi)
                inicio = next((i for i, (_, frs) in enumerate(linhas) if frs and frs[0][1] == 'CLI/UNID'), None)
                if (inicio is None or inicio + 1 >= len(linhas)
                        or tuple(t for _, t in linhas[inicio][1]) != CABECALHO_COM_CORRECAO
                        or [t for _, t in linhas[inicio + 1][1]] != ['PAGTO', 'MONETÁRIA']):
                    falha('CABECALHO_DE_COLUNAS_INVALIDO', pi)
                x = {t: xx for xx, t in linhas[inicio][1]}
                limites = [('cli', x['DOC'] - 2), ('doc', x['COMPTO.'] - 2), ('comp', x['VENC'] - 2),
                           ('venc', (x['VENC'] + x['VL ORIG']) / 2), ('orig', (x['VL ORIG'] + x['VL']) / 2),
                           ('pagto', (x['VL'] + x['MULTA']) / 2), ('multa', (x['MULTA'] + x['JUROS']) / 2),
                           ('juros', (x['JUROS'] + x['CORREÇÃO']) / 2), ('correcao', (x['CORREÇÃO'] + x['VL TOTAL']) / 2),
                           ('total', (x['VL TOTAL'] + x['ACORDO']) / 2), ('acordo', (x['ACORDO'] + x['STATUS']) / 2),
                           ('status', 10_000.0)]
                corpo = linhas[inicio + 2:]
            else:
                if [_texto(frs) for _, frs in linhas[:len(admin)]] != admin or any(
                        frs and frs[0][1] == 'CLI/UNID' for _, frs in linhas):
                    falha('CABECALHO_DE_PAGINA_INVALIDO', pi)
                corpo = linhas[len(admin):]
            for n, (y, frs) in enumerate(corpo, 1):
                if y <= _y_rodape(linhas) + 1.5:
                    break
                texto = _texto(frs)
                o = Origem(arquivo_id=contexto.arquivo_id, sha256=digest, pagina=pi,
                           leitor_versao=contexto.leitor_versao or self.formato_id + '@1', linha=n,
                           identificador=f'pagina{pi}_linha{n}', data_fonte=emissao)
                if m := re.fullmatch(r'([0-9]+) registro\(s\) encontrado\(s\)', texto):
                    rodape_registros = int(m[1])
                    continue
                if re.fullmatch(r'[0-9]+ Unidade\(s\) Inadimplente\(s\) \([0-9]+,[0-9]{2} %\)', texto):
                    rodape_unidades = texto
                    continue
                if total_geral is not None or rodape_registros is not None:
                    falha('CONTEUDO_APOS_TOTAL', pi, n)
                c = _campos(frs, limites)
                fechamento = set(c) == {'venc', *self.monetarias}
                if fechamento and _so(c, 'venc') == 'TOTAL':
                    total_geral = self._somas(c, pi)
                    continue
                if fechamento and re.fullmatch(r'[0-9]+', _so(c, 'venc') or ''):
                    subtotais.append((int(_so(c, 'venc')), self._somas(c, pi), list(grupo), o))
                    grupo = []
                    continue
                if 'venc' in c and 'status' in c:
                    registro = {'linhas': [c], 'origem': o, 'pagina': pi, 'linha': n}
                    registros.append(registro)
                    grupo.append(registro)
                    continue
                if not grupo or len(grupo[-1]['linhas']) >= 5 or set(c) - {'cli', 'doc', 'comp', 'status'}:
                    falha('LINHA_NAO_RECONHECIDA', pi, n)
                grupo[-1]['linhas'].append(c)
        if emissao is None or total_geral is None or rodape_registros is None:
            falha('TOTAL_AUSENTE')
        if grupo:
            falha('GRUPO_SEM_SUBTOTAL')
        itens = [self._interpretar_colunas(r) for r in registros]
        for qtd, somas, membros, o in subtotais:
            if qtd != len(membros) or somas != self._soma_itens([itens[registros.index(m)] for m in membros]):
                falha('SUBTOTAL_DIVERGENTE', o.pagina, o.linha)
        if total_geral != self._soma_itens(itens):
            falha('TOTAL_DIVERGENTE')
        if rodape_registros != len(itens):
            falha('CONTAGEM_DE_REGISTROS_DIVERGENTE')
        documentos = [i['documento'] for i in itens]
        if len(set(documentos)) != len(documentos):
            falha('DOCUMENTO_REPETIDO')
        return self._lote(itens, contexto, digest, emissao, corte, rodape_unidades)

    def _interpretar_colunas(self, r):
        pi, n = r['pagina'], r['linha']
        um = {k: [t for _, t in v] for k, v in r['linhas'][0].items()}
        juntos = {}
        for c in r['linhas']:
            for k, v in c.items():
                juntos.setdefault(k, []).extend(t for _, t in v)
        texto = {k: ' '.join(v) for k, v in juntos.items()}
        if set(um) != {'cli', 'doc', 'comp', 'venc', *self.monetarias, 'status'} or any(
                len(um[k]) != 1 for k in ('venc', *self.monetarias)) or 'acordo' in juntos:
            falha('BOLETO_NAO_SUPORTADO_COM_CORRECAO', pi, n)
        mu = re.fullmatch(r'(\S+) (' + UNIDADE.pattern + r')', texto['cli'])
        md = re.fullmatch(r'(BL|BC) ([0-9]{4,10}) NN: ([0-9]{1,24})', texto['doc'])
        mc = re.fullmatch(r'(?:REF\. MÊS )?((0[1-9]|1[0-2])/([0-9]{4})) (Parc: [0-9]{2}/[0-9]{2})', texto['comp'])
        ma = re.fullmatch(r'REF\. ACORDO ([0-9]{1,10}) (Parc: [0-9]{2}/[0-9]{2})', texto['comp'])
        if not mu or mu[1] not in self.tipos or not md or not (mc or ma):
            falha('BOLETO_NAO_SUPORTADO_COM_CORRECAO', pi, n)
        acordo = ma is not None
        if texto['status'] != (STATUS_VENCIDO + (' Acordo' if acordo else '')) or not DATA.fullmatch(um['venc'][0]):
            falha('BOLETO_INCOMPLETO_OU_STATUS_NAO_SUPORTADO', pi, n)
        valores = {k: _dinheiro(um[k][0], pi) for k in self.monetarias}
        if valores['pagto'] != 0:
            falha('BOLETO_COM_PAGAMENTO_NAO_SUPORTADO', pi, n)
        if valores['orig'] <= 0 or valores['orig'] + valores['multa'] + valores['juros'] + valores['correcao'] != valores['total']:
            falha('TOTAL_DO_BOLETO_DIVERGENTE', pi, n)
        vencimento = _data(um['venc'][0], pi, 'VENCIMENTO_INVALIDO')
        original = {'tipo': mu[1], 'unidade': mu[2], 'documento_tipo': md[1], 'documento': md[2], 'nn': md[3],
                    'referencia': texto['comp'], 'vencimento': vencimento.isoformat(), 'status': texto['status'],
                    **{k: str(v) for k, v in valores.items()}}
        return {'tipo': 'APARTAMENTO', 'acordo': acordo, 'bc_sem_acordo': md[1] == 'BC' and not acordo,
                'acordo_incoerente': md[1] == 'BL' and acordo, 'unidade': mu[2], 'documento': md[2],
                'competencia': None if acordo else f'{mc[3]}-{mc[2]}', 'vencimento': vencimento, 'valores': valores,
                'origem': r['origem'], 'original': dict(original, referencia_valor=texto['comp'], parcela=(ma or mc)[2 if ma else 4],
                                                        status_complemento='Acordo' if acordo else None),
                'componentes': []}


# ---------------------------------------------------------------- cadastro

# Colunas (limite superior de x) da linha da unidade e do bloco de locatários.
COLUNAS_UNIDADE = (('unidade', 90.0), ('fracao', 170.0), ('proprietario', 275.0), ('documento', 345.0),
                   ('endereco', 445.0), ('telefone', 510.0), ('email', 610.0), ('envio', 660.0), ('cargo', 690.0),
                   ('acesso', 728.0), ('entrada', 10_000.0))
COLUNAS_LOCATARIO = (('rotulo', 90.0), ('nome', 265.0), ('documento', 390.0), ('telefone', 475.0), ('email', 620.0),
                     ('cargo', 670.0), ('acesso', 728.0), ('entrada', 10_000.0))
CABECALHO_LOCATARIO = ('Locatário', 'CPF/CNPJ', 'Telefone', 'E-mail', 'Sínd & Cons', 'Acesso', 'Entrada')


@dataclass(frozen=True)
class CadastroAlmah:
    unidades_lidas: tuple
    pessoas: tuple
    ressalvas: tuple
    boletos: tuple = ()
    unidades: tuple = ()


def _blocos(linhas):
    """Agrupa linhas próximas (até 5 pt): cada linha de unidade e cada bloco de locatário vira um bloco."""
    blocos = []
    for y, frs in linhas:
        if blocos and blocos[-1][-1][0] - y <= 5.0:
            blocos[-1].append((y, frs))
        else:
            blocos.append([(y, frs)])
    return blocos


def _colunas(bloco, colunas):
    campos = {}
    for y, frs in bloco:
        for x, t in frs:
            nome = next(n for n, limite in colunas if x < limite)
            campos.setdefault(nome, []).append(t)
    return campos


class LeitorAlmahCadastro:
    formato_id = FORMATO_CADASTRO

    def __init__(self, nome_impresso):
        self.nome_impresso = nome_impresso

    def ler(self, conteudo, *, contexto):
        paginas = _paginas(conteudo)
        digest = sha256(conteudo).hexdigest()
        emissao, corpo = None, []
        for pi, total, linhas in paginas:
            data = _rodape(pi, total, linhas)
            if emissao not in (None, data):
                falha('CADASTRO_EMISSAO_DIVERGENTE', pi)
            emissao = data
            if pi == 1:
                if 'PROPRIETÁRIOS E LOCATÁRIOS' not in [_texto(frs) for _, frs in linhas]:
                    falha('FORMATO_DESCONHECIDO', pi)
                if _nome_cadastro(linhas, pi) != self.nome_impresso:
                    falha('CADASTRO_IDENTIDADE_DIVERGENTE', pi)
                cab = next((i for i, (_, frs) in enumerate(linhas) if frs and frs[0][1] == 'Unidade'), None)
                if cab is None or [t for _, t in linhas[cab][1]][:4] != ['Unidade', 'Dia Venc.', 'Fração', 'Proprietário']:
                    falha('CADASTRO_CABECALHO_INVALIDO', pi)
                topo = linhas[cab][0] - 5.0
            else:
                topo = 540.0
            corpo += [(pi, y, frs) for y, frs in linhas if _y_rodape(linhas) + 1.5 < y < topo]
        unidades, pessoas, notas, registros, fracao_total = [], [], [], None, None
        atual = None
        blocos_por_pagina = []
        for pi in sorted({p for p, _, _ in corpo}):
            blocos = _blocos([(y, frs) for p, y, frs in corpo if p == pi])
            ultimo = blocos_por_pagina[-1][1] if blocos_por_pagina else None
            if (pi > 1 and blocos and ultimo is not None and blocos[0][0][0] > 530.0
                    and any(x < COLUNAS_UNIDADE[0][1] and t.startswith('|') for _, frs in ultimo for x, t in frs)
                    and all(COLUNAS_UNIDADE[3][1] <= x < COLUNAS_UNIDADE[4][1] for _, frs in blocos[0] for x, _ in frs)):
                # Fim do endereço da última unidade da página anterior, sozinho no topo da página (Square Residence):
                # continua o mesmo registro (endereço do condômino só vai para a auditoria).
                ultimo.extend(blocos.pop(0))
            blocos_por_pagina += [(pi, b) for b in blocos]
        aguardando_locatario = False
        for n, (pi, bloco) in enumerate(blocos_por_pagina, 1):
            o = Origem(arquivo_id=contexto.arquivo_id, sha256=digest, pagina=pi,
                       leitor_versao=contexto.leitor_versao or FORMATO_CADASTRO + '@1', linha=n,
                       identificador=f'pagina{pi}_bloco{n}', data_fonte=emissao)
            textos = [_texto(frs) for _, frs in bloco]
            if registros is not None:
                if len(textos) == 1 and (m := re.fullmatch(r'Fração total: ([0-9]+,[0-9]+)', textos[0])) and fracao_total is None:
                    fracao_total = m[1]
                    continue
                falha('CADASTRO_CONTEUDO_APOS_FECHAMENTO', pi)
            if len(textos) == 1 and (m := re.fullmatch(r'([0-9]+) registro\(s\) encontrado\(s\)', textos[0])):
                registros, origem_fechamento = int(m[1]), o
                continue
            if len(textos) == 1 and tuple(t for _, t in bloco[0][1]) == CABECALHO_LOCATARIO:
                if atual is None:
                    falha('CADASTRO_LOCATARIO_SEM_UNIDADE', pi)
                aguardando_locatario = True
                continue
            campos = _colunas(bloco, COLUNAS_UNIDADE)
            if 'unidade' in campos:
                texto_unidade = ''.join(campos['unidade'])
                # "TIPO |0101" (Gibran) ou só "|0101" (Square Residence); "|VE-01-" + "M01" quebra em duas linhas.
                m = re.fullmatch(r'([A-ZÀ-Ú ]*?) ?\|(\S+)', texto_unidade)
                if not m or not re.fullmatch(UNIDADE.pattern + r'\*?', m[2]):
                    falha('CADASTRO_UNIDADE_INVALIDA', pi)
                if m[2].endswith('*'):
                    # Marca sem legenda no relatório: não é removida nem interpretada; a unidade fica como impressa
                    # e não casa com a unidade sem marca da inadimplência.
                    notas.append(RessalvaLeitura(codigo='ALMAH_CADASTRO_UNIDADE_COM_MARCA_NAO_EXPLICADA',
                                                 origens=(o,), valores_originais=(m[2],)))
                atual = m[2]
                aguardando_locatario = False
                if atual not in unidades:
                    unidades.append(atual)
                pessoas.append(self._pessoa(atual, 'Proprietário', campos, 'proprietario', texto_unidade, o, notas))
                continue
            if aguardando_locatario:
                campos = _colunas(bloco, COLUNAS_LOCATARIO)
                if 'rotulo' in campos or 'nome' not in campos:
                    falha('CADASTRO_LOCATARIO_INVALIDO', pi)
                pessoas.append(self._pessoa(atual, 'Locatário', campos, 'nome', None, o, notas))
                continue
            falha('CADASTRO_LINHA_NAO_RECONHECIDA', pi)
        quantidade = sum(1 for p in pessoas if p.tipo == 'Proprietário')
        if registros is None or registros != quantidade:
            falha('CADASTRO_CONTAGEM_DIVERGENTE')
        notas.append(RessalvaLeitura(codigo='ALMAH_CADASTRO_FECHAMENTO_RECONCILIADO', gravidade='informativo',
                                     origens=(origem_fechamento,), valores_originais=(json.dumps({'registros': registros, 'fracao_total': fracao_total,
                                                                    'emissao': emissao.isoformat()}),)))
        return CadastroAlmah(unidades_lidas=tuple(unidades), pessoas=tuple(pessoas), ressalvas=tuple(notas))

    @staticmethod
    def _pessoa(unidade, tipo, campos, chave_nome, texto_unidade, o, notas):
        nome = ' '.join(' '.join(campos.get(chave_nome, [])).split())
        doc_texto = ''.join(campos.get('documento', []))
        documento = normalizar_documento(doc_texto) if doc_texto else None
        if doc_texto and documento is None:
            notas.append(RessalvaLeitura(codigo='ALMAH_CADASTRO_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', origens=(o,),
                                         valores_originais=(doc_texto,)))
        fones, pendentes = _fones(*campos.get('telefone', []))
        if pendentes:
            notas.append(RessalvaLeitura(codigo='TELEFONE_INVALIDO_OU_SEM_DDD', origens=(o,), valores_originais=tuple(pendentes)))
        # E-mail quebra no meio da palavra: as linhas da célula são concatenadas sem espaço.
        email_texto = ''.join(campos.get('email', []))
        emails, invalidos = segmentar_emails([re.sub(r'[\s,]+', ';', email_texto)]) if email_texto else ([], [])
        if invalidos:
            notas.append(RessalvaLeitura(codigo='EMAIL_NAO_SEGMENTADO', origens=(o,), valores_originais=tuple(invalidos)))
        original = {'tipo': tipo, 'unidade': unidade, **({'unidade_impressa': texto_unidade} if texto_unidade else {}),
                    **{k: ' '.join(v) for k, v in campos.items() if k not in ('unidade',)}}
        notas.append(RessalvaLeitura(codigo='ALMAH_CADASTRO_ORIGINAL', gravidade='informativo', origens=(o,),
                                     valores_originais=(json.dumps(original, ensure_ascii=False),)))
        return PessoaUnidade(unidade=unidade, nome=nome, natureza='', tipo=tipo, documento=documento,
                             telefones=tuple(Telefone(ddd=d, numero=x) for d, x in fones[:5]),
                             emails=tuple(e.lower() for e in emails[:3]), origem=o)


# "PROPRIETÁRIOS": (campo, rótulo, x no Hannover, limite no Hannover); os limites efetivos vêm do cabeçalho.
COLUNAS_PROPRIETARIOS = (('unidade', 'Unidade', 80.3, 122.0), ('dia_venc', 'Dia', 126.8, 149.0),
                         ('fracao', 'Fração Total', 151.7, 208.0), ('proprietario', 'Proprietário', 210.5, 298.0),
                         ('documento', 'CPF/CNPJ', 300.5, 370.0), ('endereco', 'Endereço', 372.5, 428.0),
                         ('telefone', 'Telefone', 430.7, 490.0), ('email', 'E-mail', 493.1, 633.0),
                         ('envio', 'Boleto/Envio', 636.0, 705.0), ('cargo', 'Síndico /', 717.3, 765.0),
                         ('acesso', 'Acesso', 769.2, 10_000.0))


class LeitorAlmahProprietarios(LeitorAlmahCadastro):
    """Cadastro "PROPRIETÁRIOS" (sem locatários): cada unidade ("1001") abre um registro de várias linhas
    (nome, endereço e envio quebrados). Cabeçalho conferido por texto e posição; páginas seguintes repetem só o
    cabeçalho da administradora."""
    formato_id = FORMATO_PROPRIETARIOS

    def ler(self, conteudo, *, contexto):
        paginas = _paginas(conteudo)
        digest = sha256(conteudo).hexdigest()
        emissao = admin = None
        corpo = []
        for pi, total, linhas in paginas:
            data = _rodape(pi, total, linhas)
            if emissao not in (None, data):
                falha('CADASTRO_EMISSAO_DIVERGENTE', pi)
            emissao = data
            if pi == 1:
                if 'PROPRIETÁRIOS' not in [_texto(frs) for _, frs in linhas]:
                    falha('FORMATO_DESCONHECIDO', pi)
                if _nome_cadastro(linhas, pi) != self.nome_impresso:
                    falha('CADASTRO_IDENTIDADE_DIVERGENTE', pi)
                admin = _admin(linhas, 'PROPRIETÁRIOS')
                cab = next((i for i, (_, frs) in enumerate(linhas) if frs and frs[0][1] == 'Unidade'), None)
                if (cab is None or cab + 1 >= len(linhas)
                        or [t for _, t in linhas[cab][1]] != [c[1] for c in COLUNAS_PROPRIETARIOS]
                        or [t for _, t in linhas[cab + 1][1]] != ['Venc', 'Conselheiro']):
                    falha('CADASTRO_CABECALHO_INVALIDO', pi)
                # A largura das colunas varia por relatório: limites a 3 pt à esquerda do rótulo seguinte (Dia/Venc e
                # Síndico/Conselheiro pelo menor x das duas linhas do rótulo).
                xs = [x for x, _ in linhas[cab][1]]
                xs[1] = min(xs[1], linhas[cab + 1][1][0][0])
                xs[9] = min(xs[9], linhas[cab + 1][1][1][0])
                if xs != sorted(xs):
                    falha('CADASTRO_CABECALHO_INVALIDO', pi)
                colunas = tuple((c[0], (xs[i + 1] - 3.0) if i + 1 < len(xs) else 10_000.0)
                                for i, c in enumerate(COLUNAS_PROPRIETARIOS))
                inicio_unidade = xs[0] - 3.0
                resto = linhas[cab + 2:]
            else:
                if [_texto(frs) for _, frs in linhas[:len(admin)]] != admin:
                    falha('CADASTRO_CABECALHO_DE_PAGINA_INVALIDO', pi)
                resto = linhas[len(admin):]
            corpo += [(pi, y, frs) for y, frs in resto if y > _y_rodape(linhas) + 1.5]
        registros_lidos, registros, fracao_total, origem_fechamento = [], None, None, None
        for n, (pi, y, frs) in enumerate(corpo, 1):
            o = Origem(arquivo_id=contexto.arquivo_id, sha256=digest, pagina=pi,
                       leitor_versao=contexto.leitor_versao or self.formato_id + '@1', linha=n,
                       identificador=f'pagina{pi}_linha{n}', data_fonte=emissao)
            texto = _texto(frs)
            if registros is not None:
                if (m := re.fullmatch(r'Fração Total: ([0-9]+(?:,[0-9]+)?)', texto)) and fracao_total is None:
                    fracao_total = m[1]
                    continue
                falha('CADASTRO_CONTEUDO_APOS_FECHAMENTO', pi)
            if m := re.fullmatch(r'([0-9]+) registro\(s\) encontrado\(s\)', texto):
                registros, origem_fechamento = int(m[1]), o
                continue
            na_unidade = [t for x, t in frs if inicio_unidade < x < colunas[0][1]]
            # Unidade com bloco quebra em duas linhas ("01 BLOCO" e "A"): a letra sozinha continua o registro.
            if na_unidade and not (registros_lidos and all(re.fullmatch(r'[A-Z]{1,2}', t) for t in na_unidade)):
                registros_lidos.append(([(y, frs)], o))
                continue
            if not registros_lidos:
                falha('CADASTRO_LINHA_NAO_RECONHECIDA', pi)
            registros_lidos[-1][0].append((y, frs))
        unidades, pessoas, notas = [], [], []
        for bloco, o in registros_lidos:
            campos = _colunas(bloco, colunas)
            unidade = ' '.join(campos.get('unidade', []))
            # "1001" ou, com bloco, "01 BLOCO A" (texto impresso, sem reordenar).
            if (not (UNIDADE.fullmatch(unidade) or re.fullmatch(r'[0-9]{1,4} BLOCO [A-Z]{1,2}', unidade))
                    or unidade in unidades):
                falha('CADASTRO_UNIDADE_INVALIDA', o.pagina)
            unidades.append(unidade)
            pessoas.append(self._pessoa(unidade, 'Proprietário', campos, 'proprietario', None, o, notas))
        if registros is None or registros != len(pessoas):
            falha('CADASTRO_CONTAGEM_DIVERGENTE')
        notas.append(RessalvaLeitura(codigo='ALMAH_CADASTRO_FECHAMENTO_RECONCILIADO', gravidade='informativo',
                                     origens=(origem_fechamento,), valores_originais=(json.dumps(
                                         {'registros': registros, 'fracao_total': fracao_total,
                                          'emissao': emissao.isoformat()}),)))
        return CadastroAlmah(unidades_lidas=tuple(unidades), pessoas=tuple(pessoas), ressalvas=tuple(notas))


# ---------------------------------------------------------------- identidade

def _normal(texto):
    return ' '.join(texto.split()).casefold()


from .almah_planilha_xlsx import LeitorAlmahPlanilhaInadimplencia, identificar_planilha  # noqa: E402

VARIANTES = {('inadimplencia', 'com_encargos'): LeitorAlmahInadimplencia,
             ('inadimplencia', 'planilha_xlsx'): LeitorAlmahPlanilhaInadimplencia,
             ('inadimplencia', 'sem_encargos'): LeitorAlmahInadimplenciaSemEncargos,
             ('inadimplencia', 'com_correcao'): LeitorAlmahInadimplenciaComCorrecao,
             ('inadimplencia', 'unidade_na_linha'): LeitorAlmahInadimplenciaUnidadeNaLinha,
             ('cadastro', 'proprietarios_locatarios'): LeitorAlmahCadastro,
             ('cadastro', 'proprietarios'): LeitorAlmahProprietarios}


def _nome_do_papel(perfil, cadastro):
    # O cadastro pode imprimir o nome completo ("CONDOMINIO EDIFICIO HANNOVER") e a inadimplência o curto.
    return perfil.get('nome_impresso_cadastro', perfil['nome_impresso']) if cadastro else perfil['nome_impresso']


def leitor(perfil, cadastro):
    variantes = perfil.get('almah_variantes', {})
    papel = 'cadastro' if cadastro else 'inadimplencia'
    padrao = 'proprietarios_locatarios' if cadastro else 'com_encargos'
    classe = VARIANTES.get((papel, variantes.get(papel, padrao)))
    if classe is None:
        raise ErroLeitura('ALMAH_VARIANTE_DESCONHECIDA')
    return classe(_nome_do_papel(perfil, cadastro))


def reconhecer_almah(conteudo, perfis, *, cadastro=False, escolha=None):
    if conteudo.startswith(b'PK'):
        # Planilha de inadimplência da administradora (Itaquera): nunca é cadastro.
        nome, _ = identificar_planilha(conteudo)
        papel = 'inadimplencia'
    else:
        nome, papel = identificar(conteudo)
    if papel != ('cadastro' if cadastro else 'inadimplencia'):
        raise ErroLeitura('CADASTRO_NO_CAMPO_DE_INADIMPLENCIA' if papel == 'cadastro' else 'INADIMPLENCIA_NO_CAMPO_DE_CADASTRO')
    planilha = conteudo.startswith(b'PK')
    candidatos = [p for p in perfis.values()
                  if p.get('familia') == FAMILIA and _normal(_nome_do_papel(p, cadastro)) == _normal(nome)
                  and (cadastro or planilha == (p.get('almah_variantes', {}).get('inadimplencia') == 'planilha_xlsx'))]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    parser = leitor(perfil, cadastro)
    formato = parser.formato_id
    parser.ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], formato, 'identificacao', perfil['id']))
    return dict(perfil, identificacao_diagnostica='nome_impresso_no_documento'), perfil['id'], formato
