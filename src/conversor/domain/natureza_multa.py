"""Rótulo COTA/MULTA pelo vencimento (decisão do responsável, Praça Pompeia, 18/12/2026).

Recibo cujos componentes impressos são todos multa ("MULTA ...") vira "MULTA MM/AAAA - N"; qualquer outra
composição (com condomínio, fundo, consumos etc.) vira "COTA MM/AAAA - N". O mês é o do vencimento, só como
apresentação; os históricos originais ficam na auditoria. Não altera elegibilidade.
"""
import unicodedata


def _normal(texto):
    return ' '.join(unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode().upper().split())


def natureza_cota_ou_multa(descricoes):
    normais = [_normal(d) for d in descricoes]
    return 'MULTA' if normais and all(d.startswith('MULTA') for d in normais) else 'COTA'
