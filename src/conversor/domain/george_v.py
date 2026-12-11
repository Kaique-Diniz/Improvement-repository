"""Condomínio Edifício George V Residence – Itaim (ZANGARI, código 634).

Template de 09/11/2026: o relatório traz Bloco "0" e unidade com seis dígitos, "00" + andar +
apartamento de um dígito ("000036" = 3º andar, apto 6) -> BL00-UNI0306; CEDENTE
BL00-UNI0306-GEORGE V RESIDENCE - ITAIM. A unidade textual "ATLANT" aparece literal
(BL00-UNIATLANT). Qualquer outra forma (ex.: "POWER2") não tem codificação documentada.
"""
import re

LITERAIS = frozenset({'ATLANT'})


def complemento_unidade(bloco, unidade):
    if bloco != '0':
        raise ValueError('GEORGE_V_BLOCO_NAO_DOCUMENTADO')
    if unidade in LITERAIS:
        return f'BL00-UNI{unidade}'
    m = re.fullmatch(r'00([0-9]{3})([1-9])', unidade)
    if m is None or not 1 <= int(m[1]) <= 99:
        raise ValueError('GEORGE_V_UNIDADE_NAO_DOCUMENTADA')
    return f'BL00-UNI{int(m[1]):02d}0{m[2]}'


def natureza_recibo(historicos):
    """Rótulo do recibo, decisão do responsável (11/12/2026), conferida no template de 09/11/2026.

    Recibo com "COTA ORD" -> COTA; sem cota e com o rateio "AR CONDICIONADO" -> EXTRA;
    demais (cessão de espaço, rescisão...) -> COTA. Mês do rótulo = vencimento (apresentação).
    """
    textos = [' '.join(h.upper().split()) for h in historicos]
    if any(t.startswith('COTA ORD') for t in textos):
        return 'COTA'
    if any(t.startswith('AR CONDICIONADO') for t in textos):
        return 'EXTRA'
    return 'COTA'
