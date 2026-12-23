"""Família BBZ: XLSX estrutural, componentes assinados e fechamento em seis colunas.

Não contém identidade de condomínio, prazo de cobrança ou regra por marcador.
"""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import BytesIO
import json
import re

from openpyxl import load_workbook

from conversor.adapters.document_probe import LimitesSondagem, SondadorLocal
from conversor.adapters.pdf_texto import texto_layout
from conversor.domain.canonical import (
    Apontamento, Boleto, Composicao, ItemComposicao, LoteCanonico, Origem,
    Pessoa, RessalvaLeitura, Unidade,
)
from conversor.domain.identity import chave_unidade
from .text_support import ErroLeitura, id_estavel

CABECALHO = ('Recibo','Vencimento','Emissão','Conta','Histórico','Moeda',
             'Valor Original','Valor Principal','Multa','Correção','Juros','Total')
IDENTIDADE = re.compile(r'^Condom[ií]nio:\s*([0-9]+)\s*-\s*(.+)$', re.I)
UNIDADE = re.compile(r'^Bloco:\s*(\S+)\s+Unidade:\s*(\S+)\s+(.+)$', re.I)
# Emissão XLSX que imprime só bloco e unidade, sem o nome do devedor (ex.: SELL, Vivaz Lapa). A unidade
# fica retida até a associação cadastral trazer o nome do registro único da unidade.
NOME_AUSENTE = 'nome_ausente_no_cabecalho_financeiro'
UNIDADE_SEM_NOME = re.compile(r'^Bloco:\s*(\S+)\s+Unidade:\s*(\S+)$', re.I)
PERIODO = re.compile(r'^Per[ií]odo de (\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}) a (\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2})$',re.I)
CONTAGEM = re.compile(r'^Quantidade de unidade\(s\) em aberto:\s*([0-9]+)$', re.I)
RECIBO = re.compile(r'^(?:(A|AJ|J|AE)\s+)?([0-9]+)$')
ZERO = (Decimal('0.00'),) * 6


def falha(codigo, linha=None):
    raise ErroLeitura(codigo, linha=linha)


def texto(valor):
    return str(valor).strip() if valor is not None else ''


def carregar(conteudo, permitir_protegido=False, permitir_sem_fechamento=False):
    if conteudo.startswith(b'%PDF-'):
        return carregar_pdf(conteudo, permitir_protegido=permitir_protegido,
                            permitir_sem_fechamento=permitir_sem_fechamento)
    sonda = SondadorLocal().sondar(conteudo, arquivo_id='verificacao_xlsx')
    if sonda.tipo != 'xlsx' or sonda.bloqueios or not sonda.completo:
        falha('XLSX_NAO_EXTRAIVEL_COM_SEGURANCA')
    try:
        livro = load_workbook(BytesIO(conteudo), data_only=False, keep_links=False)
    except Exception:
        falha('XLSX_INVALIDO')
    try:
        if len(livro.worksheets) != 1:
            falha('FORMATO_AMBIGUO')
        aba = livro.worksheets[0]
        if any(c.data_type == 'f' for row in aba for c in row):
            falha('BBZ_FORMULA_SEM_VALIDACAO')
        if any(c.value is not None for row in aba for c in row[12:]):
            falha('BBZ_COLUNAS_NAO_RECONHECIDAS')
        for n in (1,2):
            if any(c.value is not None for c in aba[n][1:]):falha('BBZ_CABECALHO_AMBIGUO',n)
        identidade = IDENTIDADE.fullmatch(texto(aba['A2'].value))
        periodo = PERIODO.fullmatch(texto(aba['A1'].value))
        if not identidade or not periodo:
            falha('FORMATO_DESCONHECIDO')
        try:
            inicio,fim = [datetime.strptime(v,'%d/%m/%Y %H:%M:%S') for v in periodo.groups()]
            if inicio > fim:raise ValueError
        except ValueError:
            falha('BBZ_PERIODO_INVALIDO',1)
        headers = [row[0].row for row in aba if tuple(texto(c.value) for c in row[:12]) == CABECALHO]
        if not headers or not any(texto(row[4].value) == 'Total do condomínio :' for row in aba):
            falha('FORMATO_DESCONHECIDO')
        return livro,aba,identidade
    except Exception:
        livro.close()
        raise


def identificar(conteudo, permitir_protegido=False, permitir_sem_fechamento=False):
    livro,aba,identidade = carregar(conteudo, permitir_protegido=permitir_protegido,
                                    permitir_sem_fechamento=permitir_sem_fechamento)
    try:
        return identidade[1],identidade[2]
    finally:
        livro.close()


def moeda(valor, linha):
    # Excel armazena números binários; converter representação antes de calcular.
    # Nunca fazer contas/igualdade monetária com float ou arredondar divergências.
    if isinstance(valor,bool) or not isinstance(valor,(int,float,Decimal,str)):
        falha('BBZ_VALOR_MONETARIO_INVALIDO',linha)
    try:
        v = Decimal(str(valor))
        if not v.is_finite() or v != v.quantize(Decimal('.01')):
            raise InvalidOperation
        return v.quantize(Decimal('.01'))
    except (InvalidOperation,ValueError):
        falha('BBZ_VALOR_MONETARIO_INVALIDO',linha)


def data_fonte(valor, linha):
    if isinstance(valor,datetime):
        if valor.time().isoformat() != '00:00:00':falha('BBZ_DATA_COM_HORA',linha)
        return valor.date()
    if type(valor) is date:return valor
    if isinstance(valor,str):
        for fmt in ('%d/%m/%Y','%Y-%m-%d'):
            try:return datetime.strptime(valor,fmt).date()
            except ValueError:pass
    falha('BBZ_DATA_INVALIDA',linha)


def somar(vetores):
    resultado = ZERO
    for vetor in vetores:
        resultado = tuple(a+b for a,b in zip(resultado,vetor,strict=True))
    return resultado


class _PDFCell:
    def __init__(self,value): self.value=value; self.data_type='s'; self.number_format='General'


class _PDFRow(list):
    def __init__(self,numero,valores,origem,subtotal_observado=None,total_derivado=False,zero_omitido=False,
                 total_implicito=False):
        super().__init__(_PDFCell(v) for v in valores)
        self.row=numero; self.origem_pdf=origem
        self.total_implicito=total_implicito
        self.subtotal_observado=subtotal_observado
        self.total_derivado=total_derivado
        self.zero_omitido=zero_omitido
        for cell in self: cell.row=numero


class _PDFSheet:
    title='PDF'
    pdf=True
    def __init__(self,rows,identidade,periodo,cabecalhos_unidade):
        self.rows=rows; self._cells={'A1':_PDFCell(periodo),'A2':_PDFCell(identidade)}
        self.cabecalhos_unidade=cabecalhos_unidade
    def __iter__(self): return iter(self.rows)
    def __getitem__(self,key): return self._cells[key]


class _PDFBook:
    worksheets=()
    def __init__(self,aba): self.worksheets=[aba]
    def close(self): pass


# Lançamento: recibo, datas/códigos numéricos opcionais, conta numérica (último
# token puramente numérico) e início do histórico.
CONTA_HISTORICO = re.compile(r'^\s*(?:(?:A|AJ|J|AE)\s+)?\d{5,}\s+(?:(?:\d{2}/\d{2}/\d{4}|\d+)\s+)*?'
                             r'(?P<conta>\d{1,6})\s+(?!\d+\s)(?=\S)')
# Widget flutuante do portal (glifo de uso privado + "Atendimento"): moldura visual.
SOBREPOSICAO_ATENDIMENTO = re.compile(r'\s*[-]\s*Atendimento\b', re.I)
DISTANCIA_MAXIMA_CONTINUACAO = 2


def limpar_sobreposicao(valor):
    return SOBREPOSICAO_ATENDIMENTO.sub(' ', valor).strip()


def _anexar_continuacoes(lancamentos, continuacoes):
    """Histórico quebrado em várias linhas, centralizado verticalmente no lançamento.

    Cada linha de continuação alinhada à coluna do histórico pertence ao
    lançamento mais próximo do mesmo bloco (sem cruzar subtotal, unidade ou
    cabeçalho). Empate de distância em texto não monetário não é resolvido:
    a linha é ignorada e o histórico continua incompleto (descrição neutra).
    Linhas monetárias mantêm o vínculo legado com o lançamento anterior.
    """
    anexos = {}
    for li, bloco, inicio, fim, texto_linha, monetaria, legado in continuacoes:
        texto_linha = limpar_sobreposicao(texto_linha)
        if not texto_linha:
            continue
        anterior = next((l for l in reversed(lancamentos) if l[0] < li and l[1] == bloco), None)
        seguinte = next((l for l in lancamentos if l[0] > li and l[1] == bloco), None)
        opcoes = sorted((abs(li - l[0]), l is not anterior, l) for l in (anterior, seguinte)
                        if l is not None and l[3] is not None and abs(inicio - l[3]) <= 4 and fim <= l[4] + 1
                        and (monetaria or abs(li - l[0]) <= DISTANCIA_MAXIMA_CONTINUACAO))
        if monetaria:
            if opcoes:
                alvo = opcoes[0][2][2]
            elif legado is not None:
                alvo = legado
            else:
                falha('BBZ_LINHA_NAO_RECONHECIDA', li)
        else:
            if not opcoes or (len(opcoes) == 2 and opcoes[0][0] == opcoes[1][0]):
                continue
            alvo = opcoes[0][2][2]
        anexos.setdefault(id(alvo), (alvo, []))[1].append((li, texto_linha))
    linha_de = {id(l[2]): l[0] for l in lancamentos}
    for alvo, partes in anexos.values():
        li_lanc = linha_de.get(id(alvo), 0)
        acima = [t for l, t in sorted(partes) if l < li_lanc]
        abaixo = [t for l, t in sorted(partes) if l > li_lanc]
        valor = ''
        for parte in (p for p in (*acima, texto(alvo[4].value), *abaixo) if p):
            # Quebra visual logo após hífen não introduz espaço no texto original.
            valor = valor + parte if not valor or valor.endswith('-') else valor + ' ' + parte
        alvo[4].value = valor or None


def _abrir_pdf_protegido(conteudo):
    """PDF BBZ protegido que abre com senha vazia e EXTRACT explícito, nos limites da sondagem.

    Não remove a proteção, não grava cópia e não aceita senha informada.
    """
    from pypdf import PdfReader
    from pypdf.constants import UserAccessPermissions
    limites=LimitesSondagem()
    if len(conteudo)>limites.bytes_arquivo: falha('LIMITE_ARQUIVO_EXCEDIDO')
    try:
        pdf=PdfReader(BytesIO(conteudo),strict=True)
        if not pdf.is_encrypted or not pdf.decrypt('') or not pdf.user_access_permissions & UserAccessPermissions.EXTRACT:
            falha('BBZ_PDF_EXTRACAO_NAO_AUTORIZADA')
        if not pdf.pages: falha('PDF_INVALIDO')
        if len(pdf.pages)>limites.paginas: falha('LIMITE_ARQUIVO_EXCEDIDO')
        textos=[]; caracteres=0
        for pagina in pdf.pages:
            stream=pagina.get_contents()
            if stream is not None and len(stream.get_data())>limites.bytes_stream_pdf:
                falha('LIMITE_ARQUIVO_EXCEDIDO')
            texto_pagina=pagina.extract_text() or ''
            caracteres+=len(texto_pagina)
            if not texto_pagina.strip(): falha('PDF_NAO_EXTRAIVEL_COM_SEGURANCA')
            if caracteres>limites.caracteres: falha('LIMITE_ARQUIVO_EXCEDIDO')
            textos.append(texto_pagina)
    except ErroLeitura: raise
    except Exception: falha('PDF_INVALIDO')
    return pdf,textos


# "Relação Analítica de Pendentes Atualizado Monetariamente": cabeçalho de unidade repetido
# no topo de cada página, recibo continuado com vencimento/emissão repetidos, lançamentos
# seguintes só com conta, e fechamento com contagem, totais e resumo por tipo de processo.
TITULO_ANALITICO = 'Relação Analítica de Pendentes Atualizado Monetariamente'
PERIODO_ANALITICO = re.compile(r'Per[ií]odo de:\s*(\d{2}/\d{2}/\d{4})\s+até\s+(\d{2}/\d{2}/\d{4})')
FECHAMENTO_ANALITICO = re.compile(r'^Quantidade de Unidades inadimplentes do Condom[ií]nio:\s*(\d+)\s+Total:', re.I)
PROCESSO_ANALITICO = re.compile(r'^(Acordo(?: Extrajudicial| Judicial)?|Jurídico|Depósito identificado|Boleto bancário|Protesto)'
                                r'\s+(\d+)\s+(-?(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2})$')
MOLDURA_ANALITICA = re.compile(r'^(Relação Analítica de Pendentes|Per[ií]odo de:|Condom[ií]nio:|Legenda:|original\s+principal)')
# Variante de rótulos do mesmo relatório para associações de loteamento: ASSOCIACAO, QUADRA e LOTE
# no lugar de Condomínio, Bloco e Unidade. Só vale com o documento inteiro na variante; quadra e
# lote continuam textuais como bloco e unidade originais.
ASSOCIACAO_ANALITICA = re.compile(r'(?m)^\s*ASSOCIACAO:\s*\d+\s*-')
ROTULOS_PADRAO_ANALITICOS = re.compile(r'(?m)^\s*(?:Condom[ií]nio:|Bloco:|Total da Unidade:|Quantidade de Unidades inadimplentes)')
ROTULOS_ASSOCIACAO = (
    (re.compile(r'^(\s*)ASSOCIACAO:'), r'\1Condomínio:'),
    (re.compile(r'^(\s*)QUADRA:(\s*\S+\s+)LOTE:'), r'\1Bloco:\2Unidade:'),
    (re.compile(r'^(\s*)Total da LOTE:'), r'\1Total da Unidade:'),
    (re.compile(r'^(\s*)Quantidade de LOTEs inadimplentes do ASSOCIACAO:'), r'\1Quantidade de Unidades inadimplentes do Condomínio:'))


def _rotulos_associacao(texto):
    linhas = []
    for linha in texto.splitlines():
        for padrao, troca in ROTULOS_ASSOCIACAO:
            linha = padrao.sub(troca, linha, count=1)
        linhas.append(linha)
    return '\n'.join(linhas)


def carregar_pdf(conteudo, permitir_protegido=False, permitir_sem_fechamento=False):
    """Projeta o relatório BBZ textual em linhas comuns, guardando página/linha."""
    from pypdf import PdfReader
    sonda=SondadorLocal().sondar(conteudo,arquivo_id='verificacao_pdf')
    protegido=(permitir_protegido and sonda.tipo=='pdf_texto' and
               tuple(sonda.bloqueios)==('DOCUMENTO_PROTEGIDO',))
    if not protegido and (sonda.tipo!='pdf_texto' or sonda.bloqueios or not sonda.completo):
        falha('PDF_NAO_EXTRAIVEL_COM_SEGURANCA')
    if protegido:
        pdf,textos=_abrir_pdf_protegido(conteudo)
    try:
        if not protegido:
            pdf=PdfReader(BytesIO(conteudo),strict=True)
            if pdf.is_encrypted or not pdf.pages: falha('PDF_INVALIDO')
            # A sondagem acima já extraiu o texto simples de todas as páginas e só passa
            # sem bloqueio quando nenhuma página está vazia: fragmentos == páginas.
            if len(sonda.fragmentos)!=len(pdf.pages): falha('PDF_NAO_EXTRAIVEL_COM_SEGURANCA')
            textos=[f.texto for f in sonda.fragmentos]
        all_text='\n'.join(textos).replace('\xa0',' ')
        digest=sha256(conteudo).hexdigest()
        analitico=TITULO_ANALITICO in all_text
        if protegido and not analitico: falha('FORMATO_DESCONHECIDO')
        associacao=analitico and ASSOCIACAO_ANALITICA.search(all_text) is not None
        if associacao:
            if ROTULOS_PADRAO_ANALITICOS.search(all_text): falha('BBZ_ROTULOS_MISTOS')
            all_text=_rotulos_associacao(all_text)
        rotulos=_rotulos_associacao if associacao else (lambda texto: texto)
        im=re.search(r'(?im)^.*?Condom[ií]nio:\s*(\d+)\s*-\s*([^\r\n]+)',all_text)
        if analitico:
            # O nome termina antes do bloco de rótulos à direita da mesma linha impressa.
            im=next((m for linha in rotulos(texto_layout(pdf.pages[0],digest=digest,indice=1).replace('\xa0',' ')).splitlines()
                     if (m:=re.match(r'^\s*Condom[ií]nio:\s*(\d+)\s*-\s*(.+?)(?:\s{2,}|\s*$)',linha))),None)
            pa=PERIODO_ANALITICO.search(all_text)
            pm=(None,pa[1]+' 00:00:00',pa[2]+' 23:59:59') if pa else None
        else:
            pm=re.search(r'(\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2})\s+(?:a\s+)?(\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2})',all_text)
        if not im or not pm: falha('FORMATO_DESCONHECIDO')
        inicio=datetime.strptime(pm[1],'%d/%m/%Y %H:%M:%S'); fim=datetime.strptime(pm[2],'%d/%m/%Y %H:%M:%S')
        if inicio > fim:
            falha('BBZ_PERIODO_INVALIDO')
        identity=f"Condomínio: {im[1]} - {im[2].strip()}"
        rows=[]; headers=0; count_units=0; seq=0; active_receipt_id=None; active_receipt_token=None
        unidade_aberta=None; recibo_aberto=None; fechamento_visto=False; tabela_processos=False; processos=[]
        ultima_fechada=None; cabecalho_residual=False; paginas_residuais=set()
        lancamentos_recibo=0; ultimo_lancamento=None
        def fechar_recibo_unico(li):
            # Recibo de um único lançamento pode vir sem "Total do recibo:"; o total é o próprio
            # lançamento (mesma linha de origem) e o total da unidade continua conferindo a soma.
            if lancamentos_recibo!=1 or ultimo_lancamento is None: falha('BBZ_RECIBO_NAO_FECHADO',li)
            rows.append(_PDFRow(ultimo_lancamento.row,('Total do Recibo:',None,None,None,None,'R$',
                *(c.value for c in ultimo_lancamento[6:12])),ultimo_lancamento.origem_pdf,total_implicito=True))
        starts=(8,23,39,52,61,89,100,114,129,139,152,162)
        header_token=re.compile(r'Recibo|Vencimento|Emiss[aã�o]+|Conta|Hist[oó]rico|Moeda|Valor|Multa|Corre[cç][aã]o|Atualiza[cç][aã]o|Juros|Total',re.I)
        money_re=re.compile(r'-?(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}')
        def pdf_money(value): return Decimal(value.replace('.','').replace(',','.'))
        def colunas_monetarias(matches,bounds):
            inicios=bounds[6:12]
            indices=[min(range(6),key=lambda i:abs(m.start()-inicios[i])) for m in matches]
            return indices,all(abs(m.start()-inicios[i])<=8 for m,i in zip(matches,indices))
        for pi,page in enumerate(pdf.pages,1):
            lines=rotulos(texto_layout(page,digest=digest,indice=pi).replace('\xa0',' ')).splitlines()
            bloco_pagina=0; lancamentos_pagina=[]; continuacoes=[]
            shift=None; bounds=None;header_completo=False;last_receipt_row=None
            for line in lines:
                if 'Vencimento' in line and 'Conta' in line and 'Moeda' in line:
                    matches=list(header_token.finditer(line))
                    if len(matches)>=12:
                        bounds=(0,)+tuple(m.start() for m in matches[1:12])
                        header_completo=True
                    else:
                        m=re.search(r'Vencimento',line); shift=m.start()-23 if m else 0
                    break
            if bounds is None and shift is None:
                first_currency=next((m for line in lines
                    if re.match(r'^(?:(?:A|AJ|J|AE)\s+)?\d{5,}\s+',line.strip())
                    and (m:=re.search(r'R\$',line))),None)
                if first_currency is not None: shift=first_currency.start()-89
            if bounds is None and shift is None:
                first_data=next((re.search(r'\d{2}/\d{2}/\d{4}',line) for line in lines
                    if re.match(r'^(?:(?:A|AJ|J|AE)\s+)?\d{5,}\s+',line.strip())
                    and re.search(r'\d{2}/\d{2}/\d{4}',line)),None)
                if first_data is not None: shift=first_data.start()-23
            if shift is None:
                dm=next((m for line in lines if (m:=re.search(r'\d{2}/\d{2}/\d{4}',line))),None)
                shift=(dm.start()-23) if dm else 0
            if bounds is None: bounds=tuple(x+(shift or 0) for x in starts)
            if not header_completo:
                amostra=next((tuple(m for m in money_re.finditer(linha) if m.start()>=bounds[5])
                    for linha in lines if re.match(r'^(?:(?:A|AJ|J|AE)\s+)?\d{5,}\s+',linha.strip())
                    and len(tuple(m for m in money_re.finditer(linha) if m.start()>=bounds[5]))==6),None)
                if amostra:
                    ajustados=list(bounds);ajustados[6:12]=[m.start() for m in amostra];bounds=tuple(ajustados)
            for li,line in enumerate(lines,1):
                raw=line.strip()
                if not raw: continue
                seq+=1
                if 'Vencimento' in raw and 'Conta' in raw and 'Moeda' in raw:
                    headers+=1; bloco_pagina+=1; continue
                if analitico:
                    if MOLDURA_ANALITICA.match(raw) or 'Página' in raw: continue
                    if fechamento_visto:
                        # Depois do fechamento só o resumo por tipo de processo, sem vínculo a unidade.
                        if re.fullmatch(r'Tipo do processo\s+Qtde de unidades\s+Valor total',raw):
                            tabela_processos=True; continue
                        pm_proc=PROCESSO_ANALITICO.fullmatch(re.sub(r'\s+',' ',raw))
                        if not tabela_processos or not pm_proc: falha('BBZ_CONTEUDO_APOS_FECHAMENTO',li)
                        processos.append({'tipo':pm_proc[1],'unidades':int(pm_proc[2]),
                                          'valor_total':pdf_money(pm_proc[3]),'pagina':pi,'linha':li})
                        continue
                    if fm:=FECHAMENTO_ANALITICO.match(raw):
                        vals=[m.group() for m in money_re.finditer(line) if m.start()>=bounds[5]]
                        if len(vals)!=6 or unidade_aberta is not None: falha('BBZ_CONTAGEM_OU_FECHAMENTO_INVALIDO',li)
                        rows.append(_PDFRow(seq,(f'Quantidade de unidade(s) em aberto: {fm[1]}',None,None,None,
                            'Total do condomínio :','R$',*(pdf_money(v) for v in vals)),(pi,li)))
                        fechamento_visto=True; last_receipt_row=None; bloco_pagina+=1
                        continue
                    if raw.startswith('Total do recibo:'):
                        line=line.replace('Total do recibo:','Total do Recibo:',1); raw=line.strip()
                    elif raw.startswith('Total da Unidade:'):
                        line=line.replace('Total da Unidade:','Total Geral da Unidade:',1); raw=line.strip()
                    if cabecalho_residual and (raw.startswith(('Total do Recibo:','Total Geral da Unidade:'))
                            or ('R$' in line and re.match(r'^\s*(?:[A-Z]{1,2}\s+)?\d{1,9}\s',line))):
                        falha('BBZ_LANCAMENTO_APOS_CABECALHO_REPETIDO',li)
                    if UNIDADE.fullmatch(raw):
                        # O documento do cabeçalho financeiro não é usado: identidade documental vem do cadastro.
                        raw=re.sub(r'\s+(?:CPF|CNPJ)\s*:\s*[\d./-]*$','',raw)
                        cabecalho_residual=False
                        if unidade_aberta is None and ultima_fechada==(raw,pi-1):
                            # Emissão paginada por unidade ("Página 2 de 2"): a folha seguinte à unidade já
                            # totalizada só repete o cabeçalho (contatos transbordados). Não abre outra unidade;
                            # lançamento ou total depois dele bloqueia.
                            cabecalho_residual=True; ultima_fechada=None; bloco_pagina+=1; paginas_residuais.add(pi); continue
                        if unidade_aberta is not None:
                            if unidade_aberta[0]!=raw or unidade_aberta[1]==pi:falha('BBZ_UNIDADE_NAO_FECHADA',li)
                            # Mesma unidade continuada na página seguinte: o cabeçalho repetido não abre outra.
                            bloco_pagina+=1; last_receipt_row=None; continue
                        unidade_aberta=(raw,pi)
                    elif raw.startswith('Total Geral da Unidade:'):
                        if recibo_aberto is not None: fechar_recibo_unico(li); recibo_aberto=None
                        ultima_fechada=(unidade_aberta[0],pi) if unidade_aberta is not None else None
                        unidade_aberta=None
                    elif raw.startswith('Total do Recibo:'):
                        recibo_aberto=None
                    elif (cm_analitico:=re.match(r'^(\s*)(\d{1,6})\s+(?!(?:[A-Z]{1,2}\s+)?\d{2}/\d{2}/\d{4})\S',line)) and 'R$' in line:
                        # (Recibo de seis dígitos com marcador antes do vencimento não é lançamento seguinte.)
                        # Lançamento seguinte do recibo: só a conta; o número do recibo vem do recibo aberto.
                        if recibo_aberto is None or len(cm_analitico[1])<len(recibo_aberto[0])+1:
                            falha('BBZ_LINHA_NAO_RECONHECIDA',li)
                        prefixo=recibo_aberto[0]+' '
                        line=prefixo+line[len(prefixo):]; raw=line.strip()
                    elif (dm_analitico:=re.match(r'^\s*(\d{5,})\s+(?:([A-Z]{1,2})\s+)?(\d{2}/\d{2}/\d{4})\s+(\S+)\s',line)):
                        if dm_analitico[2] and dm_analitico[2] not in ('A','AJ','J','AE'):
                            # Depósito, boleto, protesto: sem semântica homologada neste leitor.
                            falha('BBZ_RECIBO_OU_MARCADOR_INVALIDO',li)
                        datas=(dm_analitico[2],dm_analitico[3],dm_analitico[4])
                        if recibo_aberto is not None and recibo_aberto[0]!=dm_analitico[1]:
                            fechar_recibo_unico(li); recibo_aberto=None
                        if recibo_aberto is not None and recibo_aberto[0]==dm_analitico[1]:
                            # Recibo continuado na página seguinte: marcador, vencimento e emissão repetidos.
                            if recibo_aberto[1]!=datas or recibo_aberto[2]==pi:
                                falha('BBZ_CONTINUACAO_DE_RECIBO_AMBIGUA',li)
                            inicio=dm_analitico.start(2) if dm_analitico[2] else dm_analitico.start(3)
                            line=line[:inicio]+' '*(dm_analitico.end(4)-inicio)+line[dm_analitico.end(4):]
                        elif recibo_aberto is not None:
                            falha('BBZ_RECIBO_NAO_FECHADO',li)
                        else:
                            recibo_aberto=(dm_analitico[1],datas,pi); lancamentos_recibo=0
                            if dm_analitico[2]:
                                # Marcador impresso entre recibo e vencimento: mesma posição semântica do
                                # marcador antes do recibo no relatório anterior; colunas preservadas.
                                sem=line[:dm_analitico.start(2)]+line[dm_analitico.end(2):]
                                resto=sem.lstrip(); recuo=len(sem)-len(resto); fim_recibo=len(dm_analitico[1])
                                if recuo<1: falha('BBZ_RECIBO_OU_MARCADOR_INVALIDO',li)
                                line=dm_analitico[2]+' '+resto[:fim_recibo]+' '*(recuo-1)+resto[fim_recibo:]
                        raw=line.strip()
                    elif re.match(r'^\s*(?:[A-Z]{1,2}\s+)?\d{5,}\s',line):
                        falha('BBZ_LINHA_NAO_RECONHECIDA',li)
                if m:=UNIDADE.fullmatch(raw):
                    count_units+=1; bloco_pagina+=1
                    last_receipt_row=None
                    rows.append(_PDFRow(seq,(raw,)+(None,)*11,(pi,li)))
                    seq+=1
                    rows.append(_PDFRow(seq,CABECALHO,(pi,li)))
                    continue
                if raw.startswith('Total do Recibo:') or raw.startswith('Total Geral da Unidade:'):
                    matches=[m for m in money_re.finditer(line) if m.start()>=bounds[5]]
                    vals=[m.group() for m in matches]
                    if len(vals) not in (5,6): falha('BBZ_SUBTOTAL_AMBIGUO',li)
                    marker='Total do Recibo:' if raw.startswith('Total do Recibo:') else 'Total Geral da Unidade:'
                    if len(vals)==5:
                        # O relatório corta a extremidade direita da linha em
                        # alguns subtotais. Os cinco campos legíveis continuam
                        # na ordem das colunas; o sexto (Total) é refeito pela
                        # soma dos lançamentos do recibo/unidade.
                        subtotal=[pdf_money(value) for value in vals]+[None]
                        rows.append(_PDFRow(seq,(marker,None,None,None,None,'R$',*subtotal),(pi,li),
                            subtotal_observado=subtotal))
                    else:
                        rows.append(_PDFRow(seq,(marker,None,None,None,None,'R$',*(pdf_money(v) for v in vals)),(pi,li)))
                    last_receipt_row=None; bloco_pagina+=1
                    continue
                rm=re.match(r'^(?:(A|AJ|J|AE)\s+)?(\d{5,})\s+',raw)
                if rm:
                    matches=[m for m in money_re.finditer(line) if m.start()>=bounds[5]]
                    amounts=[m.group() for m in matches]
                    total_derivado=False;zero_omitido=False
                    if len(amounts)==5:
                        if 'Atendimento' in line:
                            # Uma anotação sobreposta desloca a posição textual
                            # das colunas finais. Nesse caso, os cinco valores
                            # íntegros são Original, Principal, Multa, Correção
                            # e Juros; o Total pode estar encoberto/truncado e é
                            # refeito pelos componentes.
                            componentes=[pdf_money(value) for value in amounts]+[None]
                            total_derivado=True
                            componentes[5]=sum(componentes[1:5],Decimal(0))
                        else:
                            slots,alinhados=colunas_monetarias(matches,bounds)
                            if not alinhados or len(set(slots))!=5:falha('BBZ_COMPONENTE_INCOMPLETO',li)
                            componentes=[None]*6
                            for slot,value in zip(slots,amounts):componentes[slot]=pdf_money(value)
                            total_derivado=componentes[5] is None
                            zero_omitido=any(v is None for v in componentes[:5])
                            if total_derivado:
                                componentes[5]=sum((v or Decimal(0) for v in componentes[1:5]),Decimal(0))
                            elif sum(componentes[1:5],Decimal(0))!=componentes[5]:
                                # Quando a extração desloca o último valor para
                                # a coluna Total, confira a sequência como as
                                # cinco primeiras colunas. Se ela fechar pela
                                # regra dos componentes, o Total estava cortado.
                                sequenciais=[pdf_money(value) for value in amounts]
                                componentes=sequenciais+[sum(sequenciais[1:5],Decimal(0))]
                                total_derivado=True;zero_omitido=False
                        componentes=[v if v is not None else Decimal(0) for v in componentes]
                        amounts=[format(v,'.2f').replace('.',',') for v in componentes]
                    if len(amounts)==6:
                        # Coluna de conta/histórico pode conter espaços; as datas
                        # só aparecem na linha inicial do recibo. Data dentro do histórico
                        # (ex.: "CHURRASQUEIRA 05/10/2026") não é vencimento nem emissão:
                        # com conta identificada, só o trecho antes da conta é lido.
                        cm_datas=CONTA_HISTORICO.match(line)
                        dates=re.findall(r'\d{2}/\d{2}/\d{4}',line[:cm_datas.start('conta') if cm_datas else bounds[5]])[:2]
                        dates=(dates+[None,None])[:2]
                        if dates[0]:
                            receipt=(rm[1]+' ' if rm[1] else '')+rm[2]
                            active_receipt_id=rm[2]; active_receipt_token=receipt
                        elif active_receipt_id==rm[2]:
                            receipt=active_receipt_token
                        else:
                            receipt=(rm[1]+' ' if rm[1] else '')+rm[2]
                        acct=line[bounds[3]:bounds[4]].strip() or None
                        hist=line[bounds[4]:bounds[5]].strip() or None
                        inicio_hist=fim_hist=None
                        # Conta numérica e "R$" delimitam o histórico da própria linha;
                        # evita cortes por deslocamento de coluna entre páginas.
                        cm=CONTA_HISTORICO.match(line)
                        if cm and (rs:=line.find('R$',cm.end()))>=cm.end():
                            inicio_hist,fim_hist=cm.end(),rs
                            acct=cm['conta']
                            hist=limpar_sobreposicao(line[inicio_hist:fim_hist]) or None
                        row=(receipt,dates[0],dates[1],acct,hist,'R$',*(pdf_money(v) for v in amounts))
                        rows.append(_PDFRow(seq,row,(pi,li),total_derivado=total_derivado,zero_omitido=zero_omitido))
                        lancamentos_recibo+=1; ultimo_lancamento=rows[-1]
                        last_receipt_row=rows[-1]
                        lancamentos_pagina.append((li,bloco_pagina,rows[-1],inicio_hist,fim_hist))
                    elif any(x.strip() for x in line[bounds[5]:]):
                        falha('BBZ_COMPONENTE_INCOMPLETO',li)
                    continue
                # Cabeçalhos e rodapés de paginação do relatório não carregam
                # dados financeiros. Linhas com valores fora da tabela falham.
                visivel=SOBREPOSICAO_ATENDIMENTO.sub(lambda m:' '*len(m.group()),line)
                inicio=len(visivel)-len(visivel.lstrip())
                if money_re.search(raw) and not any(x in raw for x in ('R$','Página','Pág.')):
                    matches=list(money_re.finditer(line))
                    legado=(last_receipt_row is not None and inicio>=bounds[3] and
                            all(m.start()<bounds[5] for m in matches))
                    continuacoes.append((li,bloco_pagina,inicio,len(visivel.rstrip()),raw,True,
                                         last_receipt_row if legado else None))
                elif not any(x in raw for x in ('Página','Pág.')):
                    continuacoes.append((li,bloco_pagina,inicio,len(visivel.rstrip()),raw,False,None))
            _anexar_continuacoes(lancamentos_pagina,continuacoes)
        if not headers or not rows or count_units==0: falha('FORMATO_DESCONHECIDO')
        pages_with_data={row.origem_pdf[0] for row in rows}
        if pages_with_data|(paginas_residuais-pages_with_data)!=set(range(1,len(pdf.pages)+1)):
            falha('BBZ_PAGINA_SEM_LANCAMENTO')
        # Emissão analítica paginada por unidade não imprime o fechamento do condomínio: só perfil que
        # declara a exceção, com todas as unidades totalizadas (conferido no leitor) e alerta.
        sem_fechamento=analitico and not fechamento_visto
        if sem_fechamento and not permitir_sem_fechamento: falha('BBZ_RELATORIO_INCOMPLETO')
        if sem_fechamento and (unidade_aberta is not None or recibo_aberto is not None):
            falha('BBZ_UNIDADE_NAO_FECHADA')
        aba=_PDFSheet(rows,identity,f'Período de {pm[1]} a {pm[2]}',count_units)
        aba.processos=tuple(processos)
        aba.rotulos_associacao=associacao
        aba.sem_fechamento_condominio=sem_fechamento
        aba.cabecalhos_repetidos=tuple(sorted(paginas_residuais))
        return _PDFBook(aba),aba,IDENTIDADE.fullmatch(identity)
    except ErroLeitura: raise
    except Exception: falha('PDF_INVALIDO')


class _LeitorBBZFinanceiro:
    formato_id = ''
    pdf = False
    permitir_protegido = False
    permitir_sem_fechamento = False

    def ler(self, conteudo, *, contexto):
        if conteudo.startswith(b'%PDF-')!=self.pdf:falha('BBZ_FORMATO_DIVERGENTE')
        livro,aba,identidade = carregar(conteudo, permitir_protegido=self.permitir_protegido,
                                        permitir_sem_fechamento=self.permitir_sem_fechamento)
        try:
            if identidade[1] != contexto.codigo_condominio:
                falha('IDENTIDADE_BBZ_DIVERGENTE')
            digest = sha256(conteudo).hexdigest()
            pdf_sources={r.row:r.origem_pdf for r in aba.rows} if getattr(aba,'pdf',False) else {}
            def origem(linha, intervalo='A:L'):
                if getattr(aba,'pdf',False):
                    pagina,linha_pdf=pdf_sources.get(linha,(1,linha))
                    return Origem(arquivo_id=contexto.arquivo_id,sha256=digest,
                        leitor_versao=contexto.leitor_versao or self.formato_id+'@1',pagina=pagina,linha=linha_pdf,
                        identificador=f'pdf_p{pagina}_l{linha_pdf}')
                return Origem(arquivo_id=contexto.arquivo_id,sha256=digest,
                    leitor_versao=contexto.leitor_versao or self.formato_id+'@1',linha=linha,
                    identificador=f'xlsx_aba1_r{linha}_'+intervalo.replace(':','_'))
            unidades=[];pessoas=[];boletos=[];ressalvas=[];vistos=set();unit_keys=set()
            unidade=None;recibo=None;cabecalho=False;unidade_fechada=True;fechado=False
            totais_recibos=[];totais_unidade=[];fechamentos=[];linha_fechamento=None
            def evidenciar(codigo,linha,dados,registro_id=None):
                if getattr(aba,'pdf',False):
                    fonte=origem(linha)
                    dados={k:v for k,v in dados.items() if k not in ('aba','celula','celulas')}
                    dados.update(pagina=fonte.pagina,linha=fonte.linha)
                    if 'componentes' in dados:
                        dados['componentes']=[{k:v for k,v in item.items() if k not in ('linha','celulas')}
                            | {'pagina':pdf_sources.get(item.get('linha'),(None,None))[0],
                               'linha_fonte':pdf_sources.get(item.get('linha'),(None,None))[1]}
                            for item in dados['componentes']]
                ressalvas.append(RessalvaLeitura(codigo=codigo,gravidade='informativo',registro_id=registro_id,
                    origens=(origem(linha),),valores_originais=(json.dumps(dados,ensure_ascii=False,default=str,sort_keys=True),)))
            for row in aba:
                n=row[0].row
                if not any(c.value is not None for c in row):continue
                valores=tuple(c.value for c in row[:12]);a=texto(valores[0])
                if fechado:falha('BBZ_CONTEUDO_APOS_FECHAMENTO',n)
                if n in (1,2):continue
                if m:=(UNIDADE.fullmatch(a) or (not self.pdf and UNIDADE_SEM_NOME.fullmatch(a))):
                    if not unidade_fechada or recibo:falha('BBZ_UNIDADE_NAO_FECHADA',n)
                    if any(v is not None for v in valores[1:]):falha('BBZ_CABECALHO_UNIDADE_AMBIGUO',n)
                    chave=chave_unidade(m[1],m[2])
                    if chave in unit_keys:falha('BBZ_UNIDADE_DUPLICADA',n)
                    unit_keys.add(chave)
                    unidade=Unidade(id=id_estavel('uni_real',contexto.condominio_id,chave),
                        condominio_id=contexto.condominio_id,administradora_id=contexto.administradora_id,
                        bloco_original=m[1],unidade_original=m[2],chave_normalizada=chave,
                        normalizador_versao='identidade_real_v1',origem=origem(n,'A'))
                    unidades.append(unidade)
                    sem_nome=m.re is UNIDADE_SEM_NOME
                    pessoas.append(Pessoa(id=id_estavel('pessoa_bbz',unidade.id),unidade_id=unidade.id,
                        nome='' if sem_nome else m[3],origem=origem(n,'A'),
                        relacao_unidade=NOME_AUSENTE if sem_nome else 'nome_no_cabecalho_financeiro'))
                    if sem_nome:
                        ressalvas.append(RessalvaLeitura(codigo='BBZ_NOME_AUSENTE_NO_CABECALHO_FINANCEIRO',
                            gravidade='critico',registro_id=unidade.id,origens=(origem(n,'A'),)))
                    unidade_fechada=False;cabecalho=False;totais_recibos=[]
                    evidenciar('BBZ_CABECALHO_UNIDADE_ORIGINAL',n,{'aba':aba.title,'celula':f'A{n}','texto':a},unidade.id)
                    continue
                if tuple(texto(v)for v in valores)==CABECALHO:
                    if unidade is None or unidade_fechada or cabecalho:falha('BBZ_CABECALHO_AMBIGUO',n)
                    cabecalho=True;continue
                if texto(valores[4])=='Total do condomínio :':
                    m=CONTAGEM.fullmatch(a)
                    if (not m or not unidade_fechada or recibo or int(m[1])!=len(unidades)
                            or texto(valores[5])!='R$'or any(v is not None for v in valores[1:4])):
                        falha('BBZ_CONTAGEM_OU_FECHAMENTO_INVALIDO',n)
                    total=tuple(moeda(v,n)for v in valores[6:12])
                    if total!=somar(totais_unidade):falha('BBZ_TOTAL_CONDOMINIO_DIVERGENTE',n)
                    fechado=True;linha_fechamento=n;fechamentos.append({'nivel':'condominio','linha':n,'totais':total})
                    continue
                if a in ('Total do Recibo:','Total Geral da Unidade:'):
                    if unidade is None or unidade_fechada or not cabecalho or texto(valores[5])!='R$':
                        falha('BBZ_SUBTOTAL_FORA_DE_CONTEXTO',n)
                    if any(v is not None for v in valores[1:5]):falha('BBZ_SUBTOTAL_AMBIGUO',n)
                    subtotal_observado=getattr(row,'subtotal_observado',None)
                    if subtotal_observado is not None:
                        esperado=(somar(recibo['vetores']) if a=='Total do Recibo:' and recibo
                            else somar(totais_recibos) if a=='Total Geral da Unidade:' else None)
                        if (esperado is None or any(v is not None and v!=esperado[i]
                                for i,v in enumerate(subtotal_observado)) or
                                any(v is None and esperado[i]!=0 for i,v in enumerate(subtotal_observado[:5]))):
                            falha('BBZ_SUBTOTAL_DIVERGENTE',n)
                        total=esperado
                        codigo=('BBZ_TOTAL_SUBTOTAL_DERIVADO_DOS_COMPONENTES'
                            if subtotal_observado[5] is None else 'BBZ_COMPONENTE_ZERO_OMITIDO_NO_SUBTOTAL')
                        ressalvas.append(RessalvaLeitura(codigo=codigo,gravidade='informativo',
                            registro_id=unidade.id,origens=(origem(n),)))
                    else:
                        total=tuple(moeda(v,n)for v in valores[6:12])
                    if a=='Total do Recibo:':
                        if recibo is None or not recibo['itens']:falha('BBZ_RECIBO_SEM_COMPONENTES',n)
                        if getattr(row,'total_implicito',False):
                            if len(recibo['linhas'])!=1:falha('BBZ_RECIBO_NAO_FECHADO',n)
                            ressalvas.append(RessalvaLeitura(codigo='BBZ_TOTAL_DE_RECIBO_COM_LANCAMENTO_UNICO_NAO_IMPRESSO',
                                gravidade='informativo',registro_id=unidade.id,origens=(origem(n),)))
                        if total!=somar(recibo['vetores']):falha('BBZ_TOTAL_RECIBO_DIVERGENTE',n)
                        rid=id_estavel('boleto_bbz',unidade.id,recibo['id'])
                        boletos.append(Boleto(id=rid,condominio_id=contexto.condominio_id,unidade_id=unidade.id,
                            identificador=recibo['id'],vencimento=recibo['vencimento'],
                            emissao=recibo['emissao'],emissao_original=recibo['emissao_original'],
                            composicao=Composicao(itens=tuple(recibo['itens']),total_original=total[0]),
                            multa=total[2],correcao=total[3],juros=total[4],
                            apontamentos=tuple(recibo['apontamentos']),origens=tuple(recibo['origens'])+(origem(n),)))
                        evidenciar('BBZ_RECIBO_RECONCILIADO',n,{'aba':aba.title,'celulas':f'G{n}:L{n}',
                            'recibo_original':recibo['token'],'colunas':CABECALHO[6:],'totais':total,
                            'componentes':recibo['linhas']},rid)
                        totais_recibos.append(total);recibo=None
                    else:
                        if recibo or not totais_recibos:falha('BBZ_RECIBO_NAO_FECHADO',n)
                        if total!=somar(totais_recibos):falha('BBZ_TOTAL_UNIDADE_DIVERGENTE',n)
                        unidade_fechada=True;totais_unidade.append(total)
                        fechamentos.append({'nivel':'unidade','unidade_id':unidade.id,'linha':n,'totais':total})
                    continue
                if unidade is None or unidade_fechada or not cabecalho:
                    falha('BBZ_LINHA_FORA_DE_CONTEXTO',n)
                if any(c.value is not None for c in row[12:]):falha('BBZ_COLUNAS_NAO_RECONHECIDAS',n)
                if isinstance(valores[0],bool) or not (m:=RECIBO.fullmatch(a)):
                    falha('BBZ_RECIBO_OU_MARCADOR_INVALIDO',n)
                if valores[1] is not None:
                    if recibo:falha('BBZ_RECIBO_NAO_FECHADO',n)
                    chave=(unidade.id,m[2])
                    if chave in vistos:falha('BBZ_RECIBO_DUPLICADO',n)
                    vistos.add(chave)
                    emissao=None;raw_emissao=texto(valores[2])
                    if isinstance(valores[2],(date,datetime)):
                        emissao=data_fonte(valores[2],n)
                    elif valores[2] is not None:
                        evidenciar('BBZ_EMISSAO_BRUTA_NAO_INTERPRETADA',n,{'celula':f'C{n}','valor':raw_emissao},unidade.id)
                    recibo={'id':m[2],'token':a,'vencimento':data_fonte(valores[1],n),'emissao':emissao,
                        'emissao_original':raw_emissao or None,'apontamentos':[],
                        'itens':[],'vetores':[],'origens':[],'linhas':[]}
                    if m[1]:recibo['apontamentos'].append(Apontamento(codigo_original=m[1],
                        namespace_formato=self.formato_id,origem=origem(n,'A')))
                elif recibo is None or recibo['token']!=a or valores[2] is not None:
                    falha('BBZ_CONTINUACAO_DE_RECIBO_AMBIGUA',n)
                vetor=tuple(moeda(v,n)for v in valores[6:12])
                sem_historico = valores[3] is None and valores[4] is None and vetor == ZERO
                if (texto(valores[5])!='R$' or recibo.get('sem_historico') or
                    (sem_historico and recibo['itens']) or
                    (not sem_historico and (not texto(valores[3]) or not isinstance(valores[4],str) or not valores[4].strip()))):
                    falha('BBZ_COMPONENTE_INCOMPLETO',n)
                if sem_historico:
                    recibo['sem_historico']=True
                    evidenciar('BBZ_RECIBO_ZERADO_SEM_HISTORICO',n,{'celulas':f'A{n}:L{n}',
                        'conta_original':None,'historico_original':None},unidade.id)
                if sum(vetor[1:5],Decimal(0))!=vetor[5]:falha('BBZ_TOTAL_COMPONENTE_DIVERGENTE',n)
                if getattr(row,'total_derivado',False):
                    ressalvas.append(RessalvaLeitura(codigo='BBZ_TOTAL_COMPONENTE_DERIVADO_DOS_VALORES',
                        gravidade='informativo',registro_id=unidade.id,origens=(origem(n),)))
                if getattr(row,'zero_omitido',False):
                    ressalvas.append(RessalvaLeitura(codigo='BBZ_COMPONENTE_ZERO_OMITIDO',
                        gravidade='informativo',registro_id=unidade.id,origens=(origem(n),)))
                recibo['itens'].append(ItemComposicao(codigo=f'componente_{n}',valor=vetor[0],
                    descricao_original=valores[4] if valores[4] is not None else '',origem=origem(n,'G')))
                recibo['vetores'].append(vetor);recibo['origens'].append(origem(n))
                recibo['linhas'].append({'linha':n,'celulas':f'A{n}:L{n}',
                    'recibo':a,'conta':texto(valores[3]),'historico':valores[4],
                    'valores':vetor,'formatos':[c.number_format for c in row[6:12]]})
            if not fechado or recibo or not unidades or not unidade_fechada:
                if not getattr(aba,'pdf',False) or recibo or not unidades or not unidade_fechada:
                    falha('BBZ_RELATORIO_INCOMPLETO')
                if len(unidades)!=aba.cabecalhos_unidade:
                    falha('BBZ_CONTAGEM_OU_FECHAMENTO_INVALIDO')
                fechado=True
                linha_fechamento=next((r.row for r in reversed(aba.rows) if r[0].value=='Total Geral da Unidade:'),None)
                if linha_fechamento is None:falha('BBZ_RELATORIO_INCOMPLETO')
            evidenciar('BBZ_FECHAMENTO_RECONCILIADO',linha_fechamento,{'aba':aba.title,
                'identidade_original':texto(aba['A2'].value),'periodo_original':texto(aba['A1'].value),
                'colunas_monetarias':CABECALHO[6:],'fechamentos':fechamentos,
                'unidades':len(unidades),'recibos':len(boletos),
                'fechamento_total_impresso':any(f['nivel']=='condominio' for f in fechamentos)})
            if getattr(aba,'sem_fechamento_condominio',False):
                # Completude do conjunto de unidades não é comprovável pelo documento: alerta, sem
                # alterar elegibilidade; páginas que só repetem o cabeçalho ficam na auditoria.
                ressalvas.append(RessalvaLeitura(codigo='BBZ_FECHAMENTO_CONDOMINIO_AUSENTE',gravidade='alerta',
                    origens=(origem(linha_fechamento),)))
                evidenciar('BBZ_EMISSAO_PAGINADA_POR_UNIDADE',linha_fechamento,{'unidades':len(unidades),
                    'paginas_so_com_cabecalho_repetido':list(getattr(aba,'cabecalhos_repetidos',()))})
            if getattr(aba,'rotulos_associacao',False):
                evidenciar('BBZ_ROTULOS_ASSOCIACAO_QUADRA_LOTE',linha_fechamento,{'rotulos_originais':
                    {'Condomínio':'ASSOCIACAO','Bloco':'QUADRA','Unidade':'LOTE'},
                    'interpretacao':'quadra e lote textuais como bloco e unidade originais'})
            if getattr(aba,'processos',()):
                # Resumo impresso por tipo de processo: os recibos marcados já carregam o apontamento.
                evidenciar('BBZ_RESUMO_DE_PROCESSOS_DO_RELATORIO',linha_fechamento,{'processos':[
                    {k:v for k,v in item.items() if k not in ('pagina','linha')} for item in aba.processos]})
            return LoteCanonico(unidades=tuple(unidades),pessoas=tuple(pessoas),boletos=tuple(boletos),ressalvas=tuple(ressalvas))
        finally:
            livro.close()


class LeitorBBZXLSX(_LeitorBBZFinanceiro):
    formato_id='bbz_inadimplencia_xlsx_v1'


class LeitorBBZPDF(_LeitorBBZFinanceiro):
    formato_id='bbz_inadimplencia_pdf_v1'
    pdf=True

    def __init__(self, permitir_protegido=False, permitir_sem_fechamento=False):
        # Só perfis que declaram a exceção: senha vazia e EXTRACT explícito (ver _abrir_pdf_protegido).
        self.permitir_protegido=bool(permitir_protegido)
        # Só perfis que declaram a emissão paginada por unidade sem fechamento do condomínio.
        self.permitir_sem_fechamento=bool(permitir_sem_fechamento)
