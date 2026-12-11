"""BRCondomínio: responsável financeiro vindo do cadastro de unidades.

A Lista de Débitos não traz o nome do devedor. Política (decisão do responsável, 11/12/2026):
na mesma unidade, a pessoa com tipo exatamente "Proprietário", quando única, fornece nome,
CPF/CNPJ, telefones e e-mails. Nenhum ou mais de um proprietário: unidade sem nome/documento,
com alerta por título; a regra geral de titular ausente retém essas dívidas para revisão. Inquilino, administrador e "Proprietário/Ocupante" nunca
substituem o proprietário. O rótulo do proprietário é o impresso pelo condomínio e vem do perfil
(padrão "Proprietário"; Juliana III imprime "Proprietário(a)"); nenhum outro tipo é equiparado.
"""
from collections import Counter

from conversor.domain.canonical import Contato, EvidenciaDocumento, Pessoa, RessalvaLeitura, documento_validado
from conversor.readers.text_support import ErroLeitura, id_estavel

POLITICA = 'brcondominio_proprietario_unico_da_unidade@1'
TIPOS_PROPRIETARIO = ('Proprietário',)


def associar(lote, cadastro=None, *, tipos_proprietario=TIPOS_PROPRIETARIO):
    if cadastro is not None and (cadastro.boletos or cadastro.unidades):
        raise ErroLeitura('CADASTRO_NAO_PODE_CRIAR_BOLETOS')
    unidades = {u.id: u for u in lote.unidades}
    ressalvas = list(lote.ressalvas)
    stats, revisao, detalhes, por_unidade = Counter(), set(), {}, {}
    lidas = set(cadastro.unidades_lidas) if cadastro is not None else set()
    for u in lote.unidades:
        p = Pessoa(id=id_estavel('responsavel_brcondominio', u.id), unidade_id=u.id, nome='', origem=u.origem,
                   relacao_unidade='responsavel_nao_informado_na_inadimplencia')
        codigo = None
        if cadastro is None or u.unidade_original not in lidas:
            codigo = 'BRC_UNIDADE_SEM_CADASTRO'
        else:
            proprietarios = [x for x in cadastro.pessoas if x.unidade == u.unidade_original and x.tipo in tipos_proprietario]
            if len(proprietarios) != 1:
                codigo = 'BRC_PROPRIETARIO_AUSENTE' if not proprietarios else 'BRC_PROPRIETARIOS_MULTIPLOS'
            else:
                x = proprietarios[0]
                documento = x.documento if x.documento is not None and documento_validado(x.documento) else None
                pid = id_estavel('responsavel_brcondominio', u.id, x.nome)
                p = Pessoa(id=pid, unidade_id=u.id, nome=x.nome,
                           origem=x.origem, relacao_unidade='proprietario_unico_no_cadastro', documento=documento,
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
    lote = lote.model_copy(update={'ressalvas': tuple(ressalvas), 'pessoas': tuple(por_unidade[u] for u in unidades)})
    return lote, pessoas, resumo, list(detalhes.values())
