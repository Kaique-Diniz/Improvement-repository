"""ZANGARI: "Relação Analítica de Pendentes" em PDF (rodapé "Recibo do Inadimplência Zero").

Um relatório traz, por unidade, o cabeçalho do devedor (nome, A/C, CPF/CNPJ, locatário),
o endereço de correspondência, os recibos com componentes e os contatos. Só há valores
originais: sem multa, juros ou correção. Cada recibo fecha pela soma dos componentes e cada
unidade pelo total impresso; o rodapé confere a quantidade de unidades, o total geral e o
total por tipo de pendência da legenda (Jurídico, Acordo...).

A marca da legenda (J, AE, A, AJ, D, B, P) fica registrada por recibo, sem alterar a
elegibilidade: o perfil decide. Recibo partido pela quebra de página reaparece com o mesmo
número e é unido ao anterior. Competência não é inferida do histórico (fica na auditoria).
Endereço de correspondência e locatário não substituem endereço físico nem devedor.

PDF protegido só para o perfil que declara "zangari_pdf_protegido_sem_senha" (Ibirapuera Park - Residencial): abre
com senha vazia e permissão EXTRACT explícita, nos limites da sondagem; não remove a proteção, não grava cópia e
não aceita senha informada.
"""
from collections import Counter
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import re

from pypdf import PdfReader

from conversor.adapters.document_probe import LimitesSondagem, SondadorLocal
from conversor.domain.canonical import (Boleto, Composicao, Contato, EvidenciaDocumento, ItemComposicao,
                                        LoteCanonico, Origem, Pessoa, RessalvaLeitura, Telefone, Unidade,
                                        documento_validado)
from conversor.domain.identity import chave_unidade
from conversor.domain.recognition import normalizar_assinatura
from .contact_segments import segmentar_emails
from .passaredo_cadastro import normalizar_documento
from .solaris_xlsx import telefones as segmentar_telefones
from .text_support import ErroLeitura, id_estavel

FORMATO = 'zangari_pendentes_pdf_v1'
TITULO = 'Relação Analítica de Pendentes'
RODAPE = 'Recibo do Inadimplência Zero'
MARCAS = {'A': 'Acordo', 'AE': 'Acordo Extrajudicial', 'AJ': 'Acordo Judicial', 'J': 'Jurídico',
          'D': 'Depósito identificado', 'B': 'Boleto bancário', 'P': 'Protesto'}
DINHEIRO = r'-?(?:[0-9]{1,3}(?:\.[0-9]{3})+|[0-9]+),[0-9]{2}'
CONDOMINIO = re.compile(r'Condom[ií]nio:\s*([0-9]+)\s+-\s+(.+?)\s*$')
UNIDADE = re.compile(r'Bloco:\s*(\S+)\s+Unidade:\s*(\S+)\s+(.*?)(?:\s+-\s+A/C:\s*(.*?))?\s+(CPF|CNPJ):\s*(\S*)'
                     r'(?:\s+-\s+Locat[áa]rio\(a\):\s*(.*?))?\s*$')
RECIBO = re.compile(r'([0-9]{5,9})\s+(?:(' + '|'.join(sorted(MARCAS, key=len, reverse=True)) + r')\s+)?'
                    r'([0-9]{2}/[0-9]{2}/[0-9]{4})\s+([0-9]+)\s+([0-9]+)\s+(\S.*?)\s{2,}(' + DINHEIRO +
                    r')((?:\s+' + DINHEIRO + r'){0,2})\s*$')
COMPONENTE = re.compile(r'([0-9]+)\s+(\S.*?)\s{2,}(' + DINHEIRO + r')((?:\s+' + DINHEIRO + r'){0,2})\s*$')
CONTATO = re.compile(r'(Celular|Telefone comercial|Telefone residencial|Telefone|E-mail):\s*')
RESUMO = re.compile(r'Quantidade de Unidades inadimplentes do Condom[ií]nio:\s*([0-9]+)\s+Total:\s*(' + DINHEIRO + r')')
RESUMO_TIPO = re.compile(r'(' + '|'.join(sorted(MARCAS.values(), key=len, reverse=True)) + r')\s+([0-9]+)\s+(' +
                         DINHEIRO + r')\s*$', re.I)


def falha(codigo, pagina=None, linha=None):
    raise ErroLeitura('ZGR_' + codigo, pagina=pagina, linha=linha)


def _valor(texto):
    return Decimal(texto.replace('.', '').replace(',', '.'))


def protegido(conteudo):
    """PDF textual cujo único bloqueio da sondagem é a proteção do documento."""
    probe = SondadorLocal().sondar(conteudo, arquivo_id='verificacao_zangari')
    return probe.tipo == 'pdf_texto' and tuple(probe.bloqueios) == ('DOCUMENTO_PROTEGIDO',)


def _abrir_protegido(stream):
    """Senha vazia e EXTRACT explícito, nos limites da sondagem (páginas, streams e caracteres)."""
    from pypdf.constants import UserAccessPermissions
    limites = LimitesSondagem()
    pdf = PdfReader(stream, strict=True)
    if not pdf.is_encrypted or not pdf.decrypt('') or not pdf.user_access_permissions & UserAccessPermissions.EXTRACT:
        falha('PDF_EXTRACAO_NAO_AUTORIZADA')
    if len(pdf.pages) > limites.paginas:
        falha('LIMITE_ARQUIVO_EXCEDIDO')
    caracteres = 0
    for pagina in pdf.pages:
        stream_pagina = pagina.get_contents()
        if stream_pagina is not None and len(stream_pagina.get_data()) > limites.bytes_stream_pdf:
            falha('LIMITE_ARQUIVO_EXCEDIDO')
        texto = pagina.extract_text() or ''
        caracteres += len(texto)
        if not texto.strip():
            falha('PDF_NAO_EXTRAIVEL')
        if caracteres > limites.caracteres:
            falha('LIMITE_ARQUIVO_EXCEDIDO')
    return pdf


def _linhas(conteudo, permitir_protegido=False):
    """[(página, linha, texto)] do texto com colunas preservadas; bloqueia PDF não extraível."""
    if len(conteudo) > LimitesSondagem().bytes_arquivo:
        falha('LIMITE_ARQUIVO_EXCEDIDO')
    aberto_protegido = permitir_protegido and protegido(conteudo)
    if not aberto_protegido:
        probe = SondadorLocal().sondar(conteudo, arquivo_id='verificacao_zangari')
        if probe.tipo != 'pdf_texto' or probe.bloqueios or not probe.completo:
            falha('PDF_NAO_EXTRAIVEL')
    try:
        with BytesIO(conteudo) as stream:
            pdf = _abrir_protegido(stream) if aberto_protegido else PdfReader(stream, strict=True)
            if (pdf.is_encrypted and not aberto_protegido) or not pdf.pages:
                falha('PDF_INVALIDO')
            saida = []
            for pi, page in enumerate(pdf.pages, 1):
                texto = page.extract_text(extraction_mode='layout') or ''
                for li, linha in enumerate(texto.replace('\xa0', ' ').splitlines(), 1):
                    if linha.strip():
                        saida.append((pi, li, linha.rstrip()))
            return saida, len(pdf.pages)
    except ErroLeitura:
        raise
    except Exception:
        falha('PDF_INVALIDO')


def identificar(conteudo, permitir_protegido=False):
    """(código, nome) impressos em todas as páginas; nada além da moldura do relatório."""
    return _identidade(_linhas(conteudo, permitir_protegido)[0])


def _identidade(linhas):
    if not linhas or linhas[0][2].strip() != TITULO:
        falha('FORMATO_DESCONHECIDO')
    identidades, paginas = set(), set()
    for pi, _, t in linhas:
        if m := CONDOMINIO.search(t):
            identidades.add((m[1], ' '.join(m[2].split())))
            paginas.add(pi)
    if len(identidades) != 1 or paginas != {pi for pi, _, _ in linhas} or not any(RODAPE in t for _, _, t in linhas):
        falha('IDENTIDADE_AUSENTE_OU_MULTIPLA')
    return identidades.pop()


def eh_relatorio(conteudo):
    if not conteudo.startswith(b'%PDF-'):
        return False
    try:
        with BytesIO(conteudo) as stream:
            primeira = (PdfReader(stream, strict=True).pages[0].extract_text() or '').replace('\xa0', ' ')
    except Exception:
        return False
    return primeira.lstrip().startswith(TITULO) and RODAPE in primeira


def normalizar_telefone(valor):
    """DDD explícito escrito como "11)", "(11)" ou "11 - " vira "(11) "; "99999 9999" vira "99999-9999";
    DDD colado ao número ("1199999-9999", "113333-4444": 10/11 dígitos) vira "(11) 99999-9999".

    Só reescreve a grafia: não completa dígitos nem cria DDD ausente.
    """
    valor = re.sub(r'^([0-9]{2})([0-9]{4,5}-[0-9]{4})$', r'(\1) \2', valor.strip())
    valor = re.sub(r'^\(?([0-9]{2})\)\s*', r'(\1) ', valor)
    valor = re.sub(r'^([0-9]{2})\s+-\s+(?=[0-9])', r'(\1) ', valor)
    return re.sub(r'(?<![0-9])([0-9]{4,5}) ([0-9]{4})(?![0-9])', r'\1-\2', valor)


class LeitorZangariPendentes:
    formato_id = FORMATO

    def __init__(self, prefixos_unidade=(), permitir_protegido=False):
        """``prefixos_unidade``: palavras declaradas no perfil que, impressas antes do número ("Unidade: Sbl 20"),
        fazem parte da unidade (texto original preservado). Sem declaração, a unidade é a primeira palavra."""
        self.permitir_protegido = permitir_protegido
        prefixos = tuple(prefixos_unidade or ())
        if any(not re.fullmatch(r'[A-Z][A-Za-z]{0,5}', x) for x in prefixos) or len(set(prefixos)) != len(prefixos):
            falha('PREFIXOS_DE_UNIDADE_INVALIDOS')
        self.unidade_re = UNIDADE if not prefixos else re.compile(UNIDADE.pattern.replace(
            r'Unidade:\s*(\S+)', r'Unidade:\s*((?:' + '|'.join(map(re.escape, prefixos)) + r') [0-9]+|\S+)', 1))

    def _documento(self, conteudo):
        """Linhas [(página, linha, texto)] e código do condomínio; a variante XLSX projeta as células."""
        linhas, _ = _linhas(conteudo, self.permitir_protegido)
        return linhas, _identidade(linhas)[0]

    def ler(self, conteudo, *, contexto):
        linhas, codigo = self._documento(conteudo)
        digest = sha256(conteudo).hexdigest()
        emitido = None
        for _, _, t in linhas:
            if m := re.search(r'Emitido em ([0-9]{2}/[0-9]{2}/[0-9]{4})', t):
                emitido = datetime.strptime(m[1], '%d/%m/%Y').date()
                break
        if emitido is None:
            falha('EMISSAO_AUSENTE')

        def origem(pi, li, ident):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest, pagina=pi, linha=li,
                          leitor_versao=contexto.leitor_versao or FORMATO + '@1', identificador=ident, data_fonte=emitido)

        unidades, atual, recibo, resumo, por_tipo = [], None, None, None, {}
        moldura = ('Recibo', 'Período de', 'Legenda:', 'Condomínio:', 'Condominio:', TITULO)
        for pi, li, t in linhas:
            s = t.strip()
            if m := self.unidade_re.fullmatch(s):
                chave = (m[1], m[2])
                if atual and (atual['bloco'], atual['unidade']) == chave:
                    if (m[3], m[4] or '', m[6]) != (atual['nome'], atual['ac'], atual['doc']):
                        falha('CABECALHO_REPETIDO_DIVERGENTE', pi, li)
                    continue  # mesma unidade continuada na página seguinte
                if any((u['bloco'], u['unidade']) == chave for u in unidades):
                    falha('UNIDADE_REPETIDA', pi, li)
                atual = dict(bloco=m[1], unidade=m[2], nome=' '.join(m[3].split()), ac=' '.join((m[4] or '').split()),
                             tdoc=m[5], doc=m[6], locatario=' '.join((m[7] or '').split()), recibos=[], contatos=[],
                             endereco=None, total=None, origem=origem(pi, li, f'p{pi}_l{li}_cabecalho_unidade'),
                             cabecalho=s)
                unidades.append(atual)
                recibo = None
                continue
            if s.startswith('Bloco:'):
                falha('CABECALHO_DE_UNIDADE_NAO_RECONHECIDO', pi, li)
            if m := RESUMO.search(s):
                resumo = (int(m[1]), _valor(m[2]), pi, li)
                atual = recibo = None
                continue
            if resumo and (m := RESUMO_TIPO.search(s)):
                por_tipo[m[1].lower()] = (int(m[2]), _valor(m[3]))
                continue
            if s.startswith(moldura) or RODAPE in s or s.startswith('Tipo do'):
                continue
            if atual is None:
                if resumo:
                    continue
                falha('LINHA_FORA_DE_UNIDADE', pi, li)
            if (not atual['recibos'] and atual['endereco'] is None and ':' not in s
                    and not re.search(r'[0-9]', s)):
                # Cabeçalho longo quebra o último campo (nome do locatário) na linha seguinte.
                junto = atual['cabecalho'] + ' ' + s
                if not (m := self.unidade_re.fullmatch(junto)) or not m[7]:
                    falha('CABECALHO_DE_UNIDADE_NAO_RECONHECIDO', pi, li)
                atual.update(cabecalho=junto, locatario=' '.join(m[7].split()))
                continue
            if s.startswith('Endereço:'):
                atual['endereco'] = (s.split(':', 1)[1].strip(), origem(pi, li, f'p{pi}_l{li}_endereco_correspondencia'))
                continue
            if m := RECIBO.fullmatch(s):
                totais = [_valor(v) for v in re.findall(DINHEIRO, m[8])]
                item = (m[5], ' '.join(m[6].split()), _valor(m[7]), origem(pi, li, f'p{pi}_l{li}_recibo_{m[1]}'))
                if recibo and recibo['numero'] == m[1] and recibo['total'] is None:
                    if (m[2], m[3]) != (recibo['marca'], recibo['venc_texto']):
                        falha('RECIBO_CONTINUADO_DIVERGENTE', pi, li)
                    recibo['itens'].append(item)
                else:
                    if recibo and recibo['total'] is None:
                        falha('RECIBO_SEM_TOTAL', pi, li)
                    recibo = dict(numero=m[1], marca=m[2], venc_texto=m[3], emissao=m[4], itens=[item], total=None,
                                  origem=item[3])
                    atual['recibos'].append(recibo)
                self._totais(atual, recibo, totais, pi, li)
                continue
            if recibo and recibo['total'] is None and (m := COMPONENTE.fullmatch(s)):
                recibo['itens'].append((m[1], ' '.join(m[2].split()), _valor(m[3]), origem(pi, li, f'p{pi}_l{li}_componente')))
                self._totais(atual, recibo, [_valor(v) for v in re.findall(DINHEIRO, m[4])], pi, li)
                continue
            if CONTATO.search(s):
                atual['contatos'].append((s, origem(pi, li, f'p{pi}_l{li}_contato')))
                continue
            if not re.search(r'[0-9]', s) and recibo and recibo['total'] is not None:
                continue  # título do bloco de contatos
            falha('LINHA_NAO_RECONHECIDA', pi, li)
        return self._lote(unidades, resumo, por_tipo, contexto, codigo, emitido, origem)

    @staticmethod
    def _totais(unidade, recibo, totais, pi, li):
        if not totais:
            return
        soma = sum((i[2] for i in recibo['itens']), Decimal(0))
        if totais[0] != soma:
            falha('TOTAL_DO_RECIBO_DIVERGENTE', pi, li)
        recibo['total'] = totais[0]
        if len(totais) == 2:
            geral = sum((r['total'] for r in unidade['recibos']), Decimal(0))
            if totais[1] != geral:
                falha('TOTAL_DA_UNIDADE_DIVERGENTE', pi, li)
            unidade['total'] = totais[1]

    def _lote(self, brutos, resumo, por_tipo, contexto, codigo, emitido, origem):
        if not brutos:
            falha('SEM_UNIDADES')
        if resumo is None:
            falha('RESUMO_AUSENTE')
        unidades, pessoas, boletos, notas, vistos = [], [], [], [], set()
        geral, marcas = Decimal(0), Counter()
        valor_marca, unidades_marca = Counter(), {}
        for u in brutos:
            if not u['recibos'] or u['total'] is None or any(r['total'] is None for r in u['recibos']):
                falha('UNIDADE_SEM_TOTAL', u['origem'].pagina, u['origem'].linha)
            chave = chave_unidade(u['bloco'], u['unidade'])
            un = Unidade(id=id_estavel('uni_real', contexto.condominio_id, chave), condominio_id=contexto.condominio_id,
                         administradora_id=contexto.administradora_id, bloco_original=u['bloco'],
                         unidade_original=u['unidade'], chave_normalizada=chave,
                         normalizador_versao='zangari_identidade_textual@1', origem=u['origem'])
            unidades.append(un)
            pid = id_estavel('pes_real', un.id, normalizar_assinatura(u['nome']))
            documento = normalizar_documento(u['doc']) if u['doc'] else None
            if documento is not None and not documento_validado(documento):
                documento = None
            if u['doc'] and documento is None:
                notas.append(RessalvaLeitura(codigo='ZGR_DOCUMENTO_INVALIDO', registro_id=un.id, origens=(u['origem'],),
                                             valores_originais=(u['tdoc'],)))
            fones, emails, pendentes = [], [], []
            for texto, o in u['contatos']:
                partes = CONTATO.split(texto)
                for rotulo, valor in zip(partes[1::2], partes[2::2]):
                    valor = valor.strip()
                    if rotulo == 'E-mail':
                        achados, invalidos = segmentar_emails([valor.split()[0]] if valor else [])
                        emails += achados
                        pendentes += invalidos
                    else:
                        numero = normalizar_telefone(valor).split(' - ', 1)[0]
                        achados, resto = segmentar_telefones(numero)
                        fones += achados
                        pendentes += resto
            fones, emails = list(dict.fromkeys(fones)), list(dict.fromkeys(e.lower() for e in emails))
            if pendentes:
                notas.append(RessalvaLeitura(codigo='CONTATO_NAO_SEGMENTADO', registro_id=un.id, origens=(u['origem'],),
                                             valores_originais=('pendencias:%d' % len(pendentes),)))
            if len(fones) > 5 or len(emails) > 3:
                notas.append(RessalvaLeitura(codigo='ZGR_CONTATOS_EXCEDENTES_PRESERVADOS', gravidade='informativo',
                                             registro_id=un.id, origens=(u['origem'],),
                                             valores_originais=tuple(d + n for d, n in fones[5:]) + tuple(emails[3:])))
            pessoas.append(Pessoa(id=pid, unidade_id=un.id, nome=u['nome'], origem=u['origem'],
                relacao_unidade='devedor_informado_na_inadimplencia', documento=documento,
                documento_origem=u['origem'] if documento else None,
                evidencias_documentais=(EvidenciaDocumento(documento=documento, origem=u['origem'], titular_id=pid),)
                if documento else (),
                contato=Contato(telefones=tuple(Telefone(ddd=d, numero=n) for d, n in fones[:5]),
                                emails=tuple(emails[:3]), origem=u['origem'])))
            if u['ac'] and normalizar_assinatura(u['ac']) != normalizar_assinatura(u['nome']):
                notas.append(RessalvaLeitura(codigo='ZGR_AOS_CUIDADOS_DIFERENTE_DO_DEVEDOR', gravidade='informativo',
                                             registro_id=un.id, origens=(u['origem'],), valores_originais=(u['ac'],)))
            if u['locatario']:
                notas.append(RessalvaLeitura(codigo='ZGR_LOCATARIO_INFORMADO_NAO_E_DEVEDOR', gravidade='informativo',
                                             registro_id=un.id, origens=(u['origem'],), valores_originais=(u['locatario'],)))
            if u['endereco']:
                notas.append(RessalvaLeitura(codigo='ZGR_ENDERECO_DE_CORRESPONDENCIA_PRESERVADO', gravidade='informativo',
                                             registro_id=un.id, origens=(u['endereco'][1],),
                                             valores_originais=(u['endereco'][0],)))
            for r in u['recibos']:
                if r['numero'] in vistos:
                    falha('RECIBO_REPETIDO', r['origem'].pagina, r['origem'].linha)
                vistos.add(r['numero'])
                bid = id_estavel('boleto_zangari', contexto.condominio_id, r['numero'])
                # A mesma conta pode repetir no recibo (componentes distintos): código posicional.
                itens = tuple(ItemComposicao(codigo=f'conta_{conta}_{n}', valor=valor, origem=o, descricao_original=hist)
                              for n, (conta, hist, valor, o) in enumerate(r['itens'], 1))
                boletos.append(Boleto(id=bid, identificador=r['numero'], condominio_id=contexto.condominio_id,
                    unidade_id=un.id, vencimento=datetime.strptime(r['venc_texto'], '%d/%m/%Y').date(),
                    competencia=None, emissao=None, composicao=Composicao(total_original=r['total'], itens=itens),
                    origens=tuple(dict.fromkeys(i.origem for i in itens))))
                notas.append(RessalvaLeitura(codigo='ZGR_RECIBO_ORIGINAL', gravidade='informativo', registro_id=bid,
                    origens=(r['origem'],), valores_originais=(json.dumps({
                        'recibo': r['numero'], 'marca_legenda': r['marca'], 'emissao_coluna': r['emissao'],
                        'componentes': [{'conta': c, 'historico': h, 'valor': str(v)} for c, h, v, _ in r['itens']]},
                        ensure_ascii=False),)))
                if r['marca']:
                    marcas[r['marca']] += 1
                    valor_marca[r['marca']] += r['total']
                    unidades_marca.setdefault(r['marca'], set()).add(un.id)
                    notas.append(RessalvaLeitura(codigo='ZGR_MARCA_LEGENDA_' + r['marca'], gravidade='informativo',
                        registro_id=bid, origens=(r['origem'],), valores_originais=(MARCAS[r['marca']],)))
                geral += r['total']
        qtd, total, pi, li = resumo
        if qtd != len(unidades) or total != geral:
            falha('RESUMO_GERAL_DIVERGENTE', pi, li)
        for sigla, descricao in MARCAS.items():
            impresso = por_tipo.get(descricao.lower())
            calculado = (len(unidades_marca.get(sigla, ())), valor_marca[sigla])
            if impresso is None and calculado == (0, Decimal(0)):
                continue
            # O resumo por tipo conta unidades e soma os recibos com a marca.
            if impresso is None or impresso != calculado:
                falha('RESUMO_POR_TIPO_DIVERGENTE', pi, li)
        notas.append(RessalvaLeitura(codigo='ZGR_RESUMO_RECONCILIADO', gravidade='informativo',
            origens=(origem(pi, li, f'p{pi}_l{li}_resumo'),), valores_originais=(json.dumps({
                'codigo_condominio': codigo, 'unidades': qtd, 'total': str(total), 'recibos': len(boletos),
                'marcas': dict(marcas), 'emitido_em': emitido.isoformat()}),)))
        return LoteCanonico(unidades=tuple(unidades), pessoas=tuple(pessoas), boletos=tuple(boletos),
                            ressalvas=tuple(notas))
