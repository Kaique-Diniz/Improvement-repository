"""Cadastro "relatorio-unidades" (divisões nomeadas) para a associação OMA A1.

O relatório de unidades não imprime condomínio: só é aceito para o perfil OMA que declara
``cadastro_divisoes`` e quando a estrutura confere com a inadimplência — divisões exatamente as do mapa
(texto exato -> bloco do financeiro, confirmado pelo responsável) e toda unidade devedora dos blocos exigidos
presente no cadastro. Unidades são comparadas pelo número sem zeros à esquerda ("104" = "000104"); textos
originais ficam na auditoria.

Para cada unidade devedora, só os cadastrados com o mesmo nome do devedor (assinatura normalizada) formam a
pessoa entregue à política A1 (contatos unidos, documentos como evidências). Sem nome igual, a pessoa leva os
nomes da unidade, sem documento nem contato, e a A1 registra a divergência sem alterar elegibilidade.
"""
from collections import defaultdict
import json

from conversor.domain.canonical import (Contato, EvidenciaDocumento, LoteCanonico, Pessoa, RessalvaLeitura, Unidade,
                                        documento_validado)
from conversor.domain.recognition import normalizar_assinatura
from conversor.readers.text_support import ErroLeitura, id_estavel


def _numero(unidade):
    return (unidade.lstrip('0') or '0') if unidade.isdigit() else unidade


def adaptar_cadastro_divisoes(lote, cadastro, config):
    mapa = config['mapa']
    dispensados = set(config.get('blocos_dispensados', ()))
    if cadastro.boletos:
        raise ErroLeitura('CADASTRO_NAO_PODE_CRIAR_BOLETOS')
    if {u.bloco_original for u in cadastro.unidades} != set(mapa):
        raise ErroLeitura('OMA_CADASTRO_DIVISOES_INCOMPATIVEIS')
    unidades_cad = {u.id: u for u in cadastro.unidades}
    por_chave = defaultdict(list)
    for p in cadastro.pessoas:
        u = unidades_cad[p.unidade_id]
        por_chave[(mapa[u.bloco_original], _numero(u.unidade_original))].append((p, u))
    if any(u.bloco_original not in dispensados and (u.bloco_original, _numero(u.unidade_original)) not in por_chave
           for u in lote.unidades):
        raise ErroLeitura('OMA_CADASTRO_SEM_UNIDADE_DEVEDORA')
    devedores = {p.unidade_id: p for p in lote.pessoas}
    unidades, pessoas, notas = [], [], []
    for u in lote.unidades:
        candidatos = por_chave.get((u.bloco_original, _numero(u.unidade_original)))
        if not candidatos:
            continue
        nome = devedores[u.id].nome
        iguais = [(p, cu) for p, cu in candidatos if normalizar_assinatura(p.nome) == normalizar_assinatura(nome)]
        base = iguais or candidatos
        origem = base[0][0].origem
        unidades.append(Unidade(id=u.id, condominio_id=u.condominio_id, administradora_id=u.administradora_id,
                                bloco_original=u.bloco_original, unidade_original=u.unidade_original,
                                chave_normalizada=u.chave_normalizada, normalizador_versao='oma_cadastro_divisoes@1',
                                origem=origem))
        notas.append(RessalvaLeitura(codigo='OMA_CADASTRO_DIVISAO_ASSOCIADA', gravidade='informativo', registro_id=u.id,
            origens=tuple(p.origem for p, _ in candidatos), valores_originais=(json.dumps(
                {'divisoes': sorted({cu.bloco_original for _, cu in candidatos}),
                 'unidades': sorted({cu.unidade_original for _, cu in candidatos}),
                 'cadastrados': len(candidatos), 'mesmo_nome_do_devedor': len(iguais)}, ensure_ascii=False),)))
        if iguais:
            documentos = {}
            for p, _ in iguais:
                if p.documento is not None and documento_validado(p.documento):
                    documentos.setdefault(documento_validado(p.documento), (p.documento, p.documento_origem or p.origem))
            telefones = tuple(dict.fromkeys(t for p, _ in iguais for t in p.contato.telefones))
            emails = tuple(dict.fromkeys(e for p, _ in iguais for e in p.contato.emails))
            pid = id_estavel('pessoa_oma_divisoes', u.id, normalizar_assinatura(nome))
            pessoas.append(Pessoa(id=pid, unidade_id=u.id,
                nome=iguais[0][0].nome, relacao_unidade='cadastrado_com_o_nome_do_devedor', origem=origem,
                documento=next(iter(documentos.values()))[0] if len(documentos) == 1 else None,
                documento_origem=next(iter(documentos.values()))[1] if len(documentos) == 1 else None,
                evidencias_documentais=tuple(EvidenciaDocumento(documento=d, origem=o, titular_id=pid) for d, o in documentos.values()),
                contato=Contato(telefones=telefones[:5], emails=emails[:3], origem=origem)))
            if len(telefones) > 5 or len(emails) > 3:
                notas.append(RessalvaLeitura(codigo='OMA_CADASTRO_CONTATOS_EXCEDENTES_PRESERVADOS', gravidade='informativo',
                    registro_id=u.id, origens=(origem,),
                    valores_originais=tuple(t.ddd + t.numero for t in telefones[5:]) + emails[3:]))
        else:
            # Ninguém com o nome do devedor: a A1 registra a divergência; nada é transferido.
            pessoas.append(Pessoa(id=id_estavel('pessoa_oma_divisoes', u.id, 'sem_nome_igual'), unidade_id=u.id,
                nome=' / '.join(dict.fromkeys(p.nome for p, _ in candidatos)), relacao_unidade='cadastrados_da_unidade',
                origem=origem))
    return LoteCanonico(unidades=tuple(unidades), pessoas=tuple(pessoas), boletos=(), ressalvas=tuple(notas))
