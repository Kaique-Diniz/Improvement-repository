"""Projeção pública do relatório existente; não executa regras de conversão."""
from collections import Counter


INDICADORES = ('boletos_analisados', 'boletos_elegiveis', 'boletos_em_revisao',
               'linhas_divida', 'linhas_cadastrais', 'linhas_lidas_xlsx')
RESSALVAS = {
    'BOLETOS_EM_REVISAO': 'Há boletos retidos para revisão; eles não foram liberados automaticamente.',
    'CONTATOS_DOCUMENTAIS_RETIDOS': 'Documentos ou contatos foram retidos. Isso não exclui automaticamente dívidas elegíveis.',
    'ESCOPO_NAO_COMPROVADO': 'Há unidades sem pertencimento comprovado, mantidas fora do Excel.',
    'RESSALVA_NAO_CATALOGADA': 'Há uma ressalva de conferência que exige revisão.',
}
ERROS = {
    'METADADOS_DIVERGENTES': 'Os vínculos de rastreio diferem das linhas planejadas.',
    'BOLETOS_DIVERGENTES': 'As dívidas planejadas diferem da seleção de boletos elegíveis.',
    'UNIDADE_FORA_DO_ESCOPO': 'Há linha de unidade sem pertencimento comprovado.',
    'TIPO_LINHA_INESPERADO': 'O tipo de uma linha planejada não foi reconhecido.',
    'ARQUIVO_AUSENTE': 'O Excel planejado não está disponível para conferência.',
    'ABAS_DIVERGENTES': 'As abas do Excel diferem da estrutura esperada.',
    'QUANTIDADE_COLUNAS_INVALIDA': 'O Excel não possui exatamente 30 colunas.',
    'CABECALHO_DIVERGENTE': 'Os nomes ou a ordem das 30 colunas divergiram.',
    'LINHA_EXCEDENTE': 'Há linhas no Excel além das planejadas.',
    'COLUNAS_NA_LINHA': 'Uma linha possui quantidade incorreta de colunas.',
    'FORMULA_NO_XLSX': 'Foi encontrada uma fórmula indevida no Excel.',
    'CELULA_DIVERGENTE': 'Um valor ou tipo no Excel difere da linha planejada.',
    'FINANCEIRO_EM_CADASTRO': 'Uma linha cadastral adicional contém campos financeiros.',
    'VALOR_DIVIDA_INVALIDO': 'O valor financeiro de uma dívida no Excel é inválido.',
    'VENCIMENTO_INVALIDO': 'O vencimento no Excel não é uma data válida.',
    'CONTATO_RETIDO_EXPOSTO': 'Um documento ou contato protegido apareceu indevidamente no Excel.',
    'DOCUMENTO_SEM_TEXTO': 'Um documento não foi preservado como texto.',
    'XLSX_ILEGIVEL': 'Não foi possível conferir a estrutura do Excel.',
    'ARQUIVO_INESPERADO': 'Foi encontrado Excel sem linhas planejadas.',
    'TOTAL_LINHAS_DIVERGENTE': 'A quantidade de linhas difere do planejado.',
    'SOMA_FINANCEIRA_DIVERGENTE': 'A soma financeira do Excel difere das linhas planejadas.',
    'ERRO_NAO_CATALOGADO': 'A conferência encontrou um erro crítico que exige revisão.',
    'VALIDACAO_INDISPONIVEL': 'Não foi possível obter uma conferência compatível. O download está bloqueado.',
}


def _quantidade(n):
    return type(n) is int and 0 <= n <= 10_000_000


def projetar_validacao(relatorio, *, arquivo_disponivel):
    """Somente lista positiva: nunca copiar descrições, IDs ou valores privados."""
    out = {'versao': 'painel_validacao@1', 'versao_validacao': None,
           'estado': 'erro_critico', 'indicadores': {k: None for k in INDICADORES},
           'ressalvas': [], 'erros_criticos': [
               {'codigo': 'VALIDACAO_INDISPONIVEL', 'quantidade': 1,
                'mensagem': ERROS['VALIDACAO_INDISPONIVEL']}],
           'excel_diagnostico_disponivel': False, 'autoriza_cobranca': False,
           'permite_exportacao_operacional': False}
    if type(relatorio) is not dict or relatorio.get('versao') != 'validacao_conversao@1':
        return out
    estado = relatorio.get('estado')
    if estado not in ('conforme', 'conforme_com_ressalvas', 'erro_critico', 'sem_arquivo'):
        return out
    indicadores = relatorio.get('indicadores')
    if type(indicadores) is not dict or any(not _quantidade(indicadores.get(k)) for k in INDICADORES):
        return out
    grupos = {}
    for campo, catalogo, fallback in (('avisos', RESSALVAS, 'RESSALVA_NAO_CATALOGADA'),
                                      ('erros', ERROS, 'ERRO_NAO_CATALOGADO')):
        itens = relatorio.get(campo)
        if type(itens) is not list or len(itens) > 30:
            return out
        contagens = Counter()
        for item in itens:
            if type(item) is not dict:
                return out
            codigo = item.get('codigo')
            codigo = codigo if type(codigo) is str and codigo in catalogo else fallback
            quantidade = item.get('quantidade', 1)
            if not _quantidade(quantidade) or quantidade == 0:
                return out
            contagens[codigo] += quantidade
        grupos[campo] = [{'codigo': k, 'quantidade': v, 'mensagem': catalogo[k]}
                         for k, v in sorted(contagens.items())]
    # Inconsistência do contrato nunca vira uma aprovação pelo painel.
    if (bool(grupos['erros']) != (estado == 'erro_critico')
            or (estado == 'conforme' and grupos['avisos'])):
        return out
    out.update(versao_validacao='validacao_conversao@1', estado=estado,
               indicadores={k: indicadores[k] for k in INDICADORES},
               ressalvas=grupos['avisos'], erros_criticos=grupos['erros'],
               excel_diagnostico_disponivel=(arquivo_disponivel is True and
                   estado in ('conforme', 'conforme_com_ressalvas')))
    return out
