"""Cadastro complementar impresso do portal Webmínio (lista de unidades).

Layout: página do portal (``u_unidade.asp``) impressa pelo navegador, com colunas
Unidade / Nome / E-mail / Telefone agrupadas por bloco, total por bloco e total
geral. Não contém CPF/CNPJ, código do condomínio nem papel do cadastrado: o leitor
apenas preserva nome, e-mails e telefones por unidade, com origem, para que a
associação BBZ por papel decida se a unidade e o nome conferem com o financeiro.

A identidade do condomínio vem somente do título interno do documento (metadado
e cabeçalho impresso em todas as páginas), nunca do nome do arquivo. A habilitação
é explícita por perfil (``cadastro_portal_webminio``).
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
from .bbz_cadastro import LinhaBBZ, _telefone, email_valido
from .text_support import ErroLeitura, id_estavel

FORMATO = 'webminio_cadastro_unidades_pdf_v1'
COLUNAS = ('Unidade', 'Nome', 'E-mail', 'Telefone')
URL_PORTAL = re.compile(r'https://[A-Za-z0-9.\-]+\.webware\.com\.br/bin/aplic/u_unidade\.asp#?')
DATA_IMPRESSAO = re.compile(r'(\d{2}/\d{2}/\d{4}), (\d{2}:\d{2})')
RODAPE_BLOCO = re.compile(r'(\d+)\s*Unidades\s+no\s+Bloco\s*:\s*(\S+)')
TOTAL_GERAL = re.compile(r'Total Geral de (\d+) Unidades em (\d+) Blocos\.')
CELULA_UNIDADE = re.compile(r'(?:[A-Za-zÀ-ÿ]+)?\s*:\s*(\S+)')
# Distância máxima entre a linha da unidade e a continuação do nome (até três linhas).
CONTINUACAO_MAX = 40.0


def falha(codigo, linha=None):
    raise ErroLeitura(codigo, pagina=linha.pagina if linha else None, linha=linha.numero if linha else None)


class FonteCadastroWebminio:
    def __init__(self, conteudo):
        limites = LimitesSondagem()
        if not conteudo.startswith(b'%PDF-') or len(conteudo) > limites.bytes_arquivo:
            falha('PDF_NAO_EXTRAIVEL_COM_SEGURANCA')
        self.digest = sha256(conteudo).hexdigest()
        self.paginas = []
        try:
            pdf = PdfReader(BytesIO(conteudo), strict=True)
            if pdf.is_encrypted:
                falha('FORMATO_DESCONHECIDO')
            if not pdf.pages or len(pdf.pages) > limites.paginas:
                falha('FORMATO_DESCONHECIDO' if not pdf.pages else 'LIMITE_ARQUIVO_EXCEDIDO')
            primeira = pdf.pages[0].extract_text() or ''
            # Sondagem barata antes de geometria: evita confundir com outros PDFs.
            if not URL_PORTAL.search(primeira) or 'Unidade' not in primeira or 'Telefone' not in primeira:
                falha('FORMATO_DESCONHECIDO')
            self.titulo_metadado = str((pdf.metadata or {}).get('/Title') or '').strip()
            caracteres = 0
            for pi, pagina in enumerate(pdf.pages, 1):
                stream = pagina.get_contents()
                if stream is not None and len(stream.get_data()) > limites.bytes_stream_pdf:
                    falha('LIMITE_ARQUIVO_EXCEDIDO')
                partes = []

                def visitor(texto, cm, tm, font, size):
                    t = texto.replace('\r', '').replace('\n', '')
                    if t.strip():
                        x = tm[4]*cm[0]+tm[5]*cm[2]+cm[4]
                        y = tm[4]*cm[1]+tm[5]*cm[3]+cm[5]
                        if x < 0 or y < 0:
                            falha('WEBMINIO_CADASTRO_GEOMETRIA_INCOMPATIVEL')
                        partes.append((t, x, y))
                texto = pagina.extract_text(visitor_text=visitor) or ''
                caracteres += len(texto)
                if not texto.strip():
                    falha('PDF_NAO_EXTRAIVEL_COM_SEGURANCA')
                if caracteres > limites.caracteres:
                    falha('LIMITE_ARQUIVO_EXCEDIDO')
                grupos = []
                for t, x, y in sorted(partes, key=lambda p: (-p[2], p[1])):
                    if grupos and abs(grupos[-1][0]-y) < .7:
                        grupos[-1][1].append((t, x))
                    else:
                        grupos.append((y, [(t, x)]))
                altura = float(pagina.mediabox.height)
                self.paginas.append((altura, tuple(LinhaBBZ(pi, i, y, tuple(sorted(ps, key=lambda p: p[1])))
                    for i, (y, ps) in enumerate(grupos, 1))))
        except ErroLeitura:
            raise
        except Exception:
            falha('WEBMINIO_CADASTRO_PDF_INVALIDO')
        self.identidade, self.registros = self._ler()

    @staticmethod
    def _celulas(linha):
        return [(t.strip(), x) for t, x in linha.partes if t.strip()]

    def _moldura(self, pi, altura, linhas):
        """Cabeçalho/rodapé do navegador: data, título, URL e paginação n/total."""
        topo = [l for l in linhas if l.y > altura - 40]
        base = [l for l in linhas if l.y < 40]
        if len(topo) != 1 or len(base) != 1:
            falha('WEBMINIO_CADASTRO_MOLDURA_IMPRESSAO_INVALIDA', (topo or base or [None])[0])
        celulas_topo = self._celulas(topo[0])
        if len(celulas_topo) != 2 or not DATA_IMPRESSAO.fullmatch(celulas_topo[0][0]):
            falha('WEBMINIO_CADASTRO_MOLDURA_IMPRESSAO_INVALIDA', topo[0])
        texto_base = ''.join(t for t, x in base[0].partes).strip()
        m = re.fullmatch(r'(' + URL_PORTAL.pattern + r')\s*(\d+)\s*/\s*(\d+)', texto_base)
        if not m or (int(m[2]), int(m[3])) != (pi, len(self.paginas)):
            falha('WEBMINIO_CADASTRO_PAGINACAO_INCOMPLETA', base[0])
        # Botão flutuante do portal (ícone de uso privado + rótulo), repetido por página.
        widgets = [l for l in linhas if l.y < 80 and l not in base
                   and len(c := self._celulas(l)) == 2 and len(c[0][0]) == 1 and '' <= c[0][0] <= '']
        if len(widgets) > 1:
            falha('WEBMINIO_CADASTRO_MOLDURA_IMPRESSAO_INVALIDA', widgets[1])
        return celulas_topo[0][0], celulas_topo[1][0], {l.numero for l in topo + base + widgets}

    def _ler(self):
        datas, titulos = set(), set()
        bandas = None
        registros = []         # unidades na ordem do documento
        bloco_aberto = []      # registros desde o último rodapé
        cabecalho_bloco = None
        blocos = []
        total = None
        continuidades = 0
        for pi, (altura, linhas) in enumerate(self.paginas, 1):
            data, titulo, ignorar = self._moldura(pi, altura, linhas)
            datas.add(data)
            titulos.add(titulo)
            ultimo_registro_pagina = None
            antes_do_primeiro_cabecalho = pi == 1
            pendente_rotulo_bloco = False
            for linha in linhas:
                if linha.numero in ignorar:
                    continue
                celulas = self._celulas(linha)
                textos = tuple(t for t, x in celulas)
                if total is not None:
                    # Rodapé institucional do portal após o total geral.
                    continue
                if textos[-4:] == COLUNAS and textos[:-4] in ((), ('Bloco',)):
                    # O rótulo "Bloco" divide a altura com os títulos das colunas;
                    # o valor (": A1") vem na linha seguinte, à esquerda.
                    if textos[:-4]:
                        if celulas[0][1] >= celulas[1][1]:
                            falha('WEBMINIO_CADASTRO_CABECALHO_BLOCO_INVALIDO', linha)
                        pendente_rotulo_bloco = True
                    posicoes = tuple(x for t, x in celulas[-4:])
                    if bandas is None:
                        bandas = posicoes
                    elif any(abs(a-b) > 2 for a, b in zip(bandas, posicoes)):
                        falha('WEBMINIO_CADASTRO_COLUNAS_DESLOCADAS', linha)
                    antes_do_primeiro_cabecalho = False
                    continue
                if antes_do_primeiro_cabecalho:
                    # Barra do usuário/portal acima da primeira tabela; não é cadastro.
                    continue
                if bandas is None:
                    falha('WEBMINIO_CADASTRO_COLUNAS_AUSENTES', linha)
                texto = ' '.join(textos)
                if m := TOTAL_GERAL.fullmatch(texto):
                    if pi != len(self.paginas) or bloco_aberto:
                        falha('WEBMINIO_CADASTRO_TOTAL_GERAL_FORA_DE_POSICAO', linha)
                    total = (int(m[1]), int(m[2]), linha)
                    continue
                if m := RODAPE_BLOCO.fullmatch(texto):
                    rotulo = m[2]
                    if int(m[1]) != len(bloco_aberto):
                        falha('WEBMINIO_CADASTRO_CONTAGEM_BLOCO_DIVERGENTE', linha)
                    if cabecalho_bloco is not None and cabecalho_bloco != rotulo:
                        falha('WEBMINIO_CADASTRO_BLOCO_DIVERGENTE', linha)
                    if rotulo in {b for b, n in blocos}:
                        falha('WEBMINIO_CADASTRO_BLOCO_REPETIDO', linha)
                    for r in bloco_aberto:
                        r['bloco'] = rotulo
                    blocos.append((rotulo, len(bloco_aberto)))
                    bloco_aberto, cabecalho_bloco, ultimo_registro_pagina = [], None, None
                    continue
                if textos == ('Bloco',) and celulas[0][1] < bandas[0]:
                    pendente_rotulo_bloco = True
                    continue
                if pendente_rotulo_bloco:
                    m = re.fullmatch(r':\s*(\S+)', texto)
                    if len(celulas) != 1 or not m or celulas[0][1] >= bandas[0]:
                        falha('WEBMINIO_CADASTRO_CABECALHO_BLOCO_INVALIDO', linha)
                    if bloco_aberto:
                        falha('WEBMINIO_CADASTRO_BLOCO_SEM_FECHAMENTO', linha)
                    cabecalho_bloco, pendente_rotulo_bloco = m[1], False
                    continue
                colunas = {}
                for t, x in celulas:
                    indice = next((i for i in range(3, -1, -1) if x >= bandas[i] - 15), None)
                    if indice is None or (indice in colunas):
                        falha('WEBMINIO_CADASTRO_LINHA_NAO_RECONHECIDA', linha)
                    colunas[indice] = (t, x)
                if 0 in colunas:
                    unidade = CELULA_UNIDADE.fullmatch(colunas[0][0])
                    if not unidade or 1 not in colunas:
                        falha('WEBMINIO_CADASTRO_UNIDADE_INVALIDA', linha)
                    registro = dict(unidade=unidade[1], celula_unidade=colunas[0][0], linha=linha,
                        nome=[(colunas[1][0], linha)], email=colunas.get(2), telefone=colunas.get(3), bloco=None)
                    registros.append(registro)
                    bloco_aberto.append(registro)
                    ultimo_registro_pagina = registro
                    continue
                if set(colunas) == {1} and ultimo_registro_pagina is not None and (
                        0 < ultimo_registro_pagina['nome'][-1][1].y - linha.y <= CONTINUACAO_MAX / 2 + 1
                        and ultimo_registro_pagina['linha'].y - linha.y <= CONTINUACAO_MAX):
                    ultimo_registro_pagina['nome'].append((colunas[1][0], linha))
                    continuidades += 1
                    continue
                falha('WEBMINIO_CADASTRO_LINHA_NAO_RECONHECIDA', linha)
            if pendente_rotulo_bloco:
                falha('WEBMINIO_CADASTRO_CABECALHO_BLOCO_INVALIDO')
        if total is None:
            falha('WEBMINIO_CADASTRO_TOTAL_GERAL_AUSENTE')
        if bloco_aberto:
            falha('WEBMINIO_CADASTRO_BLOCO_SEM_FECHAMENTO')
        if (total[0], total[1]) != (len(registros), len(blocos)):
            falha('WEBMINIO_CADASTRO_CONTAGEM_UNIDADES_DIVERGENTE', total[2])
        if len(titulos) != 1 or len(datas) != 1:
            falha('WEBMINIO_CADASTRO_MOLDURA_DIVERGENTE')
        titulo = next(iter(titulos))
        if not titulo or normalizar_assinatura(titulo) != normalizar_assinatura(self.titulo_metadado):
            falha('WEBMINIO_CADASTRO_IDENTIDADE_INCOMPLETA')
        return dict(formato=FORMATO, titulo=titulo, nome=normalizar_assinatura(titulo), codigo=None,
                    impresso_em_original=next(iter(datas)), fuso_documental=None,
                    unidades_resumo=total[0], blocos=[{'bloco': b, 'unidades': n} for b, n in blocos],
                    paginas=len(self.paginas), endereco='', cnpj=None), registros


def identificar(conteudo):
    return FonteCadastroWebminio(conteudo).identidade


def reconhecer(conteudo, perfis, *, escolha=None):
    """Retorna (perfil, codigo, formato) somente para perfis habilitados; senão None."""
    identidade = identificar(conteudo)
    habilitados = [p for p in perfis.values() if p.get('cadastro_portal_webminio') is True]
    matches = [p for p in habilitados
               if identidade['nome'] in {normalizar_assinatura(a) for a in p['aliases']}]
    if not matches:
        return None
    if len(matches) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = matches[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    return dict(perfil, identificacao_diagnostica='titulo_documento_portal'), '', FORMATO


class LeitorCadastroWebminio:
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        fonte = FonteCadastroWebminio(conteudo)

        def origem(linha, inicio=0, fim=10_000):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=fonte.digest,
                leitor_versao=contexto.leitor_versao or FORMATO+'@1', pagina=linha.pagina, linha=linha.numero,
                identificador=f'p{linha.pagina}_l{linha.numero}_x{int(inicio)}_{int(fim)}')

        unidades, pessoas, ressalvas, chaves = [], [], [], {}
        for r in fonte.registros:
            chave = chave_unidade(r['bloco'], r['unidade'])
            if chave in chaves:
                falha('WEBMINIO_CADASTRO_UNIDADE_DUPLICADA' if chaves[chave] == (r['bloco'], r['unidade'])
                      else 'WEBMINIO_CADASTRO_COLISAO_IDENTIDADE_NORMALIZADA', r['linha'])
            chaves[chave] = (r['bloco'], r['unidade'])
            uid = id_estavel('uni_real', contexto.condominio_id, chave)
            o = origem(r['linha'])
            nome = ' '.join(' '.join(t.split()) for t, l in r['nome'])
            campos = [CampoCadastroBBZ(papel='unidade', secao='portal_webminio', campo='Unidade',
                          valor_original=r['celula_unidade'], origem=o, x_inicio=0, x_fim=0, y=r['linha'].y)]
            campos += [CampoCadastroBBZ(papel='titular', secao='portal_webminio', campo='Nome', valor_original=t,
                           origem=origem(l), x_inicio=0, x_fim=0, y=l.y) for t, l in r['nome']]
            alertas, emails, telefones = [], [], []
            if r['email']:
                bruto, x = r['email']
                campos.append(CampoCadastroBBZ(papel='titular', secao='portal_webminio', campo='E-mail',
                    valor_original=bruto, origem=origem(r['linha'], x, x), x_inicio=x, x_fim=x, y=r['linha'].y))
                for email in re.split(r'[;,\s]+', bruto):
                    if email_valido(email):
                        emails.append((email, origem(r['linha'], x, x)))
                    elif email:
                        alertas.append('EMAIL_NAO_SEGMENTADO')
            if r['telefone']:
                bruto, x = r['telefone']
                campos.append(CampoCadastroBBZ(papel='titular', secao='portal_webminio', campo='Telefone',
                    valor_original=bruto, origem=origem(r['linha'], x, x), x_inicio=x, x_fim=x, y=r['linha'].y))
                lidos, valido = _telefone(bruto)
                if not valido:
                    alertas.append('TELEFONE_NAO_SEGMENTADO')
                telefones.extend((t, origem(r['linha'], x, x)) for t in lidos)
            unidades.append(Unidade(id=uid, administradora_id=contexto.administradora_id,
                condominio_id=contexto.condominio_id, bloco_original=r['bloco'], unidade_original=r['unidade'],
                chave_normalizada=chave, normalizador_versao='identidade_real_v1', origem=o))
            participantes = (ParticipanteBBZ(papel='titular', nome=nome, telefones=tuple(telefones),
                                             emails=tuple(emails)),)
            ficha = FichaCadastroBBZ(unidade_id=uid, codigo_cliente_original=r['celula_unidade'],
                cabecalhos=(o,), participantes=participantes, campos=tuple(campos),
                alertas=tuple(sorted(set(alertas))))
            tels = list(dict.fromkeys(t for t, _ in telefones))
            mails = list(dict.fromkeys(e for e, _ in emails))
            pessoas.append(Pessoa(id=id_estavel('pessoa_webminio_cadastro', uid), unidade_id=uid, nome=nome,
                relacao_unidade='cadastrado_portal_webminio_papel_nao_informado', origem=o,
                contato=Contato(telefones=tuple(tels[:5]), emails=tuple(mails[:3]), origem=o)))
            ressalvas.append(RessalvaLeitura(codigo='BBZ_CADASTRO_FICHA_ORIGINAL', gravidade='informativo',
                registro_id=uid, origens=ficha.cabecalhos, valores_originais=(ficha.model_dump_json(),)))
            for codigo in ficha.alertas:
                ressalvas.append(RessalvaLeitura(codigo=codigo, registro_id=uid, origens=(o,)))
            if len(tels) > 5 or len(mails) > 3:
                ressalvas.append(RessalvaLeitura(codigo='CONTATOS_EXCEDENTES_PRESERVADOS', registro_id=uid, origens=(o,)))
        primeira = fonte.registros[0]['linha'] if fonte.registros else falha('WEBMINIO_CADASTRO_SEM_UNIDADES')
        meta = dict(fonte.identidade, cabecalhos=len(fonte.registros),
                    continuidades=sum(len(r['nome']) - 1 for r in fonte.registros))
        ressalvas.append(RessalvaLeitura(codigo='BBZ_CADASTRO_IDENTIDADE_E_COMPLETUDE', gravidade='informativo',
            origens=(origem(primeira),), valores_originais=(json.dumps(meta, ensure_ascii=False, sort_keys=True),)))
        ressalvas.append(RessalvaLeitura(codigo='CADASTRO_PORTAL_SEM_DOCUMENTO_CODIGO_E_PAPEL', gravidade='informativo',
            origens=(origem(primeira),), valores_originais=(
                'Lista do portal sem CPF/CNPJ, código do condomínio ou papel do cadastrado; identidade pelo título interno do documento.',)))
        return LoteCanonico(unidades=tuple(unidades), pessoas=tuple(pessoas), boletos=(), ressalvas=tuple(ressalvas))
