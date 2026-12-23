"""Subtotal Habita que repete o Total Geral: aceite só por decisão explícita do responsável no perfil.

O leitor mantém SUBTOTAL_BLOCO_DIVERGENTE crítico (coincidência com o geral não comprova escopo) e marca
com SUBTOTAL_BLOCO_REPETE_TOTAL_GERAL o padrão exato: último "Total do Bloco" impresso imediatamente antes
do Total Geral, com os mesmos valores, e Total Geral reconciliado. Perfis com
"habita_subtotal_repete_total_geral_aceito" (ex.: Colors Alto da Lapa II - Liverpool, decisão de
22/12/2026) retiram apenas o crítico pareado com o marcador; qualquer outra divergência continua crítica.
"""
MARCADOR = 'SUBTOTAL_BLOCO_REPETE_TOTAL_GERAL'
CRITICO = 'SUBTOTAL_BLOCO_DIVERGENTE'


def aceitar_subtotal_repetido(lote):
    marcas = {(r.origens, r.valores_originais) for r in lote.ressalvas if r.codigo == MARCADOR}
    if not marcas:
        return lote
    ressalvas = tuple(r for r in lote.ressalvas if not (r.codigo == CRITICO and (r.origens, r.valores_originais) in marcas))
    return lote.model_copy(update={'ressalvas': ressalvas})
