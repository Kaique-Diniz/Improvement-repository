"""Projeção B dos três perfis: reutiliza associação A1, sem decidir elegibilidade."""
from conversor.domain.documents import resolver_documento
from conversor.domain.oma import unidades_equivalentes
from conversor.domain.recognition import normalizar_assinatura

PAPEIS = {
    ('oma', 'condominio_parque_santa_monica'): 'titular_cadastrado_bbz',
    ('lello_2', 'condominio_vero_encanto'): 'condomino_cadastrado',
    ('bn_planner', 'condominio_itajuba'): 'proprietario_cadastrado',
}


def associacao_cadastral_b(lote, unidade, pessoa_base, decisoes, pessoas_a1, cadastro, *, papel_perfil=None):
    """Exige concordância de TODOS os lançamentos fora da seleção e do cadastro.

    Não escolhe documento pela ordem, não usa template e não revê retenções A1.
    O diagnóstico retornado contém códigos, nunca nome, documento ou contato.
    """
    audit = {'unidade_id': unidade.id, 'comprovada': False}

    def recusar(codigo):
        return None, dict(audit, estado=codigo)

    # papel_perfil: papel declarado pelo perfil (subcondomínios do layout OMA lidos com o mesmo cadastro).
    papel = PAPEIS.get((unidade.administradora_id, unidade.condominio_id)) or papel_perfil
    ids = [d['id'] for d in decisoes if d['unidade_id'] == unidade.id
        and d['situacao_financeira'] == 'excluido']
    if not papel or cadastro is None or not ids or len(ids) != len(set(ids)):
        return recusar('B_ASSOCIACAO_INSUFICIENTE')
    cu = [u for u in cadastro.unidades if u.id == unidade.id]
    if len(cu) != 1 or (cu[0].administradora_id, cu[0].condominio_id) != (
            unidade.administradora_id, unidade.condominio_id):
        return recusar('B_UNIDADE_DIVERGENTE')
    if unidade.administradora_id == 'oma' or papel_perfil:
        mesma_unidade = unidades_equivalentes(unidade, cu[0])
    else:
        mesma_unidade = (unidade.bloco_original, unidade.unidade_original) == (
            cu[0].bloco_original, cu[0].unidade_original)
    if not mesma_unidade or not pessoa_base or pessoa_base.unidade_id != unidade.id:
        return recusar('B_UNIDADE_DIVERGENTE')
    nome = normalizar_assinatura(pessoa_base.nome)
    donos = [p for p in cadastro.pessoas if p.unidade_id == unidade.id
        and normalizar_assinatura(p.nome) == nome and p.relacao_unidade == papel]
    if len(donos) != 1:
        return recusar('B_TITULAR_NAO_INDIVIDUALIZADO')
    dono = donos[0]
    original = resolver_documento(dono)
    if original.bloqueante or not original.valor:
        return recusar('B_DOCUMENTO_AUSENTE_INVALIDO_OU_CONFLITANTE')
    boletos = {b.id: b for b in lote.boletos if b.unidade_id == unidade.id}
    associados = []
    fontes = {(e.documento, e.origem) for e in original.evidencias}
    for id_ in ids:
        p = pessoas_a1.get(id_)
        if p is None or id_ not in boletos or p.unidade_id != unidade.id or normalizar_assinatura(p.nome) != nome:
            return recusar('B_ASSOCIACAO_A1_NAO_COMPROVADA')
        doc = resolver_documento(p)
        if (doc.bloqueante or not doc.valor or doc.valor != original.valor or not doc.evidencias
                or p.contato != dono.contato or any(e.titular_id != p.id or
                    (e.documento, e.origem) not in fontes for e in doc.evidencias)):
            return recusar('B_ASSOCIACAO_A1_NAO_COMPROVADA')
        associados.append(p)
    # Só depois da equivalência integral; não é escolha pelo primeiro documento.
    return associados[0], dict(audit, comprovada=True, estado='B_ASSOCIACAO_A1_REAPROVEITADA')
