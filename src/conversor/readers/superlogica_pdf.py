"""Superlógica impresso em PDF: W002D "Inadimplência com composição para cobrança (detalhado)" e
W045A "Contatos das unidades" (BERVEL, Reserva Marajoara Park).

Identidade: rodapé da primeira página "W002D <nome> (<código>)" / "W045A <nome> (<código>)";
nome do arquivo não comprova nada. Todas as páginas trazem "Página n de N".

W002D: cabeçalho por unidade ("021 1 CASTANHEIRA - NOME": unidade, bloco impresso, nome),
cabeçalho de colunas (repetido no topo de cada página, sem repetir a unidade), um lançamento
por linha (vencimento, competência, código da cobrança, descrição, valor, juros, multa,
atualização, honorários e total) e total por unidade. Lançamentos com o mesmo código formam
uma cobrança (boleto); a descrição de cada lançamento é preservada como componente. Valor é o
original; encargos ficam separados; cada linha e cada total de unidade são conferidos.
Não há fechamento geral impresso: a completude é a paginação contínua e os totais por unidade.

W045A: uma linha por contato (unidade só no primeiro contato da unidade; telefones na linha
seguinte ao nome; endereço em duas linhas; vários e-mails); "Total de Contatos: N" confere a
contagem. Só o Proprietário com unidade comprovada vira contato da unidade (documento como
evidência da unidade, como no 045A em XLSX); demais papéis ficam preservados sem associação.
"""
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import re

from pypdf import PdfReader

from conversor.adapters.document_probe import LimitesSondagem
from conversor.domain.canonical import (Boleto, Composicao, Contato, Endereco, EvidenciaDocumento, ItemComposicao,
                                        LoteCanonico, Origem, Pessoa, RessalvaLeitura, Telefone)
from conversor.domain.documents import CONTATO_UNIDADE
from conversor.domain.recognition import normalizar_assinatura
from .contact_segments import segmentar_emails
from .passaredo_cadastro import normalizar_documento
from .superlogica_xlsx import DINHEIRO, MONETARIOS, unidade_canonica
from .text_support import ErroLeitura, dinheiro_brl, id_estavel

FORMATO = 'superlogica_w002d_pdf_v1'
FORMATO_CONTATOS = 'superlogica_w045a_pdf_v1'
IDENTIDADE = re.compile(r'(W002D|W045A) (\S.*?) \(([0-9]+)\)')
TITULOS = {'W002D': 'Inadimplência com composição para cobrança (detalhado)', 'W045A': 'Contatos das unidades'}
COLUNAS = ('Venc.', 'Comp.', 'Cód.', 'Descrição', 'Valor', 'Juros', 'Multa', 'Atualiz.', 'Honor.', 'Total')
COLUNAS_CONTATOS = ('Unidade', 'Nome/Telefone/Celular', 'Tipo', 'Endereço', 'CPF/CNPJ', 'E-mail', 'Fração')
PAGINA = re.compile(r'Página ([0-9]+) de ([0-9]+)')
FILTRO = re.compile(r'Valores atualizados até ([0-9]{2}/[0-9]{2}/[0-9]{4}); Cobranças vencidas até ([0-9]{2}/[0-9]{2}/[0-9]{4}); (.*)')
CABECA = re.compile(r'([0-9]{1,4}) ([0-9]{1,2} [A-ZÀ-Ü]+(?: [A-ZÀ-Ü]+)*) - (\S.*)')
UNIDADE_CONTATO = re.compile(r'([0-9]{1,4}) ([0-9]{1,2} [A-ZÀ-Ü]+(?: [A-ZÀ-Ü]+)*)')
PAPEIS = frozenset({'Proprietário', 'Residente', 'Inquilino', 'Locatário', 'Responsável', 'Morador', 'Procurador',
                    'Cônjuge', 'Dependente', 'Imobiliária', 'Outro'})
MESMA_LINHA = 0.6
# Lançamentos de encargo cobrados como linha própria da cobrança (reemissão): o valor impresso
# na coluna Valor é juros/multa/atualização, não valor original. Só estas descrições exatas.
ENCARGOS_LANCADOS = {'Juros Moratórios': 'juros', 'Multas': 'multa', 'Atualização Monetária': 'atualizacao'}
# Parcela de acordo: o valor da dívida é só "Acordos Extrajudiciais"; honorários e custas lançados no
# mesmo boleto ficam fora do valor e preservados na auditoria (decisão do responsável, 14/12/2026,
# Reserva Marajoara Park, conforme o template de dezembro).
ACORDO = 'Acordos Extrajudiciais'
ACESSORIOS_DE_ACORDO = frozenset({'Honorário Administrativo Acordo Extrajudicial', 'Honorários Advocatícios',
                                  'Custas Processuais'})
RODAPE = 40.0


def falha(codigo, pagina=None):
    raise ErroLeitura('SL_PDF_' + codigo, pagina=pagina)


def _partes(conteudo):
    """[(página, ((texto, x, y), ...))]; limites de sondagem e geometria positiva."""
    limites = LimitesSondagem()
    if not conteudo.startswith(b'%PDF-') or len(conteudo) > limites.bytes_arquivo:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        pdf = PdfReader(BytesIO(conteudo), strict=True)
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
                t = ' '.join(texto.replace('\r', ' ').replace('\n', ' ').split())
                if t:
                    x = tm[4]*cm[0]+tm[5]*cm[2]+cm[4]
                    y = tm[4]*cm[1]+tm[5]*cm[3]+cm[5]
                    if x < 0 or y < 0:
                        raise ErroLeitura('SL_PDF_GEOMETRIA_INCOMPATIVEL', pagina=pi)
                    partes.append((t, x, y))
            caracteres += len(pagina.extract_text(visitor_text=visitor) or '')
            if caracteres > limites.caracteres:
                raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
            paginas.append((tuple(partes), float(pagina.mediabox.height)))
        return paginas
    except ErroLeitura:
        raise
    except Exception:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None


def identificar(conteudo):
    """(relatório, nome impresso, código) do rodapé da primeira página; nada além disso."""
    paginas = _partes(conteudo)
    achados = [(pi, m) for pi, (partes, _) in enumerate(paginas, 1) for t, _, _ in partes
               if (m := IDENTIDADE.fullmatch(t))]
    if len(achados) != 1 or achados[0][0] != 1:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    m = achados[0][1]
    if not any(t == TITULOS[m[1]] for t, _, _ in paginas[0][0]):
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    return m[1], ' '.join(m[2].split()), m[3]


class _Documento:
    """Corpo das páginas em linhas (y decrescente), sem moldura; paginação e identidade conferidas."""

    def __init__(self, conteudo, relatorio, nome_impresso, codigo_relatorio):
        self.digest = sha256(conteudo).hexdigest()
        paginas = _partes(conteudo)
        rel, nome, codigo = identificar(conteudo)
        if rel != relatorio:
            falha('RELATORIO_DE_OUTRO_PAPEL')
        if (' '.join(nome.split()).casefold(), codigo) != (' '.join(nome_impresso.split()).casefold(), codigo_relatorio):
            falha('IDENTIDADE_DIVERGENTE', 1)
        self.linhas = []
        total = len(paginas)
        for pi, (partes, altura) in enumerate(paginas, 1):
            rodape = [p for p in partes if p[2] < RODAPE]
            topo = [p for p in partes if p[2] > altura - 20]
            numeros = [m for t, _, _ in rodape if (m := PAGINA.fullmatch(t))]
            if len(numeros) != 1 or (int(numeros[0][1]), int(numeros[0][2])) != (pi, total):
                falha('PAGINACAO_INCOMPLETA', pi)
            corpo = sorted((p for p in partes if p not in rodape and p not in topo), key=lambda p: (-p[2], p[1]))
            if not corpo:
                falha('PAGINA_SEM_CONTEUDO', pi)
            grupo = []
            for p in corpo:
                if grupo and abs(grupo[0][2] - p[2]) > MESMA_LINHA:
                    self.linhas.append((pi, grupo[0][2], tuple(sorted(grupo, key=lambda q: q[1]))))
                    grupo = []
                grupo.append(p)
            self.linhas.append((pi, grupo[0][2], tuple(sorted(grupo, key=lambda q: q[1]))))
        if not self.linhas or self.linhas[0][2][0][0] != TITULOS[relatorio]:
            falha('TITULO_INVALIDO', 1)

    def origem(self, contexto, formato, pagina, y, data_base=None):
        return Origem(arquivo_id=contexto.arquivo_id, sha256=self.digest, leitor_versao=contexto.leitor_versao or formato + '@1',
                      pagina=pagina, identificador=f'p{pagina}_y{int(round(y))}', data_fonte=data_base)


def _brl(valor):
    return f'{valor:,.2f}'.replace(',', '#').replace('.', ',').replace('#', '.')


def _bandas(cabecalho):
    """Limites entre colunas pelos pontos médios do início dos títulos."""
    xs = [p[1] for p in cabecalho]
    return [(a + b) / 2 for a, b in zip(xs, xs[1:])]


def _coluna(x, limites):
    return sum(x >= v for v in limites)


class LeitorSuperlogicaW002D:
    formato_id = FORMATO

    def __init__(self, nome_impresso, codigo_relatorio):
        self.nome_impresso, self.codigo_relatorio = nome_impresso, codigo_relatorio

    def ler(self, conteudo, *, contexto):
        doc = _Documento(conteudo, 'W002D', self.nome_impresso, self.codigo_relatorio)
        linhas = doc.linhas
        if len(linhas) < 2 or len(linhas[1][2]) != 1 or (m := FILTRO.fullmatch(linhas[1][2][0][0])) is None:
            falha('DATA_BASE_INVALIDA', 1)
        data_base = datetime.strptime(m[1], '%d/%m/%Y').date()
        if datetime.strptime(m[2], '%d/%m/%Y').date() != data_base:
            falha('DATA_BASE_INVALIDA', 1)
        filtro = linhas[1][2][0][0]

        def origem(pi, y):
            return doc.origem(contexto, FORMATO, pi, y, data_base)

        unidades, pessoas, notas, cobrancas = {}, {}, [], {}
        notas.append(RessalvaLeitura(codigo='SL_PDF_FILTRO_DO_RELATORIO', gravidade='informativo',
                                     origens=(origem(1, linhas[1][1]),), valores_originais=(filtro,)))
        limites, atual = None, None
        for pi, y, partes in linhas[2:]:
            textos = tuple(p[0] for p in partes)
            if textos == COLUNAS:
                if limites is None:
                    limites = _bandas(partes)
                elif any(abs(a - b) > 2 for a, b in zip(limites, _bandas(partes))):
                    falha('COLUNAS_DESLOCADAS', pi)
                if atual is None or atual['estado'] not in ('cabecalho', 'lancamentos'):
                    falha('CABECALHO_FORA_DE_SEQUENCIA', pi)
                if atual['estado'] == 'lancamentos' and atual['pagina'] == pi:
                    falha('CABECALHO_FORA_DE_SEQUENCIA', pi)
                atual['estado'], atual['pagina'] = 'lancamentos', pi
                continue
            cab = CABECA.fullmatch(textos[0]) if len(partes) == 1 else None
            if cab:
                if atual is not None:
                    falha('UNIDADE_SEM_TOTAL', pi)
                o = origem(pi, y)
                numero, bloco, nome = cab[1], cab[2], ' '.join(cab[3].split())
                u = unidade_canonica(bloco, numero, contexto, o)
                if u.id in unidades:
                    falha('UNIDADE_REPETIDA', pi)
                unidades[u.id] = u
                pessoas[u.id] = Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(nome)), unidade_id=u.id,
                                       nome=nome, relacao_unidade='titular_informado_na_fonte', origem=o)
                notas.append(RessalvaLeitura(codigo='SL_UNIDADE_ORIGINAL', gravidade='informativo', registro_id=u.id,
                                             origens=(o,), valores_originais=(textos[0],)))
                atual = {'unidade': u, 'estado': 'cabecalho', 'pagina': pi,
                         'soma': dict.fromkeys(MONETARIOS, Decimal(0)), 'qtd': 0}
                continue
            if limites is None or atual is None or atual['estado'] != 'lancamentos':
                falha('LANCAMENTO_FORA_DE_SEQUENCIA', pi)
            celulas = {}
            for p in partes:
                c = _coluna(p[1], limites)
                if c in celulas:
                    falha('CELULAS_SOBREPOSTAS', pi)
                celulas[c] = p[0]
            valores = tuple(celulas.get(i, '') for i in range(10))
            if not all(DINHEIRO.fullmatch(v) for v in valores[4:9]):
                falha('VALOR_INVALIDO', pi)
            v = dict(zip(MONETARIOS, map(dinheiro_brl, valores[4:9])))
            v['total'] = v['principal'] + v['juros'] + v['multa'] + v['atualizacao'] + v['honorarios']
            if DINHEIRO.fullmatch(valores[9]):
                if dinheiro_brl(valores[9]) != v['total']:
                    falha('TOTAL_DO_LANCAMENTO_DIVERGENTE', pi)
            elif re.fullmatch(r'[0-9][0-9.]*,[0-9]?', valores[9]) and _brl(v['total']).startswith(valores[9]):
                # A coluna Total sai cortada na impressão quando o número não cabe na célula
                # ("123.456,7"): só é aceita se for prefixo exato da soma das colunas conferidas.
                notas.append(RessalvaLeitura(codigo='SL_PDF_TOTAL_CORTADO_NA_IMPRESSAO', gravidade='informativo',
                    origens=(origem(pi, y),), valores_originais=(valores[9], _brl(v['total']))))
            else:
                falha('VALOR_INVALIDO', pi)
            if valores[:4] == ('Total', '', '', ''):
                if not atual['qtd'] or v != atual['soma']:
                    falha('TOTAL_UNIDADE_DIVERGENTE', pi)
                notas.append(RessalvaLeitura(codigo='SL_TOTAL_UNIDADE_RECONCILIADO', gravidade='informativo',
                    registro_id=atual['unidade'].id, origens=(origem(pi, y),), valores_originais=(valores[4], valores[9])))
                atual = None
                continue
            try:
                vencimento = datetime.strptime(valores[0], '%d/%m/%y').date()
            except ValueError:
                falha('VENCIMENTO_INVALIDO', pi)
            if not re.fullmatch(r'(0[1-9]|1[0-2])/[0-9]{4}', valores[1]):
                falha('COMPETENCIA_INVALIDA', pi)
            if not re.fullmatch(r'[0-9]{1,12}', valores[2]) or not valores[3]:
                falha('CODIGO_OU_DESCRICAO_INVALIDO', pi)
            for k in MONETARIOS:
                atual['soma'][k] += v[k]
            atual['qtd'] += 1
            codigo = valores[2]
            c = cobrancas.setdefault(codigo, {'unidade': atual['unidade'].id, 'vencimento': vencimento, 'lancamentos': []})
            if c['unidade'] != atual['unidade'].id or c['vencimento'] != vencimento:
                falha('CODIGO_DE_COBRANCA_INCONSISTENTE', pi)
            c['lancamentos'].append((valores, v, origem(pi, y)))
        if atual is not None:
            falha('UNIDADE_SEM_TOTAL', len({l[0] for l in linhas}))
        if not cobrancas:
            falha('SEM_LANCAMENTOS')
        boletos = []
        for codigo, c in cobrancas.items():
            lanc = c['lancamentos']
            soma = {k: sum((v[k] for _, v, _ in lanc), Decimal(0)) for k in MONETARIOS}
            de_acordo = any(valores[3] == ACORDO for valores, _, _ in lanc)
            acessorios = [(valores, v, o) for valores, v, o in lanc if de_acordo and valores[3] in ACESSORIOS_DE_ACORDO]
            originais = [(valores, v, o) for valores, v, o in lanc
                         if valores[3] not in ENCARGOS_LANCADOS and (valores, v, o) not in acessorios]
            if not originais:
                falha('COBRANCA_SEM_VALOR_ORIGINAL', lanc[0][2].pagina)
            soma['principal'] = sum((v['principal'] for _, v, _ in originais), Decimal(0))
            for valores, v, _ in lanc:
                if valores[3] in ENCARGOS_LANCADOS:
                    soma[ENCARGOS_LANCADOS[valores[3]]] += v['principal']
            competencias = {valores[1] for valores, _, _ in originais}
            bid = id_estavel('boleto_superlogica', contexto.condominio_id, codigo)
            itens = tuple(ItemComposicao(codigo=f'lancamento_{i}', valor=v['principal'], origem=o,
                                         descricao_original=valores[3]) for i, (valores, v, o) in enumerate(originais, 1))
            if acessorios:
                notas.append(RessalvaLeitura(codigo='SL_PDF_HONORARIOS_E_CUSTAS_DO_ACORDO_FORA_DO_VALOR', gravidade='informativo',
                    registro_id=bid, origens=tuple(o for _, _, o in acessorios),
                    valores_originais=tuple(f'{valores[3]}: {valores[4]}' for valores, _, _ in acessorios)))
            avulsos = [valores for valores, _, _ in originais if valores[3] in ACESSORIOS_DE_ACORDO]
            if avulsos:
                notas.append(RessalvaLeitura(codigo='SL_PDF_HONORARIO_OU_CUSTA_FORA_DE_ACORDO', registro_id=bid,
                    origens=tuple(o for valores, _, o in originais if valores[3] in ACESSORIOS_DE_ACORDO),
                    valores_originais=tuple(f'{v[3]}: {v[4]}' for v in avulsos)))
            if any(valores[3] in ENCARGOS_LANCADOS for valores, _, _ in lanc):
                notas.append(RessalvaLeitura(codigo='SL_PDF_ENCARGO_LANCADO_SEPARADO_DO_ORIGINAL', gravidade='informativo',
                    registro_id=bid, origens=tuple(o for valores, _, o in lanc if valores[3] in ENCARGOS_LANCADOS),
                    valores_originais=tuple(f'{valores[3]}: {valores[4]}' for valores, _, _ in lanc if valores[3] in ENCARGOS_LANCADOS)))
            competencia = None
            if len(competencias) == 1:
                mm, aaaa = next(iter(competencias)).split('/')
                competencia = f'{aaaa}-{mm}'
            else:
                notas.append(RessalvaLeitura(codigo='SL_PDF_COMPETENCIAS_DIVERGENTES_NA_COBRANCA', registro_id=bid,
                                             origens=tuple(o for _, _, o in lanc), valores_originais=tuple(sorted(competencias))))
            boletos.append(Boleto(id=bid, identificador=codigo, condominio_id=contexto.condominio_id, unidade_id=c['unidade'],
                vencimento=c['vencimento'], competencia=competencia, emissao=data_base,
                composicao=Composicao(total_original=soma['principal'], itens=itens),
                juros=soma['juros'], multa=soma['multa'], correcao=soma['atualizacao'],
                origens=tuple(o for _, _, o in lanc)))
            notas.append(RessalvaLeitura(codigo='SL_LANCAMENTO_ORIGINAL', gravidade='informativo', registro_id=bid,
                origens=tuple(o for _, _, o in lanc), valores_originais=tuple(
                    json.dumps(dict(zip(COLUNAS, valores)), ensure_ascii=False) for valores, _, _ in lanc)))
        notas.append(RessalvaLeitura(codigo='SL_PDF_SEM_FECHAMENTO_GERAL', gravidade='informativo', origens=(origem(1, linhas[0][1]),),
            valores_originais=(json.dumps({'unidades': len(unidades), 'cobrancas': len(boletos), 'data_base': data_base.isoformat(),
                                           'principal': str(sum((b.composicao.total_original for b in boletos), Decimal(0)))}),)))
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas.values()), boletos=tuple(boletos),
                            ressalvas=tuple(notas))


def _telefones(texto):
    """"+55 11 12345678 (+55 11987654321;+55 11 912345678)": fixo e celulares; "+55" sozinho é vazio."""
    m = re.fullmatch(r'(.*?)\s*\((.*)\)', texto)
    brutos = ([m[1]] + m[2].split(';')) if m else [texto]
    lidos, invalidos = [], []
    for b in brutos:
        d = re.sub(r'\D', '', b)
        if re.fullmatch(r'\+55[0-9 ]*', b.strip()) and d.startswith('55'):
            d = d[2:]
        if not d:
            continue
        if len(d) in (10, 11) and d[0] != '0':
            lidos.append((d[:2], d[2:]))
        elif len(d) in (8, 9):
            lidos.append(('', d))
        else:
            invalidos.append(b.strip())
    return lidos, invalidos


def _endereco(linhas):
    """Duas linhas: logradouro e "BAIRRO - CIDADE - UF - CEP"; nada é completado."""
    if not linhas:
        return None
    logradouro = linhas[0]
    m = re.fullmatch(r'(.+?),\s*([0-9]+[A-Za-z]?|S/N)(?:\s*-\s*(.*))?', logradouro, re.I)
    resto = linhas[1] if len(linhas) > 1 else ''
    r = re.fullmatch(r'(.*?) - (.*?) - ([A-Z]{2}) - ([0-9]{8})', resto)
    return Endereco(logradouro=m[1] if m else logradouro, numero=m[2] if m else '', complemento=(m[3] or '') if m else '',
                    bairro=r[1] if r else '', cidade=r[2] if r else '', uf=r[3] if r else '', cep=r[4] if r else '')


class LeitorSuperlogicaW045A:
    formato_id = FORMATO_CONTATOS

    def __init__(self, nome_impresso, codigo_relatorio):
        self.nome_impresso, self.codigo_relatorio = nome_impresso, codigo_relatorio

    def ler(self, conteudo, *, contexto):
        doc = _Documento(conteudo, 'W045A', self.nome_impresso, self.codigo_relatorio)
        linhas = doc.linhas
        if len(linhas) < 3 or tuple(p[0] for p in linhas[1][2]) != ('Status da unidade: Inadimplente;',):
            falha('FILTRO_INVALIDO', 1)
        limites, registros, total, atual_unidade = None, [], None, None
        for pi, y, partes in linhas[2:]:
            textos = tuple(p[0] for p in partes)
            if textos == COLUNAS_CONTATOS:
                if limites is None:
                    limites = _bandas(partes)
                elif any(abs(a - b) > 2 for a, b in zip(limites, _bandas(partes))):
                    falha('COLUNAS_DESLOCADAS', pi)
                continue
            if total is not None:
                falha('CONTEUDO_APOS_TOTAL', pi)
            if len(partes) == 1 and (m := re.fullmatch(r'Total de Contatos: ([0-9]+)', textos[0])):
                total = int(m[1])
                continue
            if limites is None:
                falha('CONTEUDO_ANTES_DO_CABECALHO', pi)
            celulas = {}
            for p in partes:
                c = _coluna(p[1], limites)
                if c in celulas:
                    falha('CELULAS_SOBREPOSTAS', pi)
                celulas[c] = p[0]
            if 2 in celulas:
                # Linha principal do contato: nome e papel sempre presentes.
                if celulas[2] not in PAPEIS or 1 not in celulas:
                    falha('CONTATO_INVALIDO', pi)
                if 0 in celulas:
                    u = UNIDADE_CONTATO.fullmatch(celulas[0])
                    if u is None:
                        falha('UNIDADE_INVALIDA', pi)
                    atual_unidade = (u[2], u[1], celulas[0], celulas.get(6, ''))
                elif atual_unidade is None or celulas.get(6, atual_unidade[3]) != atual_unidade[3]:
                    # Demais contatos da unidade: sem rótulo de unidade, mesma fração.
                    falha('CONTATO_SEM_UNIDADE', pi)
                registros.append({'unidade': atual_unidade, 'nome': ' '.join(celulas[1].split()), 'papel': celulas[2],
                                  'endereco': [celulas[3]] if 3 in celulas else [], 'documento': celulas.get(4, ''),
                                  'emails': [celulas[5]] if 5 in celulas else [], 'telefones': [],
                                  'pagina': pi, 'y': y, 'linhas': [dict(celulas)]})
                continue
            # Continuação: telefones (sob o nome), segunda linha do endereço, e-mails adicionais.
            if not registros or set(celulas) - {1, 3, 5}:
                falha('CONTINUACAO_INVALIDA', pi)
            r = registros[-1]
            r['linhas'].append(dict(celulas))
            if 1 in celulas:
                if r['telefones']:
                    falha('TELEFONES_REPETIDOS', pi)
                r['telefones'].append(celulas[1])
            if 3 in celulas:
                r['endereco'].append(celulas[3])
                if len(r['endereco']) > 2:
                    falha('ENDERECO_INESPERADO', pi)
            if 5 in celulas:
                r['emails'].append(celulas[5])
        if total is None:
            falha('TOTAL_AUSENTE')
        if total != len(registros):
            falha('TOTAL_DIVERGENTE')
        unidades, pessoas, notas, proprietarios = {}, [], [], {}
        for r in registros:
            proprietarios.setdefault(r['unidade'][:2], []).append(r) if r['papel'] == 'Proprietário' else None
        for r in registros:
            o = doc.origem(contexto, FORMATO_CONTATOS, r['pagina'], r['y'])
            bloco, numero, rotulo, fracao = r['unidade']
            u = unidade_canonica(bloco, numero, contexto, o)
            unidades.setdefault(u.id, u)
            original = json.dumps({'unidade': rotulo, 'fracao': fracao, 'linhas': r['linhas']}, ensure_ascii=False)
            donos = proprietarios.get((bloco, numero), [])
            if r['papel'] != 'Proprietário' or len(donos) != 1:
                # Papel diferente de Proprietário, ou unidade com mais de um: preservado e não associado.
                notas.append(RessalvaLeitura(codigo='SL_CONTATO_NAO_ASSOCIAVEL', gravidade='informativo', registro_id=u.id,
                                             origens=(o,), valores_originais=(original,)))
                continue
            documento = normalizar_documento(r['documento']) if r['documento'] else None
            if r['documento'] and documento is None:
                notas.append(RessalvaLeitura(codigo='SL_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', registro_id=u.id,
                                             origens=(o,), valores_originais=(r['documento'],)))
            telefones, invalidos = _telefones(r['telefones'][0]) if r['telefones'] else ([], [])
            if invalidos:
                notas.append(RessalvaLeitura(codigo='TELEFONE_INVALIDO_OU_SEM_DDD', registro_id=u.id, origens=(o,),
                                             valores_originais=tuple(invalidos)))
            telefones = list(dict.fromkeys(telefones))
            emails, emails_invalidos = segmentar_emails([';'.join(r['emails'])]) if r['emails'] else ([], [])
            if emails_invalidos:
                notas.append(RessalvaLeitura(codigo='EMAIL_NAO_SEGMENTADO', registro_id=u.id, origens=(o,),
                                             valores_originais=tuple(emails_invalidos)))
            if len(telefones) > 5 or len(emails) > 3:
                notas.append(RessalvaLeitura(codigo='SL_CONTATOS_EXCEDENTES_PRESERVADOS', gravidade='informativo',
                    registro_id=u.id, origens=(o,), valores_originais=tuple(f'{d}{n}' for d, n in telefones[5:]) + tuple(emails[3:])))
            pessoas.append(Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(r['nome'])), unidade_id=u.id,
                nome=r['nome'], relacao_unidade=CONTATO_UNIDADE, origem=o,
                evidencias_documentais=(EvidenciaDocumento(documento=documento, origem=o),) if documento else (),
                contato=Contato(telefones=tuple(Telefone(ddd=d, numero=n) for d, n in telefones[:5]),
                                emails=tuple(e.lower() for e in emails[:3]), origem=o,
                                **({'endereco': _endereco(r['endereco'])} if r['endereco'] else {}))))
            notas.append(RessalvaLeitura(codigo='SL_CONTATO_ORIGINAL', gravidade='informativo', registro_id=u.id,
                                         origens=(o,), valores_originais=(original,)))
        if not pessoas:
            falha('CADASTRO_VAZIO')
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas), boletos=(), ressalvas=tuple(notas))


def eh_superlogica_pdf(conteudo):
    try:
        return identificar(conteudo)[0]
    except ErroLeitura:
        return None


def leitor(perfil, cadastro):
    classe = LeitorSuperlogicaW045A if cadastro else LeitorSuperlogicaW002D
    return classe(perfil['nome_impresso'], perfil['codigo_relatorio'])


def reconhecer(conteudo, perfis, *, cadastro=False, escolha=None):
    """Relatório, nome e código impressos; o documento é lido inteiro antes do aceite."""
    from .text_support import ContextoLeitura
    relatorio, nome, codigo = identificar(conteudo)
    if relatorio != ('W045A' if cadastro else 'W002D'):
        raise ErroLeitura('CADASTRO_NO_CAMPO_DE_INADIMPLENCIA' if relatorio == 'W045A' else 'INADIMPLENCIA_NO_CAMPO_DE_CADASTRO')
    candidatos = [p for p in perfis.values() if p.get('familia') == 'superlogica_pdf'
                  and ' '.join(p['nome_impresso'].split()).casefold() == nome.casefold() and p['codigo_relatorio'] == codigo]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    formato = FORMATO_CONTATOS if cadastro else FORMATO
    leitor(perfil, cadastro).ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], formato, 'identificacao', perfil['id']))
    return (dict(perfil, identificacao_diagnostica='relatorio_nome_e_codigo_impressos_no_documento'), codigo, formato)
