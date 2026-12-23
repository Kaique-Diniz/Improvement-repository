"""Reconhecimento BCF: papel do arquivo, identidade do condomínio e leitor.

O "RelatorioDevedores" (XLSX) não imprime o condomínio: vale o hash homologado ou a confirmação
do usuário entre os perfis BCF; o cadastro ("RELATÓRIO DE UNIDADES") imprime código e nome, que
precisam coincidir com o perfil. Nome do arquivo nunca comprova a associação.
"""
from hashlib import sha256
import re
import unicodedata

from .bcf_cadastro_pdf import FORMATO as FORMATO_CADASTRO, LeitorCadastroBCF, eh_cadastro_bcf, identificar
from .bcf_xlsx import FORMATO, LeitorDevedoresBCF, eh_devedores_bcf
from .text_support import ContextoLeitura, ErroLeitura

FAMILIA = 'bcf'


class IdentidadeBCFNaoComprovada(ErroLeitura):
    def __init__(self, candidatos):
        super().__init__('BCF_IDENTIDADE_PROVAVEL_CONFIRME_PERFIL')
        self.candidatos = tuple(candidatos)


def papel_bcf(conteudo):
    if conteudo.startswith(b'PK') and eh_devedores_bcf(conteudo):
        return 'inadimplencia'
    if conteudo.startswith(b'%PDF-') and eh_cadastro_bcf(conteudo):
        return 'cadastro'
    return None


def _nome(texto):
    return re.sub(r'[^A-Z0-9]', '', unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode().upper())


def reconhecer(conteudo, perfis, *, cadastro=False, escolha=None, papel=None):
    papel = papel or papel_bcf(conteudo)
    if papel == 'cadastro' and not cadastro:
        raise ErroLeitura('CADASTRO_NO_CAMPO_DE_INADIMPLENCIA')
    if papel == 'inadimplencia' and cadastro:
        raise ErroLeitura('INADIMPLENCIA_NO_CAMPO_DE_CADASTRO')
    if papel is None:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    familia = [p for p in perfis.values() if p.get('familia') == FAMILIA]
    if escolha not in (None, 'auto') and escolha not in {p['id'] for p in familia}:
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    if cadastro:
        codigo, nome = identificar(conteudo)
        achados = [p for p in familia if p.get('codigo_origem_documentado') == codigo
                   and _nome(nome) in {_nome(a) for a in p.get('aliases', ())}]
        if len(achados) != 1:
            raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
        if escolha not in (None, 'auto', achados[0]['id']):
            raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
        return (dict(achados[0], identificacao_diagnostica='codigo_e_nome_do_condominio_impressos_no_cadastro'),
                codigo, FORMATO_CADASTRO)
    digest = sha256(conteudo).hexdigest()
    conhecidos = [p for p in familia if p.get('fontes_homologacao_sha256', {}).get('inadimplencia') == digest]
    if len(conhecidos) > 1 or (conhecidos and escolha not in (None, 'auto', conhecidos[0]['id'])):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    if conhecidos:
        perfil, modo = conhecidos[0], 'fonte_homologada_por_hash'
    elif escolha in (None, 'auto'):
        # Estrutura validada antes de pedir a confirmação: nunca se confirma um arquivo ilegível.
        LeitorDevedoresBCF().ler(conteudo, contexto=ContextoLeitura('identificacao', 'adm_bcf', FORMATO, 'identificacao', '0'))
        raise IdentidadeBCFNaoComprovada(p['id'] for p in familia)
    else:
        perfil, modo = perfis[escolha], 'condominio_informado_pelo_usuario'
    return dict(perfil, identificacao_diagnostica=modo), perfil['codigo_origem_documentado'], FORMATO


def leitor(cadastro):
    return LeitorCadastroBCF() if cadastro else LeitorDevedoresBCF()
