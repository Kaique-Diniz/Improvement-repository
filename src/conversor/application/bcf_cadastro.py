"""BCF: associação do "RELATÓRIO DE UNIDADES" ao "RelatorioDevedores".

Mesma política do CIPA (``cipa_cadastro.associar``): na MESMA unidade, só a ficha de
proprietário/coproprietário com o MESMO nome do proprietário do financeiro fornece CPF/CNPJ,
telefones e e-mails; inquilinos e outros nomes ficam só na auditoria; sem ficha correspondente,
alerta por título sem alterar elegibilidade. Nomes comparados sem acentos, caixa e espaços (o
cadastro quebra nomes longos em duas linhas da célula).

Contatos (templates de novembro e dezembro/2026 do Via Alto Mapendi 2): e-mails da linha de
contatos do próprio financeiro (atribuída só quando o pagador é o proprietário) antes dos e-mails
da ficha; telefones da ficha (celulares primeiro) antes dos do financeiro; sem repetição.
"""
import unicodedata

from conversor.domain.canonical import Contato
from .cipa_cadastro import associar as associar_por_nome_e_unidade

POLITICA = 'bcf_nome_e_unidade_comprovados@1'
PAPEIS_ELEGIVEIS = ('bcf_proprietario', 'bcf_coproprietario')


def _nome(texto):
    sem_acento = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode()
    return ''.join(sem_acento.split()).casefold()


def _mesclar(financeiro, ficha):
    emails = list(dict.fromkeys((*financeiro.emails, *ficha.emails)))
    telefones = list(dict.fromkeys((*ficha.telefones, *financeiro.telefones)))
    return Contato(telefones=tuple(telefones[:5]), emails=tuple(emails[:3]), origem=ficha.origem or financeiro.origem)


def associar(lote, cadastro=None):
    return associar_por_nome_e_unidade(lote, cadastro, prefixo='BCF', politica=POLITICA, chave_nome=_nome,
                                       ficha_elegivel=lambda p: p.relacao_unidade in PAPEIS_ELEGIVEIS,
                                       mesclar_contato=_mesclar)
