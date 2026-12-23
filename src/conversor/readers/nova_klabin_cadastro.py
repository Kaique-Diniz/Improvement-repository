"""Cadastro de unidades do Nattur Nova Klabin (XLSX "Worksheet", 21 colunas).

Várias pessoas por unidade (proprietários e inquilinos). O leitor só estrutura e preserva;
não cria pessoas canônicas nem boletos. A associação ao devedor fica na aplicação.
Sem título interno: a identidade vem do perfil já comprovado pela inadimplência.
"""
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
import re

from openpyxl import load_workbook

from conversor.adapters.document_probe import SondadorLocal
from conversor.domain.canonical import Origem, RessalvaLeitura, Telefone
from .contact_segments import segmentar_emails, segmentar_telefones
from .passaredo_cadastro import normalizar_documento
from .text_support import ErroLeitura

FORMATO = 'nova_klabin_cadastro_xlsx_v1'
CABECALHO = ('Tipo*', 'Bloco*', 'Unidade*', 'Fração ideal', 'Área m²', 'Função', 'Cpf/Cnpj*', 'Nome*',
             'E-mail de acesso', 'E-mail adicional', 'Telefone Fixo', 'Telefone Móvel', 'Telefone comercial',
             'Cobrança', 'CEP', 'Rua/Logradouro', 'Número', 'Complemento', 'Bairro', 'Município', 'Estado')


def falha(codigo, linha=None):
    raise ErroLeitura('NK_CADASTRO_' + codigo, linha=linha)


def _texto(v):
    return '' if v is None else str(v).strip()


@dataclass(frozen=True)
class RegistroUnidade:
    bloco: str
    unidade: str
    funcao: str
    nome: str
    documento: object
    telefones: tuple
    emails: tuple
    origem: Origem


@dataclass(frozen=True)
class CadastroNovaKlabin:
    registros: tuple
    ressalvas: tuple
    unidades: tuple = ()
    pessoas: tuple = ()
    boletos: tuple = ()


def estrutura_reconhecida(conteudo):
    """Cabeçalho exato na única aba "Worksheet"; qualquer falha significa outro formato."""
    try:
        book = load_workbook(BytesIO(conteudo), read_only=True, data_only=False, keep_links=False)
        try:
            if book.sheetnames != ['Worksheet']:
                return False
            primeira = next(book['Worksheet'].iter_rows(min_row=1, max_row=1, values_only=True), ())
            return tuple(_texto(v) for v in primeira) == CABECALHO
        finally:
            book.close()
    except Exception:
        return False


class LeitorCadastroNovaKlabin:
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        if (contexto.administradora_id, contexto.condominio_id) != ('oma', 'condominio_nattur_nova_klabin'):
            falha('CONTEXTO_DIVERGENTE')
        probe = SondadorLocal().sondar(conteudo, arquivo_id='verificacao_cadastro_nova_klabin')
        if probe.tipo != 'xlsx' or probe.bloqueios or not probe.completo:
            falha('NAO_EXTRAIVEL')
        book = load_workbook(BytesIO(conteudo), data_only=False, keep_links=False)
        try:
            if book.sheetnames != ['Worksheet']:
                falha('ABA_INVALIDA')
            s = book['Worksheet']
            if any(c.data_type == 'f' for row in s.iter_rows() for c in row):
                falha('FORMULA_NAO_SUPORTADA')
            linhas = [tuple(c.value for c in row) for row in s.iter_rows()]
        finally:
            book.close()
        if not linhas or tuple(_texto(v) for v in linhas[0]) != CABECALHO:
            falha('CABECALHO_INVALIDO', 1)
        digest = sha256(conteudo).hexdigest()
        registros, notas = [], []
        for n, valores in enumerate(linhas[1:], 2):
            texto = tuple(_texto(v) for v in valores)
            if not any(texto):
                continue
            if len(texto) != len(CABECALHO):
                falha('COLUNAS_INVALIDAS', n)
            o = Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                       leitor_versao=contexto.leitor_versao or FORMATO + '@1', linha=n, identificador=f'Worksheet_A_U{n}')
            original = json.dumps(dict(zip(CABECALHO, texto)), ensure_ascii=False)
            notas.append(RessalvaLeitura(codigo='NK_CADASTRO_ORIGINAL', gravidade='informativo', origens=(o,),
                                         valores_originais=(original,)))
            documento = normalizar_documento(valores[6]) if texto[6] else None
            if texto[6] and documento is None:
                notas.append(RessalvaLeitura(codigo='NK_CADASTRO_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', origens=(o,),
                                             valores_originais=(texto[6],)))
            digitos, pendentes = segmentar_telefones([t for t in texto[10:13] if t])
            sem_ddd = [re.sub(r'\D', '', t) for t in pendentes if re.fullmatch(r'[0-9]{4,5}-?[0-9]{4}', t)]
            pendentes = [t for t in pendentes if not re.fullmatch(r'[0-9]{4,5}-?[0-9]{4}', t)]
            # 8/9 dígitos sem DDD: DDD vazio, sem herdar código de outro contato.
            digitos += [d for d in sem_ddd if d not in digitos]
            if pendentes:
                notas.append(RessalvaLeitura(codigo='NK_CADASTRO_TELEFONE_NAO_ATRIBUIDO', origens=(o,),
                                             valores_originais=tuple(pendentes)))
            emails, invalidos = segmentar_emails([re.sub(r'\s+', ';', t) for t in texto[8:10] if t])
            if invalidos:
                notas.append(RessalvaLeitura(codigo='NK_CADASTRO_EMAIL_NAO_ATRIBUIDO', origens=(o,),
                                             valores_originais=tuple(invalidos)))
            telefones = tuple(Telefone(ddd='' if len(d) < 10 else d[:2], numero=d if len(d) < 10 else d[2:])
                              for d in digitos[:5])
            registros.append(RegistroUnidade(bloco=texto[1], unidade=texto[2], funcao=texto[5],
                nome=' '.join(texto[7].split()), documento=documento, telefones=telefones,
                emails=tuple(e.lower() for e in emails[:3]), origem=o))
        if not registros:
            falha('VAZIO')
        return CadastroNovaKlabin(registros=tuple(registros), ressalvas=tuple(notas))
