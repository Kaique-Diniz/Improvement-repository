"""AlmahCondos: responsável financeiro vindo de "PROPRIETÁRIOS E LOCATÁRIOS".

O Relatório de Inadimplência não traz o nome do devedor. Política (Gibran, 17/12/2026): na mesma
unidade impressa ("0101", "VE-01"), o Proprietário único da linha da unidade fornece nome, CPF/CNPJ,
telefones e e-mails, como nos templates do condomínio. Sem cadastro, sem proprietário com nome ou com mais
de um proprietário: unidade sem nome/documento, com alerta por título; a regra geral de titular ausente retém
essas dívidas para revisão. Locatário nunca substitui o proprietário (fica só na auditoria do cadastro).
"""
from collections import Counter


def _unidade_no_cadastro(u):
    # Planilha com bloco ("BLOCO A 01") x cadastro "01 BLOCO A": mesmo bloco e número, como textos impressos.
    return f'{u.unidade_original} BLOCO {u.bloco_original}' if u.bloco_original else u.unidade_original

from conversor.domain.canonical import Contato, EvidenciaDocumento, Pessoa, RessalvaLeitura, documento_validado
from conversor.readers.text_support import ErroLeitura, id_estavel

POLITICA = 'almah_proprietario_unico_da_unidade@1'


def associar(lote, cadastro=None):
    if cadastro is not None and (cadastro.boletos or cadastro.unidades):
        raise ErroLeitura('CADASTRO_NAO_PODE_CRIAR_BOLETOS')
    ressalvas = list(lote.ressalvas)
    stats, revisao, detalhes, por_unidade = Counter(), set(), {}, {}
    lidas = set(cadastro.unidades_lidas) if cadastro is not None else set()
    for u in lote.unidades:
        p = Pessoa(id=id_estavel('responsavel_almah', u.id), unidade_id=u.id, nome='', origem=u.origem,
                   relacao_unidade='responsavel_nao_informado_na_inadimplencia')
        codigo = None
        chave = _unidade_no_cadastro(u)
        if cadastro is None or chave not in lidas:
            codigo = 'ALMAH_UNIDADE_SEM_CADASTRO'
        else:
            proprietarios = [x for x in cadastro.pessoas if x.unidade == chave and x.tipo == 'Proprietário']
            if len(proprietarios) != 1 or not proprietarios[0].nome:
                codigo = 'ALMAH_PROPRIETARIOS_MULTIPLOS' if len(proprietarios) > 1 else 'ALMAH_PROPRIETARIO_AUSENTE'
            else:
                x = proprietarios[0]
                documento = x.documento if x.documento is not None and documento_validado(x.documento) else None
                pid = id_estavel('responsavel_almah', u.id, x.nome)
                p = Pessoa(id=pid, unidade_id=u.id, nome=x.nome, origem=x.origem,
                           relacao_unidade='proprietario_unico_no_cadastro', documento=documento,
                           documento_origem=x.origem if documento else None,
                           evidencias_documentais=(EvidenciaDocumento(documento=documento, origem=x.origem,
                                                                      titular_id=pid),) if documento else (),
                           contato=Contato(telefones=x.telefones, emails=x.emails, origem=x.origem))
                stats['unidades_associadas'] += 1
                stats['documentos_validos_vinculados'] += documento is not None
        if codigo:
            revisao.add(u.id)
            # Alerta por título (não pela unidade): a associação fica retida sem alterar elegibilidade.
            ressalvas += [RessalvaLeitura(codigo=codigo, registro_id=b.id, origens=(u.origem,),
                                          valores_originais=(u.unidade_original,))
                          for b in lote.boletos if b.unidade_id == u.id]
            detalhes[u.id] = {'unidade': u.unidade_original, 'motivo': codigo}
        por_unidade[u.id] = p
    pessoas = {b.id: por_unidade[b.unidade_id] for b in lote.boletos}
    resumo = {'politica': POLITICA, 'fornecido': cadastro is not None,
              'unidades_associadas': stats['unidades_associadas'],
              'documentos_validos_vinculados': stats['documentos_validos_vinculados'],
              'unidades_em_revisao': len(revisao),
              'pessoas_no_cadastro': len(cadastro.pessoas) if cadastro is not None else 0}
    lote = lote.model_copy(update={'ressalvas': tuple(ressalvas), 'pessoas': tuple(por_unidade[u.id] for u in lote.unidades)})
    return lote, pessoas, resumo, list(detalhes.values())
