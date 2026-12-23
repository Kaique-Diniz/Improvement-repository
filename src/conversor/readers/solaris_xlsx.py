"""Administração Solaris: RELATORIO_INADIMPLENCIA e CMNY_REL_001_UNIDADES em XLSX.

Nenhum dos dois relatórios traz o nome do condomínio: só o cabeçalho, as linhas por unidade
e o rodapé "N Item(ns)" + "Gerado em dd/mm/aaaa hh:mm". A identidade vem da escolha do
usuário (ou de fonte homologada por hash), nunca do nome do arquivo.

Inadimplência: uma linha por cobrança, sem número de recibo; VALOR é o original, juros,
multa, correção e honorários ficam separados e ATUAL é conferido como soma. Competência
não é inferida da descrição (texto livre), que fica preservada na auditoria.
Unidades: uma linha por unidade; documento e contatos são evidências da unidade.

Unidade sem bloco (ex.: "CS007", "CS109-A", "CS200 - B" no Residencial Laranjeiras) só com o prefixo
declarado no perfil: bloco original vazio e unidade preservada como impressa.
Lançamento repetido com o mesmo conteúdo falha a leitura; só com repetidos="reter" declarado no perfil
todas as ocorrências são lidas (cada uma com sua linha) e retidas para revisão, nunca somadas ou descartadas.
"""
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from io import BytesIO
import json
import re

from openpyxl import load_workbook

from conversor.adapters.document_probe import SondadorLocal
from conversor.domain.canonical import (Boleto, Composicao, Contato, EvidenciaDocumento, ItemComposicao,
                                        LoteCanonico, Origem, Pessoa, RessalvaLeitura, Telefone, Unidade)
from conversor.domain.documents import CONTATO_UNIDADE
from conversor.domain.identity import chave_unidade
from conversor.domain.recognition import normalizar_assinatura
from .contact_segments import segmentar_emails
from .passaredo_cadastro import normalizar_documento
from .text_support import ErroLeitura, id_estavel

FORMATO = 'solaris_inadimplencia_xlsx_v1'
FORMATO_CADASTRO = 'solaris_unidades_xlsx_v1'
CABECALHO = ('UNIDADE', 'RESPONSAVEL', 'DESCRICAO', 'VENCIMENTO', 'DIAS', 'VALOR', 'JUROS', 'MULTA', 'CORRECAO',
             'HONORARIOS', 'ATUAL')
CABECALHO_CADASTRO = ('UNIDADE', 'RESPONSAVEL', 'EMAIL', 'CPF/CNPJ', 'FRACAO', 'FONE', 'CELULAR', 'HABILITADO',
                      'ALUGADO', 'PETS', 'CONDOMINOS', 'RG', 'CPF', 'PROFISSAO', 'VEICULOS', 'DESDE', 'ENDERECO')
# Colunas do cadastro preservadas na auditoria; as demais (veículos, RG, pets...) não são usadas.
AUDITADAS = ('UNIDADE', 'RESPONSAVEL', 'EMAIL', 'CPF/CNPJ', 'FONE', 'CELULAR')
UNIDADE = re.compile(r'([A-Z]{1,3}) ([A-Z]{2}[0-9]{3})')
ITENS = re.compile(r'([0-9]+) Item\(ns\)')
GERADO = re.compile(r'Gerado em ([0-9]{2}/[0-9]{2}/[0-9]{4}) [0-9]{2}:[0-9]{2}')
# DDD explícito: (92), (092) ou 92 seguido de espaço; número 9999-9999, 99999-9999 ou 9.9999-9999.
TELEFONE = re.compile(r'(?<![0-9])(?:\(0?([0-9]{2})\)\s*|([0-9]{2})\s+)?([0-9]{4,5}|[0-9]\.[0-9]{4})-?([0-9]{4})(?![0-9])')
CENTAVO = Decimal('0.01')


def falha(codigo, linha=None):
    raise ErroLeitura('SOLARIS_' + codigo, linha=linha)


def _texto(v):
    return '' if v is None else str(v).strip()


def _linhas(conteudo, arquivo_id, cabecalho):
    probe = SondadorLocal().sondar(conteudo, arquivo_id=arquivo_id)
    if probe.tipo != 'xlsx' or probe.bloqueios or not probe.completo:
        falha('XLSX_NAO_EXTRAIVEL')
    book = load_workbook(BytesIO(conteudo), data_only=False, keep_links=False)
    try:
        if book.sheetnames != ['Sheet1']:
            falha('ABAS_INVALIDAS')
        s = book['Sheet1']
        if any(c.data_type == 'f' for row in s.iter_rows() for c in row):
            falha('FORMULA_NAO_SUPORTADA')
        linhas = [tuple(c.value for c in row) for row in s.iter_rows()]
    finally:
        book.close()
    if not linhas or tuple(_texto(v) for v in linhas[0]) != cabecalho:
        falha('CABECALHO_INVALIDO', 1)
    return linhas


def estrutura(conteudo):
    """'inadimplencia', 'cadastro' ou None, só pelo cabeçalho exato da única aba."""
    try:
        book = load_workbook(BytesIO(conteudo), read_only=True, data_only=False, keep_links=False)
        try:
            if book.sheetnames != ['Sheet1']:
                return None
            primeira = tuple(_texto(v) for v in next(book['Sheet1'].iter_rows(min_row=1, max_row=1, values_only=True), ()))
        finally:
            book.close()
    except Exception:
        return None
    return {CABECALHO: 'inadimplencia', CABECALHO_CADASTRO: 'cadastro'}.get(primeira)


def _rodape(linhas, colunas):
    """Separa o corpo do rodapé (linha vazia, "N Item(ns)", "Gerado em ...") e confere a contagem."""
    fim = len(linhas)
    while fim > 1 and not any(_texto(v) for v in linhas[fim - 1]):
        fim -= 1
    if fim < 4:
        falha('RODAPE_AUSENTE')
    itens, gerado = (tuple(_texto(v) for v in linhas[i]) for i in (fim - 2, fim - 1))
    m_itens, m_gerado = ITENS.fullmatch(itens[0]), GERADO.fullmatch(gerado[0])
    if (m_itens is None or m_gerado is None or any(itens[1:]) or any(gerado[1:])
            or any(_texto(v) for v in linhas[fim - 3])):
        falha('RODAPE_INVALIDO', fim)
    corpo = [(n, linhas[n - 1]) for n in range(2, fim - 2)]
    if any(len(v) != colunas for _, v in corpo):
        falha('COLUNAS_INVALIDAS')
    vazias = [n for n, v in corpo if not any(_texto(x) for x in v)]
    if vazias:
        falha('LINHA_VAZIA_NO_CORPO', vazias[0])
    if int(m_itens[1]) != len(corpo):
        falha('CONTAGEM_DE_ITENS_DIVERGENTE', fim - 1)
    return corpo, datetime.strptime(m_gerado[1], '%d/%m/%Y').date()


def unidade_canonica(texto, contexto, origem, n, prefixo_sem_bloco=None):
    if prefixo_sem_bloco:
        if not re.fullmatch(re.escape(prefixo_sem_bloco) + r'[0-9]{3}(?: ?- ?[A-Z])?', texto):
            falha('UNIDADE_FORA_DO_PADRAO', n)
        bloco, numero = '', texto
    else:
        m = UNIDADE.fullmatch(texto)
        if m is None:
            falha('UNIDADE_FORA_DO_PADRAO', n)
        bloco, numero = m[1], m[2]
    chave = chave_unidade(bloco, numero)
    return Unidade(id=id_estavel('uni_real', contexto.condominio_id, chave), condominio_id=contexto.condominio_id,
                   administradora_id=contexto.administradora_id, bloco_original=bloco, unidade_original=numero,
                   chave_normalizada=chave, normalizador_versao='solaris_identidade_textual@1', origem=origem)


def _dinheiro(v, n):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        falha('VALOR_INVALIDO', n)
    bruto = Decimal(repr(v))
    valor = bruto.quantize(CENTAVO, rounding=ROUND_HALF_UP)
    # Floats do XLSX podem trazer resíduo binário; mais que isso não é centavo.
    if abs(bruto - valor) > Decimal('0.000001'):
        falha('VALOR_COM_MAIS_DE_DUAS_CASAS', n)
    return valor


class LeitorSolarisInadimplencia:
    formato_id = FORMATO

    def __init__(self, prefixo_sem_bloco=None, repetidos='falhar'):
        if repetidos not in ('falhar', 'reter'):
            raise ValueError('SOLARIS_POLITICA_DE_REPETIDOS_INVALIDA')
        self.prefixo_sem_bloco, self.repetidos = prefixo_sem_bloco, repetidos

    def ler(self, conteudo, *, contexto):
        linhas = _linhas(conteudo, 'verificacao_solaris_inadimplencia', CABECALHO)
        corpo, gerado = _rodape(linhas, len(CABECALHO))
        digest = sha256(conteudo).hexdigest()

        def origem(n):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest, leitor_versao=contexto.leitor_versao or FORMATO + '@1',
                          linha=n, identificador=f'Sheet1_A_K{n}', data_fonte=gerado)

        unidades, pessoas, boletos, notas, vistos = {}, {}, [], [], {}
        soma = dict.fromkeys(('VALOR', 'ATUAL'), Decimal(0))
        for n, valores in corpo:
            texto = tuple(_texto(v) for v in valores)
            o = origem(n)
            u = unidade_canonica(texto[0], contexto, o, n, self.prefixo_sem_bloco)
            nome = ' '.join(texto[1].split())
            if not nome:
                falha('RESPONSAVEL_AUSENTE', n)
            if u.id not in unidades:
                unidades[u.id] = u
                pessoas[u.id] = Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(nome)), unidade_id=u.id,
                                       nome=nome, relacao_unidade='responsavel_informado_na_inadimplencia', origem=o)
            elif normalizar_assinatura(pessoas[u.id].nome) != normalizar_assinatura(nome):
                falha('RESPONSAVEIS_DISTINTOS_NA_UNIDADE', n)
            try:
                vencimento = datetime.strptime(texto[3], '%d/%m/%Y').date()
            except ValueError:
                falha('VENCIMENTO_INVALIDO', n)
            if not re.fullmatch(r'-?[0-9]+', texto[4]):
                falha('DIAS_INVALIDO', n)
            v = {k: _dinheiro(valores[i], n) for i, k in enumerate(CABECALHO[5:], 5)}
            if v['VALOR'] <= 0 or any(v[k] < 0 for k in CABECALHO[6:]):
                falha('VALOR_INVALIDO', n)
            if sum(v[k] for k in CABECALHO[5:10]) != v['ATUAL']:
                falha('ATUAL_DIVERGE_DA_SOMA', n)
            descricao = ' '.join(texto[2].split())
            chave = (u.chave_normalizada, vencimento.isoformat(), descricao, str(v['VALOR']))
            if chave in vistos and self.repetidos != 'reter':
                falha('LANCAMENTO_DUPLICADO', n)
            ocorrencia = len(vistos.setdefault(chave, [])) + 1
            for k in soma:
                soma[k] += v[k]
            # Sem número de recibo: identidade pelo conteúdo, independente da posição da linha; a 2ª ocorrência
            # idêntica (só com repetidos="reter") acrescenta o número da ocorrência.
            identificador = 'SOL-' + sha256(json.dumps(chave if ocorrencia == 1 else chave + (ocorrencia,),
                                                       ensure_ascii=False).encode()).hexdigest()[:16]
            bid = id_estavel('boleto_solaris', contexto.condominio_id, identificador)
            vistos[chave].append((bid, o))
            boletos.append(Boleto(id=bid, identificador=identificador, condominio_id=contexto.condominio_id,
                unidade_id=u.id, vencimento=vencimento, competencia=None, emissao=None,
                composicao=Composicao(total_original=v['VALOR'], itens=(ItemComposicao(
                    codigo='valor_original', valor=v['VALOR'], origem=o, descricao_original=descricao or 'VALOR'),)),
                juros=v['JUROS'], multa=v['MULTA'], correcao=v['CORRECAO'], origens=(o,)))
            notas.append(RessalvaLeitura(codigo='SOLARIS_LANCAMENTO_ORIGINAL', gravidade='informativo', registro_id=bid,
                origens=(o,), valores_originais=(json.dumps(dict(zip(CABECALHO, texto)), ensure_ascii=False),)))
            if v['HONORARIOS']:
                notas.append(RessalvaLeitura(codigo='SOLARIS_HONORARIOS_PRESERVADOS', gravidade='informativo',
                    registro_id=bid, origens=(o,), valores_originais=(str(v['HONORARIOS']),)))
            if int(texto[4]) != (gerado - vencimento).days:
                notas.append(RessalvaLeitura(codigo='SOLARIS_DIAS_INFORMADOS_DIVERGEM_DA_GERACAO', gravidade='informativo',
                    registro_id=bid, origens=(o,), valores_originais=(texto[4],)))
        if not boletos:
            falha('SEM_LANCAMENTOS')
        for chave, ocorrencias in vistos.items():
            if len(ocorrencias) > 1:
                for bid, o in ocorrencias:
                    notas.append(RessalvaLeitura(codigo='SOLARIS_LANCAMENTO_IDENTICO_REPETIDO_RETIDO', gravidade='critico',
                        registro_id=bid, origens=tuple(x for _, x in ocorrencias),
                        valores_originais=(json.dumps({'ocorrencias': len(ocorrencias), 'linhas': [x.linha for _, x in ocorrencias]}),)))
        notas.append(RessalvaLeitura(codigo='SOLARIS_RODAPE_RECONCILIADO', gravidade='informativo',
            origens=(origem(len(linhas)),), valores_originais=(json.dumps({
                'itens': len(boletos), 'unidades': len(unidades), 'valor_original': str(soma['VALOR']),
                'total_atualizado': str(soma['ATUAL']), 'gerado_em': gerado.isoformat()}),)))
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas.values()), boletos=tuple(boletos),
                            ressalvas=tuple(notas))


def telefones(texto):
    """Números da célula FONE/CELULAR; DDD só quando explícito (parênteses ou 2 dígitos + espaço)."""
    achados, resto = [], texto
    for m in TELEFONE.finditer(texto):
        ddd = m[1] or m[2] or ''
        numero = m[3].replace('.', '') + m[4]
        if len(numero) == 9 and numero[0] != '9':
            continue  # não é celular de 9 dígitos: fica no resto e vira pendência
        achados.append((ddd, numero))
        resto = resto.replace(m[0], ' ', 1)
    pendentes = [p for p in re.split(r'[;,/]|\s{2,}', resto) if re.search(r'[0-9]', p)]
    return list(dict.fromkeys(achados)), [p.strip() for p in pendentes]


class LeitorSolarisUnidades:
    formato_id = FORMATO_CADASTRO

    def __init__(self, prefixo_sem_bloco=None):
        self.prefixo_sem_bloco = prefixo_sem_bloco

    def ler(self, conteudo, *, contexto):
        linhas = _linhas(conteudo, 'verificacao_solaris_unidades', CABECALHO_CADASTRO)
        corpo, gerado = _rodape(linhas, len(CABECALHO_CADASTRO))
        digest = sha256(conteudo).hexdigest()
        unidades, pessoas, notas = {}, [], []
        for n, valores in corpo:
            texto = tuple(_texto(v) for v in valores)
            o = Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                       leitor_versao=contexto.leitor_versao or FORMATO_CADASTRO + '@1', linha=n,
                       identificador=f'Sheet1_A_Q{n}', data_fonte=gerado)
            u = unidade_canonica(texto[0], contexto, o, n, self.prefixo_sem_bloco)
            if u.id in unidades:
                falha('CADASTRO_UNIDADE_REPETIDA', n)
            if not texto[1]:
                falha('CADASTRO_RESPONSAVEL_AUSENTE', n)
            unidades[u.id] = u
            campos = dict(zip(CABECALHO_CADASTRO, texto))
            notas.append(RessalvaLeitura(codigo='SOLARIS_CADASTRO_ORIGINAL', gravidade='informativo', registro_id=u.id,
                origens=(o,), valores_originais=(json.dumps({k: campos[k] for k in AUDITADAS}, ensure_ascii=False),)))
            doc_origem = o.model_copy(update={'identificador': f'Sheet1_D{n}'})
            bruto = campos['CPF/CNPJ']
            # Também ocorre CPF como 999999999-99 (sem pontos): mesmos 11 dígitos, DV conferido.
            documento = normalizar_documento(bruto.replace('-', '') if re.fullmatch(r'[0-9]{9}-[0-9]{2}', bruto) else bruto) if bruto else None
            if campos['CPF/CNPJ'] and documento is None:
                notas.append(RessalvaLeitura(codigo='SOLARIS_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', registro_id=u.id,
                                             origens=(doc_origem,), valores_originais=(campos['CPF/CNPJ'],)))
            fones, pendentes = [], []
            for coluna in ('FONE', 'CELULAR'):
                a, p = telefones(campos[coluna])
                fones += [f for f in a if f not in fones]
                pendentes += p
            if pendentes:
                notas.append(RessalvaLeitura(codigo='TELEFONE_INVALIDO_OU_SEM_DDD', registro_id=u.id, origens=(o,),
                                             valores_originais=tuple(pendentes)))
            emails, invalidos = segmentar_emails([re.sub(r'\s+', ';', campos['EMAIL'])]) if campos['EMAIL'] else ([], [])
            if invalidos:
                notas.append(RessalvaLeitura(codigo='EMAIL_NAO_SEGMENTADO', registro_id=u.id, origens=(o,),
                                             valores_originais=tuple(invalidos)))
            if len(fones) > 5 or len(emails) > 3:
                notas.append(RessalvaLeitura(codigo='SOLARIS_CONTATOS_EXCEDENTES_PRESERVADOS', gravidade='informativo',
                    registro_id=u.id, origens=(o,),
                    valores_originais=tuple(d + n_ for d, n_ in fones[5:]) + tuple(emails[3:])))
            pessoas.append(Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(texto[1])), unidade_id=u.id,
                nome=' '.join(texto[1].split()), relacao_unidade=CONTATO_UNIDADE, origem=o,
                evidencias_documentais=(EvidenciaDocumento(documento=documento, origem=doc_origem),) if documento else (),
                contato=Contato(telefones=tuple(Telefone(ddd=d, numero=num) for d, num in fones[:5]),
                                emails=tuple(e.lower() for e in emails[:3]), origem=o)))
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas), boletos=(), ressalvas=tuple(notas))
