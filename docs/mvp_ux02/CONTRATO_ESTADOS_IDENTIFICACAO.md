# Estados da identificação e recuperação — contrato de apresentação

A UI reutiliza as APIs existentes, sem novas rotas ou alterações de reconhecimento. Estado de apresentação não é homologação documental ou operacional. O arquivo financeiro corrente e o ticket monotônico local vinculam a resposta ao gesto do usuário; nome de arquivo, histórico, sessão anterior e primeiro candidato não comprovam identidade.

| Estado interno | Apresentação | Ação permitida e condição de saída |
|---|---|---|
| aguardando | Aguardando arquivo / contexto encerrado | Escolher arquivo ou identificar novamente; análise de arquivo bloqueada |
| analisando | Analisando documento | Aguarda resposta do ticket atual; troca de arquivo invalida ticket anterior; não permite análise/confirmação duplicada |
| identificado | Condomínio identificado para diagnóstico, com administradora/nome válidos | Análise só com arquivo corrente, contexto válido, sem conflito/operação pendente; confirmação de perfil não prova cadastro Itajubá |
| confirmacao | Confirmação humana necessária | Botões distintos, nenhum acionado automaticamente; clique/Enter explícito envia só o candidato daquele ticket/arquivo |
| nao_identificado | Documento não identificado com segurança / identidade conflitante | Sem contexto apto; nenhum botão de forçar outro leitor; escolher documento correto ou nova identificação explícita |
| erro_comunicacao | Erro de comunicação ou sessão | Orientação sanitizada; sem retries de documentos; sessão inválida exige renovação/encerramento pelo usuário |

## Versão, concorrência e foco

O ticket muda antes de aguardar a sessão/rede. Uma resposta antiga de sucesso ou erro não substitui estado/contexto atuais. A confirmação guarda ticket e referência do arquivo da solicitação; seleção nova remove as opções antigas. Configuração captura ticket/contexto e descarta retorno que não pertença mais à seleção. Botões/guards de conversão e configuração impedem cliques repetidos na página antes do primeiro await.

Apenas o retorno de identificação com contexto/perfil/nome/administradora e estrutura esperada preenche a configuração. Exibição de nomes de candidatos é uma opção compatível, separada da identidade confirmada, com aviso textual de limite. Foco vai ao status de identificação no sucesso e à opção de confirmação no pedido humano. Foco não equivale a escolha; só clique/Enter envia. Nenhuma confirmação automática nem inferência por nome de arquivo.

## Erros e ações

CONTEXTO_INDISPONIVEL e DOCUMENTO_ALTERADO_IDENTIFIQUE_NOVAMENTE invalidam contexto e bloqueiam análise. IDENTIDADE_CONFLITANTE não oferece confirmação alternativa. ITAJUBA_CADASTRO_IDENTIDADE_NAO_COMPROVADA é explicado sem liberar fonte, mudar hash ou promover escolha manual. HTTP desconhecido/rede/JSON inesperado recebem mensagem controlada, nunca mensagem livre ou stack do servidor.

CONFIGURACAO_ALTERADA_RECARREGUE não altera os campos locais nem reenvia PUT. Conflito/salvamento incerto bloqueia novo salvamento até leitura explícita; se há rascunho, o usuário decide manter ou substituir os campos pela versão atual. Substituir significa GET e exibição; gravação continua exigindo ação posterior explícita. Endereço persistente pertence ao perfil e contexto do backend, não é transferido ao selecionar outro condomínio. Os campos/contexto antigos são limpos visualmente; isso não apaga endereço salvo.

Resposta de conversão com ID e prévia incompleta pode ser consultada por GET, sem novo POST. Se o ID se perdeu com a comunicação, não há busca nova/listagem: a UI mantém resultado incerto e orienta encerrar sessão antes de reenviar. Recarregar página/abrir outra aba não tem deduplicação durável nova; não prometer idempotência global. Download com resposta perdida pode já ter consumido o resultado; consultar antes de decidir outra ação, sem retry automático.

## Revisão e validação são eixos distintos

A lista de revisão usa apenas os registros recebidos, agrupados por motivo e pesquisados por unidade. Lote de até 100 substitui o anterior. Mais de 99 motivos distintos usam grupo residual explicitamente rotulado; o motivo original permanece em cada registro. Não são novos motivos do motor.

Uma unidade original precisa corresponder a um único ID no resultado corrente para consultar os estados existentes das decisões. Se houver dívida incluída e também lançamentos bloqueados/excluídos, ambos são apresentados; não somados nem convertidos em nova elegibilidade. Unidade sem individualização inequívoca recebe indicação documental sem presumir identidade, bloco ou vínculo por nome.

A função e os quatro estados da Central MVP-VAL-01 permanecem inalterados. Mensagem adicional no quadro cadastral explica que conforme não aprova cadastro, e crítico não vira ressalva. Não existem botões de aprovação, associação pessoal, correção automática ou liberação operacional.

## Privacidade e descarte

Nomes pré-existentes ficam somente no quadro da sessão autorizada; não há serialização adicional para filtros, consultas de busca ao servidor, storage ou analytics. O filtro contém só motivo; busca contém unidade. Contexto, filtros, lista e referências locais são limpos com descarte/expiração/download; backend continua impondo owner/TTL/CSRF. Mensagens textuais e estados são acessíveis sem depender de cor. Nenhum contrato de payload foi ampliado nesta etapa.
