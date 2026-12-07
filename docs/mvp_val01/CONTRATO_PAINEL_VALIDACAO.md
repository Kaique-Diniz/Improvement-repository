# Contrato público da Central de Validação

## Fonte e versão

Fonte única: `conversor.application.conversion_validation.validar_conversao`, chamada já existente do serviço após o escritor XLSX. A projeção não abre Excel nem calcula elegibilidade, dinheiro, identidade ou endereços. Contrato público `painel_validacao@1`, campo de fonte `versao_validacao=validacao_conversao@1` quando compatível. Não copiar versões desconhecidas como texto livre.

Retorno da conversão: campo `validacao_conversao` na resposta POST. Consulta: `GET /api/conversoes/{id}/validacao`, somente o mesmo objeto público, sem ID de pessoa/linha/unidade. A URL usa o ID opaco da conversão já existente. Não há busca de histórico, endpoint público sem sessão, banco ou exportação da conferência privada.

| Campo | Tipo/contrato | Origem |
|---|---|---|
| versao | literal painel_validacao@1 | Projeção |
| versao_validacao | literal validacao_conversao@1 ou null no fallback incompatível | Versão conhecida da fonte |
| estado | conforme / conforme_com_ressalvas / erro_critico / sem_arquivo | Estado real da fonte compatível; incompatibilidade força recusa segura |
| indicadores | Objeto com os seis campos abaixo | Contadores do serviço, não recalculados |
| ressalvas | Lista de codigo, quantidade, mensagem | Avisos agregados por código conhecido/fallback seguro |
| erros_criticos | Lista de codigo, quantidade, mensagem | Erros agregados por código conhecido/fallback seguro |
| excel_diagnostico_disponivel | bool | Serviço deve declarar true e estado compatível ser conforme/com ressalvas |
| autoriza_cobranca | false | Invariante de escopo |
| permite_exportacao_operacional | false | Invariante de escopo |

Indicadores: boletos_analisados, boletos_elegiveis, boletos_em_revisao, linhas_divida, linhas_cadastrais, linhas_lidas_xlsx. Inteiros exatos não negativos até 10.000.000 (bool não é aceito como int); em contrato incompatível todos são null, exibidos como traço, nunca um zero verificado. A restrição é do transporte de contadores, não regra financeira. Cadastros adicionais são linhas não financeiras do modo B; linhas conferidas não incluem o cabeçalho. Boletos elegíveis são os do relatório da conferência, distintos de uma promessa de cobrança.

## Códigos e sanitização

Mensagens vêm exclusivamente dos catálogos em validation_view.py. Nunca repassar descricao livre, erro de exceção, path, planilha, nome, documento, contato, coluna/linha ou motivos_retencao por boleto. Valores financeiros e totais monetários também não fazem parte desta projeção. Campos desconhecidos de topo/indicadores são omitidos; códigos não catalogados são substituídos, sem ecoar o original.

Avisos conhecidos: BOLETOS_EM_REVISAO, CONTATOS_DOCUMENTAIS_RETIDOS e ESCOPO_NAO_COMPROVADO; desconhecido vira RESSALVA_NAO_CATALOGADA. Erros são os códigos fixos do conferidor, por exemplo CABECALHO_DIVERGENTE, CELULA_DIVERGENTE, SOMA_FINANCEIRA_DIVERGENTE, FORMULA_NO_XLSX, CONTATO_RETIDO_EXPOSTO, LINHA_EXCEDENTE e XLSX_ILEGIVEL; desconhecido vira ERRO_NAO_CATALOGADO. Não divulgar uma mensagem recebida só porque contém um código conhecido.

No máximo 30 itens por lista da fonte; contagens válidas são agregadas e ordenadas por código, sem identificador pessoal. Estado contraditório (por exemplo conforme com erros) ou formato incompleto/incompatível resulta em erro_critico / VALIDACAO_INDISPONIVEL, download false. Esse guard não reexecuta a conferência nem muda seleção; impede aprovação por um relatório que não pode ser interpretado. O catálogo não altera a semântica dos códigos existentes.

## Download e ciclo de vida

| Estado compatível | UI | HTTP Excel |
|---|---|---|
| conforme | Estado e indicadores; botão depende da disponibilidade do servidor | Permitido somente com bytes disponíveis, sessão proprietária e proteções existentes |
| conforme_com_ressalvas | Aviso e códigos/mensagens visíveis; não excluir dívida por ressalva cadastral | Mesmo critério diagnóstico atual |
| erro_critico | Motivos controlados; botão desabilitado | 409 EXCEL_BLOQUEADO_PELA_CONFERENCIA, inclusive se o botão for reabilitado no browser |
| sem_arquivo | Não há linhas para gerar; sem afirmar falha técnica | 409 SEM_LINHAS_APTAS_PARA_EXCEL_DIAGNOSTICO |

Nenhum crítico mantém bytes de Excel no cache da fachada. O backend é autoridade; verificação visual não substitui HTTP. A projeção é parte do ResultadoTemporario, sem reter relatório bruto além dos dados de sessão já existentes. Expira no TTL de até 15 minutos, é removida no descarte/encerramento e após consumo do download (preservando respostas ativas conforme contrato anterior). Consulta JSON é serializada sob lock; não retém recursos de resposta posteriores.

Autenticação, owner, host/origem, cache-control no-store e CSRF do fluxo clássico são os existentes. Consulta sem sessão: 401; outra sessão/ausente/expirado/descartado: 404. Não revelar por códigos diferentes a existência de resultado de outra sessão. GET validação não requer token CSRF de escrita, mas continua sob sessão/host/origem; o GET de Excel preserva CSRF clássico. Exportação operacional permanece 409.

## Alcance e UI

Renderização por textContent, seis indicadores e lista de pendências sem HTML dinâmico, com estado textual/aria-live além da cor. O painel é zerado com o resultado; nenhum histórico é salvo no browser. Configuração persistente de endereço não é parte da projeção e não foi modificada.

`conforme` não significa homologação da fonte ou autorização de cobrança: significa arquivo versus linhas planejadas e bloqueios que o conferidor conhece. Revisões cadastrais adicionais já exibidas pelo MVP permanecem em seu eixo próprio. O conferidor não agrega todas elas ao seu estado; não modificar esse comportamento silenciosamente nesta integração. Os quatro perfis EXP-04, Itajubá sem origem comprovada, DACL, AUD-CPF-02 e operações reais mantêm seus bloqueios.
