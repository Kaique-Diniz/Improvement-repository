"""Fonte composta: um condomínio que a administradora publica em mais de um código.

Exemplo: residencial e lojas com relatórios e cadastros próprios, importados como um único
condomínio. Cada segmento é lido e conferido isoladamente (código, nome, fechamentos); a
união só ocorre depois, sem sobreposição de unidades, e o cadastro de um segmento nunca é
cruzado com unidades de outro.
"""
from collections import Counter

from conversor.domain.canonical import LoteCanonico, RessalvaLeitura
from conversor.readers.text_support import ErroLeitura

from .bbz_cadastro import POLITICA, cruzar_cadastro_bbz
from .cadastro import cruzar_cadastro


def unir_lotes(lotes):
    """Une lotes de segmentos do mesmo condomínio; unidades/boletos repetidos bloqueiam."""
    try:
        return LoteCanonico(unidades=tuple(u for l in lotes for u in l.unidades),
            boletos=tuple(b for l in lotes for b in l.boletos),
            pessoas=tuple(p for l in lotes for p in l.pessoas),
            ressalvas=tuple(r for l in lotes for r in l.ressalvas))
    except ValueError:
        raise ErroLeitura('FONTES_COMPOSTAS_SOBREPOSTAS') from None


def sublote(lote, unidade_ids):
    ids = set(unidade_ids)
    return LoteCanonico(unidades=tuple(u for u in lote.unidades if u.id in ids),
        boletos=tuple(b for b in lote.boletos if b.unidade_id in ids),
        pessoas=tuple(p for p in lote.pessoas if p.unidade_id in ids))


def cruzar_cadastros_bbz_compostos(lote, segmentos, *, endereco_configurado=None):
    """Cruza o cadastro de cada segmento somente com as unidades financeiras do mesmo segmento.

    ``segmentos``: dicts com ``codigo_origem``, ``rotulo``, ``unidade_ids`` e ``cadastro``
    (lote cadastral do mesmo código ou ``None`` quando não fornecido).
    """
    pessoas = {p.unidade_id: p for p in lote.pessoas}
    ressalvas = list(lote.ressalvas)
    auditoria, resumo, fontes, principal = {}, Counter(), [], None
    for segmento in segmentos:
        parcial = sublote(lote, segmento['unidade_ids'])
        base = {'codigo_origem': segmento['codigo_origem'], 'rotulo': segmento['rotulo'],
                'unidades_financeiras': len(parcial.unidades)}
        if segmento['cadastro'] is None:
            for u in parcial.unidades:
                auditoria[u.id] = {'unidade_id': u.id, 'politica': POLITICA, 'estado': 'sem_cadastro',
                    'motivos': ['CADASTRO_COMPLEMENTAR_AUSENTE'], 'documento_vinculado': False,
                    'telefones_aproveitados': 0, 'emails_aproveitados': 0,
                    'financeiro_original': pessoas[u.id].model_dump(mode='json'), 'dados_retidos': []}
                ressalvas.append(RessalvaLeitura(codigo='CADASTRO_COMPLEMENTAR_AUSENTE',
                    registro_id=u.id, origens=(u.origem,)))
            fontes.append(base | {'cadastro': 'nao_fornecido'})
            continue
        saida, dados = cruzar_cadastro_bbz(parcial, segmento['cadastro'], endereco_configurado=endereco_configurado)
        pessoas.update({p.unidade_id: p for p in saida.pessoas})
        ressalvas.extend(saida.ressalvas)
        auditoria.update(dados['unidades'])
        resumo.update({k: v for k, v in dados['resumo'].items() if isinstance(v, int) and not isinstance(v, bool)})
        fontes.append(base | {'cadastro': 'cruzado', 'identidade_documental': dados['identidade_documental'],
            'resumo': dados['resumo'], 'endereco_original_pdf': dados['endereco_original_pdf'],
            'divergencias_endereco_configurado': dados['divergencias_endereco_configurado']})
        principal = principal or dados
    if principal is None:
        raise ErroLeitura('FONTES_COMPOSTAS_SEM_CADASTRO')
    saida = LoteCanonico(unidades=lote.unidades, boletos=lote.boletos,
        pessoas=tuple(pessoas[u.id] for u in lote.unidades), ressalvas=tuple(ressalvas))
    return saida, {'politica': principal['politica'], 'reconhecido': True, 'resumo': dict(resumo),
        'unidades': auditoria, 'identidade_documental': principal['identidade_documental'],
        'endereco_fisico_pdf': principal['endereco_fisico_pdf'],
        'endereco_original_pdf': principal['endereco_original_pdf'],
        'divergencias_endereco_configurado': sorted({k for f in fontes for k in f.get('divergencias_endereco_configurado', ())}),
        'fontes_compostas': fontes,
        'limite': principal['limite'] + ' Fonte composta: cada cadastro só é cruzado com o seu próprio código.'}


def cruzar_cadastros_compostos(lote, segmentos):
    """Cadastro genérico por segmento (ex.: Superlógica, um relatório por torre).

    Cada cadastro só é cruzado com as unidades financeiras do mesmo código; segmento sem
    cadastro mantém o titular do relatório financeiro e registra a ausência.
    """
    pessoas = {p.unidade_id: p for p in lote.pessoas}
    ressalvas = list(lote.ressalvas)
    for segmento in segmentos:
        parcial = sublote(lote, segmento['unidade_ids'])
        if segmento['cadastro'] is None:
            ressalvas.extend(RessalvaLeitura(codigo='CADASTRO_COMPLEMENTAR_AUSENTE', registro_id=u.id, origens=(u.origem,))
                             for u in parcial.unidades)
            continue
        saida = cruzar_cadastro(parcial, segmento['cadastro'])
        pessoas.update({p.unidade_id: p for p in saida.pessoas})
        ressalvas.extend(saida.ressalvas)
    return LoteCanonico(unidades=lote.unidades, boletos=lote.boletos,
                        pessoas=tuple(pessoas[u.id] for u in lote.unidades), ressalvas=tuple(ressalvas))


def segmentos_ausentes(perfil, codigos_recebidos):
    """Segmentos declarados no perfil sem relatório nesta conversão (na ordem do perfil)."""
    return [s for s in perfil['fontes_compostas']['segmentos'] if s['codigo_origem'] not in set(codigos_recebidos)]
