"""Cadastro complementar "Relação de Condôminos Simplificada" (Inadimplência Zero) em PDF.

Layout (Stimulsoft): título, "Condominio: <código> - <nome>" e CNPJ do condomínio em todas as
páginas; colunas Bloco / Unidade / Cliente / Nome / Agenda de contatos; rodapé "Emitido em
... - Página n de N" e, na última página, "Quantidade de Condômino: N".

Cada registro é uma linha (bloco, unidade, código do cliente e nome) seguida da agenda de
contatos, agrupada pela origem impressa à esquerda: "Cliente:" (o próprio condômino),
"Unidade:" e "Locatário:". A primeira linha da agenda fica um pouco acima da linha do
registro; a agenda pode continuar no topo da página seguinte. Não há CPF/CNPJ do condômino.

Somente os contatos do grupo "Cliente:" descrevem o titular; os de "Unidade:" e "Locatário:"
são preservados na ficha (papéis próprios) e nunca transferidos. A associação com o financeiro
segue a política BBZ por papel (nome e unidade conferidos). A identidade do condomínio vem do
código e do nome impressos, nunca do nome do arquivo; a habilitação é explícita por perfil
(``cadastro_relacao_condominos``).
"""
from hashlib import sha256
from io import BytesIO
import json
import re

from pypdf import PdfReader

from conversor.adapters.document_probe import LimitesSondagem
from conversor.domain.bbz_cadastro import CampoCadastroBBZ, FichaCadastroBBZ, ParticipanteBBZ
from conversor.domain.canonical import Contato, LoteCanonico, Origem, Pessoa, RessalvaLeitura, Unidade
from conversor.domain.identity import chave_unidade
from conversor.domain.recognition import normalizar_assinatura
from .bbz_cadastro import _telefone, codigo_origem, email_valido
from .text_support import ErroLeitura, id_estavel

FORMATO = 'relacao_condominos_simplificada_pdf_v1'
TITULO = 'Relação de Condôminos Simplificada'
COLUNAS = ('Bloco', 'Unidade', 'Cliente', 'Nome', 'Agenda de contatos')
CONDOMINIO = re.compile(r'Condom[ií]nio:\s*([0-9]+)\s+-\s+(\S.*?)\s*')
CNPJ = re.compile(r'CNPJ:\s*([0-9]{2}\.[0-9]{3}\.[0-9]{3}/[0-9]{4}-[0-9]{2})\s*')
EMITIDO = re.compile(r'Emitido em ([0-9]{2}/[0-9]{2}/[0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2}) - Página ([0-9]+) de ([0-9]+)')
QUANTIDADE = re.compile(r'Quantidade de Cond[ôo]mino:\s*([0-9]+)')
GRUPOS = {'Cliente:': 'titular', 'Unidade:': 'unidade', 'Locatário:': 'locatario'}
CONTATO = re.compile(r'(E-mail|Celular|Telefone residencial|Telefone comercial):\s*(.*?)\s*')
BLOCO = re.compile(r'[0-9]{1,3}|[A-Z]{1,4}')
# Unidade numérica ou sigla textual impressa (ex.: "CONSTR", unidade da construtora), preservada como está.
UNIDADE = re.compile(r'[0-9]{1,8}|[A-Z]{2,8}')
CLIENTE = re.compile(r'[0-9]{1,10}')
# A primeira linha da agenda fica até ~1 pt acima da linha do registro.
TOLERANCIA_AGENDA = 1.5
MESMA_LINHA = 0.5


def juntar_fragmentos(brutos):
    """Reúne pedaços consecutivos de um mesmo texto partido pelo gerador do PDF.

    Algumas emissões partem cada texto em pedaços ("Condomínio", ": ", "1873 ", "- ", "NOME"), com os
    espaços dentro dos pedaços. Só junta pedaços emitidos em sequência, na mesma linha, à direita do
    anterior e a no máximo uma largura de caractere (corpo da fonte) por caractere do pedaço anterior.
    Pedaço que começa com espaço abre coluna nesse gerador (" Unidade", " Cliente", " NOME") e nunca é
    juntado; colunas da tabela continuam separadas.
    """
    partes = []
    anterior = None
    for t, x, y, corpo in brutos:
        if (anterior and not t[:1].isspace() and abs(y - anterior[2]) <= MESMA_LINHA and x > anterior[1] and
                x - anterior[1] <= len(anterior[0]) * anterior[3] * 1.05 + 0.5):
            texto, x0, y0 = partes[-1]
            partes[-1] = (texto + t, x0, y0)
        else:
            partes.append((t, x, y))
        anterior = (t, x, y, corpo)
    return [(t.strip(), x, y) for t, x, y in partes if t.strip()]


def falha(codigo, pagina=None):
    raise ErroLeitura('RELACAO_CONDOMINOS_' + codigo, pagina=pagina)


class FonteRelacaoCondominos:
    def __init__(self, conteudo):
        limites = LimitesSondagem()
        if not conteudo.startswith(b'%PDF-') or len(conteudo) > limites.bytes_arquivo:
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        self.digest = sha256(conteudo).hexdigest()
        self.paginas = []
        reunidas = []
        try:
            pdf = PdfReader(BytesIO(conteudo), strict=True)
            if pdf.is_encrypted or not pdf.pages:
                raise ErroLeitura('FORMATO_DESCONHECIDO')
            primeira = pdf.pages[0].extract_text() or ''
            # Sondagem barata antes da geometria: evita confundir com outros PDFs.
            if not primeira.lstrip().startswith(TITULO) or 'Agenda de contatos' not in primeira:
                raise ErroLeitura('FORMATO_DESCONHECIDO')
            if len(pdf.pages) > limites.paginas:
                raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
            caracteres = 0
            for pi, pagina in enumerate(pdf.pages, 1):
                stream = pagina.get_contents()
                if stream is not None and len(stream.get_data()) > limites.bytes_stream_pdf:
                    raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
                brutos = []

                def visitor(texto, cm, tm, font, size):
                    t = texto.replace('\r', '').replace('\n', '')
                    if t.strip():
                        x = tm[4]*cm[0]+tm[5]*cm[2]+cm[4]
                        y = tm[4]*cm[1]+tm[5]*cm[3]+cm[5]
                        if x < 0 or y < 0:
                            falha('GEOMETRIA_INCOMPATIVEL', pi)
                        brutos.append((t, x, y, abs(size*tm[0]*cm[0])))
                caracteres += len(pagina.extract_text(visitor_text=visitor) or '')
                if caracteres > limites.caracteres:
                    raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
                partes = [(t.strip(), x, y) for t, x, y, _ in brutos]
                if not partes:
                    raise ErroLeitura('PDF_NAO_EXTRAIVEL_COM_SEGURANCA')
                self.paginas.append(tuple(partes))
                reunidas.append(tuple(juntar_fragmentos(brutos)))
        except ErroLeitura:
            raise
        except Exception:
            falha('PDF_INVALIDO')
        self.texto_reunido = False
        try:
            self.identidade, self.registros = self._ler()
        except ErroLeitura as erro:
            # Emissão que parte os textos em pedaços: a moldura só aparece com os pedaços reunidos.
            # Documentos de textos inteiros nunca passam por aqui, e a moldura continua exigida.
            if erro.codigo != 'RELACAO_CONDOMINOS_MOLDURA_INVALIDA' or reunidas == self.paginas:
                raise
            self.paginas, self.texto_reunido = reunidas, True
            self.identidade, self.registros = self._ler()

    def _moldura(self, pi, partes):
        """Título, condomínio, CNPJ, cabeçalho das colunas e rodapé de paginação da página."""
        titulo = [p for p in partes if p[0] == TITULO]
        cond = [(m, p) for p in partes if (m := CONDOMINIO.fullmatch(p[0]))]
        cnpj = [(m, p) for p in partes if (m := CNPJ.fullmatch(p[0]))]
        emitido = [(m, p) for p in partes if (m := EMITIDO.fullmatch(p[0]))]
        if len(titulo) != 1 or len(cond) != 1 or len(cnpj) != 1 or len(emitido) != 1:
            falha('MOLDURA_INVALIDA', pi)
        m = emitido[0][0]
        if (int(m[2]), int(m[3])) != (pi, len(self.paginas)):
            falha('PAGINACAO_INCOMPLETA', pi)
        cabecalho = [p for p in partes if p[0] in COLUNAS and p[2] < cond[0][1][2]]
        textos = tuple(p[0] for p in sorted(cabecalho, key=lambda p: p[1]))
        if textos != COLUNAS:
            falha('COLUNAS_AUSENTES', pi)
        y_cab = min(p[2] for p in cabecalho)
        if max(p[2] for p in cabecalho) - y_cab > 1:
            falha('COLUNAS_DESLOCADAS', pi)
        bandas = tuple(p[1] for p in sorted(cabecalho, key=lambda p: p[1]))
        moldura = {titulo[0], cond[0][1], cnpj[0][1], emitido[0][1], *cabecalho}
        return (cond[0][0][1], ' '.join(cond[0][0][2].split()), cnpj[0][0][1], m[1]), bandas, y_cab, moldura

    def _ler(self):
        identidades, bandas_ref = set(), None
        registros, total, continuidades = [], None, 0
        for pi, partes in enumerate(self.paginas, 1):
            identidade, bandas, y_cab, moldura = self._moldura(pi, partes)
            identidades.add(identidade)
            if bandas_ref is None:
                bandas_ref = bandas
            elif any(abs(a - b) > 2 for a, b in zip(bandas_ref, bandas)):
                falha('COLUNAS_DESLOCADAS', pi)
            x_bloco, x_unidade, x_cliente, x_nome, x_agenda = bandas
            corpo = [p for p in partes if p not in moldura]
            if not corpo:
                falha('PAGINA_SEM_REGISTROS', pi)
            if any(p[2] >= y_cab for p in corpo):
                falha('CONTEUDO_FORA_DA_TABELA', pi)
            for p in corpo:
                if m := QUANTIDADE.fullmatch(p[0]):
                    if pi != len(self.paginas) or total is not None:
                        falha('TOTAL_FORA_DE_POSICAO', pi)
                    total = (int(m[1]), p)
            corpo = [p for p in corpo if not (total and p is total[1])]
            if total and any(p[2] <= total[1][2] for p in corpo):
                falha('CONTEUDO_APOS_TOTAL', pi)

            def coluna(x):
                if x < x_unidade - 5:
                    return 'bloco'
                if x < x_cliente - 5:
                    return 'unidade'
                if x < x_nome - 5:
                    return 'cliente'
                if x < x_agenda - 5:
                    return 'nome'
                return 'grupo' if x < x_agenda + 20 else 'contato'

            por_coluna = {}
            for p in corpo:
                por_coluna.setdefault(coluna(p[1]), []).append(p)
            usados = set()
            da_pagina = []
            for b in sorted(por_coluna.get('bloco', ()), key=lambda p: -p[2]):
                linha = {}
                for nome in ('unidade', 'cliente', 'nome'):
                    alinhados = [p for p in por_coluna.get(nome, ()) if abs(p[2] - b[2]) < MESMA_LINHA]
                    if len(alinhados) != 1:
                        falha('REGISTRO_INCOMPLETO', pi)
                    linha[nome] = alinhados[0]
                    usados.add(alinhados[0])
                usados.add(b)
                if not (BLOCO.fullmatch(b[0]) and UNIDADE.fullmatch(linha['unidade'][0])
                        and CLIENTE.fullmatch(linha['cliente'][0])):
                    falha('REGISTRO_INVALIDO', pi)
                registro = dict(bloco=b[0], unidade=linha['unidade'][0], cliente=linha['cliente'][0],
                                nome=' '.join(linha['nome'][0].split()), pagina=pi, y=b[2], contatos=[])
                da_pagina.append(registro)
            if any(p not in usados for nome in ('unidade', 'cliente', 'nome') for p in por_coluna.get(nome, ())):
                falha('LINHA_NAO_RECONHECIDA', pi)
            # Agenda: rótulo de grupo opcional + um valor por linha.
            grupos = list(por_coluna.get('grupo', ()))
            for v in sorted(por_coluna.get('contato', ()), key=lambda p: -p[2]):
                rotulos = [g for g in grupos if abs(g[2] - v[2]) < MESMA_LINHA]
                if len(rotulos) > 1 or (rotulos and rotulos[0][0] not in GRUPOS):
                    falha('GRUPO_DE_CONTATO_INVALIDO', pi)
                for g in rotulos:
                    grupos.remove(g)
                donos = [r for r in da_pagina if r['y'] >= v[2] - TOLERANCIA_AGENDA]
                if donos:
                    dono = min(donos, key=lambda r: r['y'])
                elif registros:
                    dono = registros[-1]
                    continuidades += 1
                else:
                    falha('AGENDA_SEM_REGISTRO', pi)
                dono['contatos'].append((rotulos[0][0] if rotulos else None, v[0], pi, v[1], v[2]))
            if grupos:
                falha('GRUPO_DE_CONTATO_SEM_VALOR', pi)
            registros.extend(da_pagina)
        if total is None:
            falha('TOTAL_AUSENTE')
        if total[0] != len(registros):
            falha('CONTAGEM_DIVERGENTE')
        if len(identidades) != 1:
            falha('IDENTIDADE_DIVERGENTE_ENTRE_PAGINAS')
        codigo, nome, cnpj, emitido = next(iter(identidades))
        return dict(formato=FORMATO, codigo=codigo, nome=nome, cnpj=cnpj, emitido_em_original=emitido,
                    registros_resumo=total[0], paginas=len(self.paginas), continuidades=continuidades,
                    endereco=''), registros


def identificar(conteudo):
    """(código, nome) impressos no documento; FORMATO_DESCONHECIDO se não for esta relação."""
    identidade = FonteRelacaoCondominos(conteudo).identidade
    return identidade['codigo'], identidade['nome']


def reconhecer(conteudo, perfis, *, escolha=None, identificar_fonte=None, formato=FORMATO):
    """(perfil, código, formato) somente para perfis habilitados; senão None."""
    codigo, nome = (identificar_fonte or identificar)(conteudo)
    matches = [p for p in perfis.values() if p.get('cadastro_relacao_condominos') is True
               and normalizar_assinatura(nome) in {normalizar_assinatura(a) for a in p['aliases']}]
    if not matches:
        return None
    if len(matches) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = matches[0]
    if codigo_origem(codigo) != codigo_origem(perfil['codigo_origem_documentado']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    return dict(perfil, identificacao_diagnostica='codigo_e_nome_impressos_no_documento'), codigo, formato


class LeitorRelacaoCondominos:
    formato_id = FORMATO
    Fonte = FonteRelacaoCondominos

    def _origem(self, fonte, contexto, pagina, y, x=0):
        return Origem(arquivo_id=contexto.arquivo_id, sha256=fonte.digest,
            leitor_versao=contexto.leitor_versao or self.formato_id + '@1', pagina=pagina,
            identificador=f'p{pagina}_y{int(round(y))}_x{int(round(x))}')

    def ler(self, conteudo, *, contexto):
        fonte = self.Fonte(conteudo)
        if codigo_origem(fonte.identidade['codigo']) != codigo_origem(contexto.codigo_condominio):
            falha('IDENTIDADE_DIVERGENTE')

        def origem(pagina, y, x=0):
            return self._origem(fonte, contexto, pagina, y, x)

        unidades, pessoas, ressalvas, chaves = [], [], [], {}
        for r in fonte.registros:
            chave = chave_unidade(r['bloco'], r['unidade'])
            if chave in chaves:
                falha('UNIDADE_DUPLICADA' if chaves[chave] == (r['bloco'], r['unidade'])
                      else 'COLISAO_IDENTIDADE_NORMALIZADA', r['pagina'])
            chaves[chave] = (r['bloco'], r['unidade'])
            uid = id_estavel('uni_real', contexto.condominio_id, chave)
            o = origem(r['pagina'], r['y'])
            campos = [CampoCadastroBBZ(papel='unidade', secao='relacao_condominos', campo=campo, valor_original=valor,
                                       origem=o, x_inicio=0, x_fim=0, y=r['y'])
                      for campo, valor in (('Bloco', r['bloco']), ('Unidade', r['unidade']), ('Cliente', r['cliente']))]
            campos.append(CampoCadastroBBZ(papel='titular', secao='relacao_condominos', campo='Nome',
                                           valor_original=r['nome'], origem=o, x_inicio=0, x_fim=0, y=r['y']))
            por_papel = {papel: ([], []) for papel in GRUPOS.values()}
            alertas, grupo = [], None
            for rotulo, valor, pagina, x, y in r['contatos']:
                if rotulo:
                    grupo = GRUPOS[rotulo]
                if grupo is None:
                    falha('AGENDA_SEM_GRUPO', pagina)
                oc = origem(pagina, y, x)
                campos.append(CampoCadastroBBZ(papel=grupo, secao='relacao_condominos', campo='Agenda',
                                               valor_original=valor, origem=oc, x_inicio=x, x_fim=x, y=y))
                m = CONTATO.fullmatch(valor)
                if m is None:
                    alertas.append('CONTATO_NAO_SEGMENTADO')
                    continue
                telefones, emails = por_papel[grupo]
                if m[1] == 'E-mail':
                    for email in re.split(r'\s+-\s+|[;,\s]+', m[2]):
                        if email_valido(email):
                            emails.append((email.lower(), oc))
                        elif email.strip('-'):
                            alertas.append('EMAIL_NAO_SEGMENTADO')
                else:
                    lidos, valido = _telefone(m[2])
                    if not valido:
                        alertas.append('TELEFONE_NAO_SEGMENTADO')
                    telefones.extend((t, oc) for t in lidos)
            participantes = tuple(ParticipanteBBZ(papel=papel, nome=r['nome'] if papel == 'titular' else '',
                                                  telefones=tuple(tels), emails=tuple(mails))
                                  for papel, (tels, mails) in por_papel.items()
                                  if papel == 'titular' or tels or mails)
            ficha = FichaCadastroBBZ(unidade_id=uid, codigo_cliente_original=r['cliente'], cabecalhos=(o,),
                                     participantes=participantes, campos=tuple(campos),
                                     alertas=tuple(sorted(set(alertas))))
            unidades.append(Unidade(id=uid, administradora_id=contexto.administradora_id,
                condominio_id=contexto.condominio_id, bloco_original=r['bloco'], unidade_original=r['unidade'],
                chave_normalizada=chave, normalizador_versao='identidade_real_v1', origem=o))
            telefones, emails = por_papel['titular']
            tels = list(dict.fromkeys(t for t, _ in telefones))
            mails = list(dict.fromkeys(e for e, _ in emails))
            pessoas.append(Pessoa(id=id_estavel('pessoa_relacao_condominos', uid), unidade_id=uid, nome=r['nome'],
                relacao_unidade='condomino_informado_no_cadastro', origem=o,
                contato=Contato(telefones=tuple(tels[:5]), emails=tuple(mails[:3]), origem=o)))
            ressalvas.append(RessalvaLeitura(codigo='BBZ_CADASTRO_FICHA_ORIGINAL', gravidade='informativo',
                registro_id=uid, origens=ficha.cabecalhos, valores_originais=(ficha.model_dump_json(),)))
            for codigo in ficha.alertas:
                ressalvas.append(RessalvaLeitura(codigo=codigo, registro_id=uid, origens=(o,)))
            if len(tels) > 5 or len(mails) > 3:
                ressalvas.append(RessalvaLeitura(codigo='CONTATOS_EXCEDENTES_PRESERVADOS', registro_id=uid, origens=(o,)))
        if not fonte.registros:
            falha('SEM_REGISTROS')
        primeira = fonte.registros[0]
        o = origem(primeira['pagina'], primeira['y'])
        meta = dict(fonte.identidade, cabecalhos=len(fonte.registros))
        if getattr(fonte, 'texto_reunido', False):
            meta['texto_partido_reunido'] = True  # pedaços do mesmo texto reunidos antes da leitura
        ressalvas.append(RessalvaLeitura(codigo='BBZ_CADASTRO_IDENTIDADE_E_COMPLETUDE', gravidade='informativo',
            origens=(o,), valores_originais=(json.dumps(meta, ensure_ascii=False, sort_keys=True),)))
        ressalvas.append(RessalvaLeitura(codigo='CADASTRO_SEM_DOCUMENTO_DO_CONDOMINO', gravidade='informativo',
            origens=(o,), valores_originais=(
                'Relação simplificada sem CPF/CNPJ do condômino; contatos de Unidade e Locatário preservados, '
                'sem transferência ao titular.',)))
        return LoteCanonico(unidades=tuple(unidades), pessoas=tuple(pessoas), boletos=(), ressalvas=tuple(ressalvas))
