"""Recibos com marca de legenda retidos para revisão, só por decisão explícita do responsável no perfil.

"apontamentos_retidos" lista códigos impressos na legenda (ex.: ["AJ"] - Acordo Judicial no Clube Vivavita,
decisão de 22/12/2026). Cada boleto com uma dessas marcas recebe ressalva crítica e fica em revisão: não é
excluído nem somado, e o restante do lote segue as regras do perfil. Códigos fora da lista não mudam nada.
"""
from conversor.domain.canonical import RessalvaLeitura

CODIGO = 'APONTAMENTO_RETIDO_PARA_REVISAO'


def reter_apontamentos(lote, codigos):
    codigos = frozenset(codigos)
    if not codigos:
        return lote
    novas = []
    for b in lote.boletos:
        marcas = [a for a in b.apontamentos if a.codigo_original in codigos]
        if marcas:
            novas.append(RessalvaLeitura(codigo=CODIGO, gravidade='critico', registro_id=b.id,
                                         origens=tuple(a.origem for a in marcas),
                                         valores_originais=tuple(a.codigo_original for a in marcas)))
    return lote.model_copy(update={'ressalvas': lote.ressalvas + tuple(novas)}) if novas else lote
