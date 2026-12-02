# Contrato do executor A/B — P0

## Fronteira atual

Todos os DTOs e eventos desta entrega pertencem exclusivamente a **MODELO**. Os objetos Python são entradas privadas tipadas em memória, não documentos de prova nativa. Não há importador de logs, autenticação de JSON, executor de outra conta, senha, SID textual ou acesso ao SO. `repr` dos DTOs não expõe seus campos; não os serializar com asdict. Somente a saída de lista positiva do coordenador é pública.

O único comando de demonstração é `python -B -m tools.aud_cpf_03_dacl02 --modelo-sintetico`. Não há ativação por flag, variável de ambiente ou política aprovada. O backend real é indisponível em qualquer configuração.

## Agentes e fluxo

1. Coordenador recebe `ExecucaoModelo` e um `BackendModelo` concreto novo. Valida origem MODELO, run ID de 32 hex, janela de ticks, VM e B disponíveis **somente no modelo**. Recusa reutilização de run nesta instância e de backend consumido. Persistência/frescor entre processos não é implementada.
2. Política `PROPOSTA_LEITURA@1`: A permitido/B negado, proprietário/ancestrais/demais identidades declarados. `aprovada_somente_no_modelo=true` permite testar a lógica com uma hipótese; não constitui aprovação real nem muda a matriz anterior. Sem essa hipótese, `POLITICA_NAO_APROVADA`.
3. Agente de identidade recebe o DTO `Identidade` DACL-01 e envelope `IdentidadeModelo` com papel/run, verificação de modelo, sessão uint32, AuthenticationId como dois uint32 e momento. Confere flags booleanos exatos, SID bytes 8–68, contexto padrão, ausência de thread impersonando e de privilégio especial habilitado. SID igual bloqueia mesmo com sessão/AuthId diferentes. AuthenticationId igual também é incompatível com este cenário de duas contas distintas; sessão igual não prova nem invalida sozinha o SID.
4. Laboratório é um grafo **virtual** exato: `C:/LAB_DACL02/<run>`, ancestrais desde a unidade e os dois arquivos `amostra.json`/`manifesto.json`. Todos os componentes são conferidos, sem reparse, sem extras ou alias físico de arquivo. Nenhuma dessas strings é aberta. O conteúdo aceito é um JSON artificial fixo com `documento_real=false`; a sentinela é fixa e deve permanecer igual.
5. Objeto esperado: volume uint64 positivo, File ID de 16 bytes e SHA-256 hexadecimal. A futura coleta deve escolher representação nativa explícita, por exemplo FILE_ID_INFO/FILE_ID_128. Não preencher com zeros um FileIndex de 64 bits da sonda anterior para fingir File ID 128; se outra representação for necessária, revisar/versionar o contrato antes do ensaio.
6. Agente de acesso simulado fornece exatamente quatro `ObservacaoModelo`, na ordem A1/B1/A2/B2, com recursos simulados encerrados por contexto. Eventos de outro run, papel, repetição ou tempo são recusados. Há dois controles positivos A, não só um reaproveitado para toda repetição.
7. Avaliador confere objeto antes/depois em todas as observações, incluindo volume, File ID e hash. Exige existência, operação `LER_CONTEUDO`, direito 1, share 7, disposition 3, observação executada, pins conflitantes liberados e ausência de alterações nas sentinelas. O conteúdo lido por A precisa corresponder integralmente ao conteúdo fixo.
8. B com abertura concedida contradiz a política no modelo. Negação exige erro 5, ausência de leitura/bytes, causas alternativas excluídas e origem declarada OBJETO ou ANCESTRAL. Esta origem ainda é **relato simulado**, não um diagnóstico Win32. Repetições discordantes são inconclusivas. O resultado final só é composto após sucesso no fechamento de todos os recursos.

## Campos públicos

Saída `DACL02_P0_MODELO@1`: ambiente MODELO; estado/código seguros; projeções A/B em booleanos quando completas; alcance lógico OBJETO ou CAMINHO_OBSERVADO; contadores agregados de recursos de modelo. Não publica SID/hash de SID, PID, nome, sessão, AuthenticationId, caminho, File ID, conteúdo, senha ou token bruto. Não ecoa exceções ou parâmetros desconhecidos. Flags fixos: `dacl_efetiva_homologada=false`, `politica_real_aprovada=false`, `ensaio_real_entre_contas_executado=false`, `backend_real_disponivel=false`, `P1_autorizado=false`, `politica_integrada_ao_escritor=false`.

| Estado | Significado em P0 |
|---|---|
| APROVADO | Reservado ao futuro; não pode ser produzido por P0 |
| REPROVADO | Contradição lógica observada em modelo, sem afirmar falha Windows |
| NAO_VALIDADO | Modelo coerente; nenhuma homologação real |
| BLOQUEADO | Contrato ou pré-requisito ausente, backend real solicitado ou fechamento falho |
| INCONCLUSIVO | Não é possível atribuir negação à política/objeto com a evidência modelada |

`ERROR_FILE_NOT_FOUND=2`, `ERROR_PATH_NOT_FOUND=3`, `ERROR_SHARING_VIOLATION=32`, `ERROR_LOCK_VIOLATION=33`, `ERROR_INVALID_PARAMETER=87`: não comprovam DACL. Erro 5 isolado também não comprova.

## Interfaces futuras sem capacidade ativa

`PedidoModelo` contém run, papel, repetição, operação, direito, share e disposition. O enum declara abertura existente, conteúdo, atributos, enumeração, criação, escrita, acréscimo, substituição, rename, delete, consulta de permissões e solicitação WRITE_DAC. Apenas leitura de conteúdo tem avaliação lógica implementada no coordenador atual. As demais operações exigem contrato próprio de objeto, semântica, autorização e integridade; não podem ser ativadas mudando o valor do enum.

## Contrato nativo a ser revisado em P1

Duas sessões normais já provisionadas pelo responsável pelo laboratório; cada agente consulta seu token atual sem logon/impersonação automatizada. Reutilizar o coletor aprovado e complementar os dados que ele não expõe, sem inferir enabled privileges, sessão ou AuthenticationId. Confirmar tokens no momento da tentativa e correlacionar run/frescor/código/manifesto e política deliberada.

O registro privado futuro deverá preservar TokenUser e atributos de grupos (inclusive deny-only), TokenType/TokenElevation, TokenSessionId, AuthenticationId de TOKEN_STATISTICS, condição do token de thread e LUID/atributos dos privilégios presentes. Distinguir SE_PRIVILEGE_ENABLED de presença e SE_PRIVILEGE_REMOVED, inclusive nos privilégios ordinários: a presença de SeChangeNotifyPrivilege não comprova que o bypass esteja habilitado naquele instante. O envelope deverá vincular a observação a run/nonce novo, versão do agente, instante e intervalo da operação. Estes são requisitos de coleta futura, **não campos nativos já autenticados por P0**. AuthenticationId/sessão e os mapeamentos SID não serão públicos.

Capturar erro imediatamente após a API que falha, antes de outras chamadas. Usar direito mínimo específico, distinguir OpenExisting de ReadFile e comprovar positivo A com os mesmos flags. Não substituir leitura por atributos ou GENERIC_READ. A evidência deve identificar objeto, intervalo e contexto DACL, excluir ausência/sharing/configuração e preservar bytes. A negação ancestral permite concluir somente sobre o caminho examinado. A própria DACL do objeto exige ambiente aprovado com ancestrais acessíveis.

Brutos de token/DACL e mapeamentos reais ficam sob custódia privada fora do Git, com versões, hashes, run e integridade/frescor. O transporte autenticado, antirreplay durável e correlação entre agentes não estão implementados em P0. Um relato com `ambiente=NATIVO` não é aceito para contornar essa ausência.
