# Contrato preparado para evidências — sem promoção de MODELO

## Origem e autoridade

A única origem executável em P1-A é **MODELO**. DTOs são estruturas privadas tipadas de trabalho, não certificados nem logs nativos autenticados. A projeção pública sempre mantém `backend_real_ativado=false`, `ensaio_real_AB_executado=false`, `DACL_efetiva_homologada=false` e `P1B_autorizado=false`. APROVADO não é resultado emitido pelo modelo.

O futuro contrato NATIVO exigirá outra implementação e revisão, autenticidade/custódia, política real aprovada e correlação de contexto Windows. Não basta trocar um campo de JSON, um enum, uma variável ou uma flag. Um relatório de P0 ou mocks Linux não aprova isolamento Windows.

## Dados tipados

| Grupo | Campos privados de trabalho / projeção pública |
|---|---|
| Execução | Run hex32, papel A/B e versão DACL02_P1A@1; únicos por run/papel nesta instância, sem promessa antirreplay durável |
| Identidade | DTO DACL-01 e contexto P0, sessão, AuthenticationId, flags de privilégios, instante de modelo; não serializar SID/LUID/sessão/AuthId/token |
| Objeto | Serial de volume uint64 e File ID de 16 bytes, tamanho, links, atributos, CreationTime/LastWriteTime/ChangeTime; snapshots privados antes/depois |
| Pedido | FILE_READ_DATA=1, share=7, OPEN_EXISTING=3; ancestrais usam READ_ATTRIBUTES=0x80 separadamente |
| Abertura | Tentativa do alvo realmente executada no modelo e concessão; uma falha no ancestral não é tentativa no alvo |
| Leitura | ReadFile bem-sucedido, contagens verificadas, bytes acumulados privados, EOF, integridade; ler atributos não é ler conteúdo |
| Erros | Nome constante de API e Win32 capturado imediatamente; verificações locais e códigos não interpretáveis usam win32 nulo, sem inventar código |
| Recursos | Todos os fechamentos tentados/concluídos; falha impede declarar liberação completa |
| Tempo | Início/fim de relógio de modelo dentro da janela; não equivale a timestamp ou autenticação temporal real |
| Alcance | OBJETO ou CAMINHO_OBSERVADO do contexto P0 simulado, explicitamente rotulado; não deduzido da API como prova nativa |

Sem handle válido, snapshots nativos do alvo são ausentes, não copiados de um hash/manifesto como se tivessem sido consultados. Os booleanos públicos de identidade antes/depois significam snapshot obtido e validado naquele ponto. File ID com tamanho/volume incompatível bloqueia a correlação. Não publicar caminhos, File IDs, hashes de SID, contas, conteúdo ou descritores completos.

## Identidade suplementar futura

`InterfaceExtensaoToken` prevê coleta futura, ainda indisponível. TokenSessionId é DWORD; AuthenticationId em TOKEN_STATISTICS é LUID. O contrato de modelo utiliza dois padrões uint32, enquanto LUID.HighPart é LONG assinado na ABI; a futura conversão deverá preservar explicitamente seus 32 bits de modo reversível e versionado. Isso não é autorização para reinterpretar identificadores físicos de arquivo.

Preservar atributos de privilégios presentes e habilitados, distinguindo ENABLED_BY_DEFAULT, ENABLED, REMOVED e USED_FOR_ACCESS. Não concluir que SeChangeNotifyPrivilege está habilitado só porque está presente. Correlacionar a extensão ao mesmo token/AuthenticationId e instante da operação. Não coletar logon, senha ou executar outra identidade. P1-A não faz essas consultas reais nem acrescenta capacidades ao coletor aprovado.

## Interpretação

- Sucesso: conferir direito/objeto e conteúdo realmente lido; abertura não implica ReadFile concluído.
- B com FILE_READ_DATA concedido, identidade física e contexto coerentes no modelo: contradição da política no modelo. Falha posterior de ReadFile, inclusive 32/33/87, não apaga a abertura concedida. Divergências de integridade impedem concluir uma correlação completa; falha de fechamento bloqueia a rodada, preservando as observações de abertura e erros.
- B com CreateFileW negado por 5: somente avaliação modelada; sem contexto, inconclusivo. Erro 5 de metadata ou de READ_ATTRIBUTES ancestral não prova negação de FILE_READ_DATA no alvo nem travessia.
- Erros 2/3: ausência, não DACL; 32/33: sharing/lock, não DACL; 87: parâmetro/classe indisponível, não DACL. Nunca produzir homologação a partir de código isolado.
- REPROVADO é contradição no modelo; NAO_VALIDADO é modelo coerente sem aprovação real; BLOQUEADO é guarda/fechamento impedindo continuidade; INCONCLUSIVO é contexto/integridade/API insuficiente.

A futura prova real de negação exige A/B reais/distintos, tokens verificados, política aprovada, arquivo sintético existente, positivo A, tentativa B no direito exato, mesmo objeto, causas alternativas excluídas, bytes/sentinelas preservados e repetição coerente. Barreiras ancestrais e a DACL própria do arquivo exigem ensaios separados. Brutos, SDDL e mapeamentos reais devem ficar sob custódia privada, nunca no Git.
