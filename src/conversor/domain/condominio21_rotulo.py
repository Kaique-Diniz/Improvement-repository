"""Natureza principal de um boleto Condomínio21 para a descrição da dívida (apresentação).

Só duas composições têm natureza comprovada: uma única "COTA CONDOMÍNIAL" entre os componentes,
ou um único componente "ACORDO (nn/nn)". Qualquer outra composição devolve None (sem inferência).
"""
import re
import unicodedata

COTA = 'COTA CONDOMÍNIAL'
ACORDO = re.compile(r'ACORDO \([0-9]{2}/[0-9]{2}\)')


def _ascii(texto):
    return unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode()


def natureza_principal(naturezas):
    naturezas = list(naturezas)
    if naturezas.count(COTA) == 1 and not any(ACORDO.fullmatch(n) for n in naturezas):
        return _ascii(COTA)
    if len(naturezas) == 1 and ACORDO.fullmatch(naturezas[0]):
        return naturezas[0]
    return None


TAXA_CONDOMINIAL = 'TAXA CONDOMINIAL'


def rotulo_logo(naturezas, mes, ano):
    """Descrição da carta da LOGO (template de outubro/2026 do Residencial Solar dos Mares), pelo Mês Ref.

    Boleto com "TAXA CONDOMINIAL" -> "COTA MM/AAAA"; um único componente -> natureza impressa + " (MM/AAAA)"
    (ex.: "TAXA SALÃO DE FESTAS (07/2025)", "ACORDOS (02/10) (05/2026)"); outra composição -> "COTA MM/AAAA".
    Devolve (rótulo, base de auditoria).
    """
    naturezas = list(naturezas)
    if TAXA_CONDOMINIAL in naturezas:
        return f'COTA {mes}/{ano}', 'cota_taxa_condominial_competencia'
    if len(naturezas) == 1:
        return f'{naturezas[0]} ({mes}/{ano})', 'natureza_unica_competencia'
    return f'COTA {mes}/{ano}', 'competencia_comprovada'
