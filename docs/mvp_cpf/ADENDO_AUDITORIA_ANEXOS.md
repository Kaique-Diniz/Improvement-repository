# Adendo — Auditoria dos anexos recebidos e referência Itajubá — 30/11/2026

## Proveniência desta complementação

Os arquivos chegaram depois da publicação da correção `21920c625e382eba21af3acdbe509c8c93881e85`. Foram recebidos 32 anexos: oito diagnósticos, doze fontes de seis perfis e mais doze cópias dessas fontes. Há **20 conteúdos únicos e 12 repetições idênticas por SHA-256**. Todas as cópias do mesmo papel/nome têm conteúdo igual; não houve escolha silenciosa de uma versão divergente.

Foram lidos os oito diagnósticos e as oito fontes dos quatro perfis desta tarefa. Passaredo e Forest Hill foram somente inventariados por hash, sem ampliar a auditoria. Os anexos foram tratados como privados, fora do Git, com leitura em memória. Não foram gerados novos XLSX de conversão dos anexos, importação, cobrança ou persistência de seus dados no endereço local. O repositório recebe apenas estes resultados agregados e hashes, sem nomes de pessoas, documentos, telefones, e-mails, endereços ou linhas privadas.

Cada um dos quatro conjuntos examinados tem **uma unidade, uma pessoa cadastral e três lançamentos financeiros**. Os nomes cadastrais têm marcador nominal de conteúdo fictício. Portanto são amostras reduzidas; não correspondem aos conjuntos históricos de 445, 3.784 ou 850 dívidas. A comparação com aqueles totais continua não realizada e não pode ser produzida por extrapolação.

## Esclarecimento das referências A/B

Cada diagnóstico A contém uma linha financeira com CPF válido e seis campos de dívida preenchidos. Cada diagnóstico B contém uma linha exclusivamente cadastral. Os oito arquivos respeitam exatamente as 30 colunas contratuais; não têm fórmulas e não registram sua data de referência nos metadados examinados.

O usuário esclareceu que **os A pertencem a outra referência específica**, e não à execução sem elegíveis em 07/10/2026. A data numérica exata não foi fornecida, por isso não foi atribuída a esses XLSX. Não se compara A de referência desconhecida com B de outra rodada como se fossem uma única execução. A aplicação apenas em memória da régua existente às fontes recebidas resulta em zero elegíveis em 07/10/2026 nos quatro perfis; as datas próprias dos cenários conhecidos resultam em uma dívida por amostra. Isso não autentica a data dos arquivos A.

Nos dados recebidos, os nomes e identificadores de unidade dos diagnósticos são compatíveis com suas fontes. O CPF já presente em A coincide com o documento do cadastro, mas **não foi utilizado como fonte para preencher B**. Os seis campos de endereço de A e B são iguais em cada par. Não foram alterados endereços, critérios financeiros ou arquivos recebidos.

## Classificação dos documentos das amostras

A contagem é de documentos do titular por registro cadastral. Outros papéis não são promovidos a titular. As três concordâncias A1 abaixo correspondem aos três lançamentos da mesma unidade, não a três pessoas.

| Perfil | Documentos encontrados do titular | Válidos | Inválidos | Ausentes | Ilegibilidade comprovada | Conflito | Retenção nominal/papel | CPF do B recebido | Classificação |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| Santa Mônica | 1 | 1 | 0 | 0 | 0 | 0 | 0 | vazio | documento válido e concordante; perda em B compatível com defeito corrigido |
| Vero | 1 | 1 | 0 | 0 | 0 | 0 | 0 | vazio | documento válido e concordante; perda em B compatível com defeito corrigido |
| Itajubá | 1 | 1 | 0 | 0 | 0 | 0 | 0* | vazio | documento válido sob contexto declarado; origem independente não comprovada |
| Beach Parque | 1 | 1 | 0 | 0 | 0 | 0 | 0 | preenchido | documento válido, concordante e presente; tratamento B1 preservado |

*Em Itajubá não há conflito nominal demonstrado, mas há **retenção de proveniência no fluxo normal**. A leitura declarada e a associação interna diagnóstica não removem esse bloqueio.

Nos quatro cadastros, a validação fiscal encontrou um documento válido, sem ausência ou invalidade do titular na amostra. O serviço de associação existente produz três concordâncias documentais, condicionais à origem declarada em Itajubá. A projeção B corrigida encontra documento válido para essa unidade, com a mesma ressalva. Isso foi conferido apenas em memória, sem gerar uma nova planilha com dados dos anexos.

Os vazios de Santa Mônica e Vero não são explicados por documento ausente, inválido ou divergência nominal nessas amostras; são compatíveis com a perda de enriquecimento A1 na projeção B demonstrada nos testes. Para Itajubá, esse diagnóstico funcional deve ser lido separadamente do problema de proveniência. Os XLSX não contêm manifesto de geração que autentique a ligação exata a cada fonte; a compatibilidade de conteúdo não equivale a cadeia criptográfica da execução original.

**Não foi observada falha de normalização nesses quatro cadastros anexados.** Em Itajubá, a célula do documento é texto, já válido, com formato General. A correção de recuperação por máscara numérica permanece comprovada por testes sintéticos separados, não é apresentada como causa do vazio deste anexo.

## Itajubá — hash homologado, comparação e decisão

A referência existe em `src/conversor/web/perfis.json`, campo `itajuba.fontes_homologacao_sha256.cadastro`, linha 414 do catálogo atual. Foi introduzida no commit INT-02 `35f57d98fd0fca18b045b03fa4850835a92488cd` e está idêntica no BPQ-04 `770d062d29c4361d6932592883df9339bb4089bc` e na candidata atual. `docs/ITAJUBA.md`, linha 75, registra os **115 cadastros** históricos: 113 presentes no financeiro e dois adicionais. Essa documentação descreve a origem da referência de software; não substitui o arquivo histórico para uma nova autenticação independente.

SHA-256 esperado:

```text
969989cd7072baf839d95499abe0cadf1ef0cd2a5d1b2bc3c9ff471f891613fc
```

SHA-256 observado nas duas cópias recebidas:

```text
87720bcffc28c7bf9f4954124339532d490ebe8adeb7a62534572b04fe82172d
```

O arquivo recebido tem **5.060 bytes, uma aba Sheet1, oito colunas e um registro**, sem fórmulas. O título e os oito cabeçalhos correspondem ao formato do leitor. As duas cópias são idênticas entre si, mas **não são a fonte homologada**: o hash difere e há um registro, em vez dos 115 documentados. Não é uma divergência que possa ser explicada por igualdade de conteúdo; tampouco é prova de uma atualização legítima do cadastro. Trata-se de conteúdo diferente, amostral, sem proveniência independente comprovada.

O fluxo normal continua recusando o cadastro com `ITAJUBA_CADASTRO_IDENTIDADE_NAO_COMPROVADA`. Não foi trocado o hash de configuração, criada nova homologação, flexibilizado o reconhecimento ou alterado o leitor para aceitar a origem. A única leitura do XLSX fora desse fluxo foi a **análise diagnóstica isolada sob contexto declarado**, autorizada expressamente pelo usuário. Seleção manual, nome de arquivo, estrutura compatível e coincidência de unidade não provam origem.

O SHA-256 do catálogo `src/conversor/web/perfis.json` antes e depois dessa auditoria permaneceu:

```text
22dda84412f5d828de3189a3893837789e77d053f27284833811d413cf28fc95
```

Os detalhes estruturados estão em `ITAJUBA_COMPARACAO_FONTE_HOMOLOGADA.json`; inventário e hashes dos anexos em `ANEXOS_INVENTARIO_HASHES.json`.

## Integridade, resultados e pendências finais

Nenhum arquivo de produção, teste ou dependência foi alterado após os **2.969 PASS** da suíte completa e os **629 PASS** do escopo focado. Esta complementação é documental. Não há nova alegação de execução pytest ou Windows com os anexos. As amostras foram analisadas por leitores, validadores, associações e régua já existentes, sem exportação operacional ou escrita de documentos pessoais.

Continuam pendentes: prova independente da origem do cadastro Itajubá atual ou apresentação da fonte exatamente correspondente ao hash homologado; referências numéricas exatas/manifestos das gerações A/B; conjuntos históricos completos e parâmetros autenticados para comparar 445/3.784/850 dívidas; Windows nativo e DACL efetiva. O risco conhecido de filelock 3.20.0 não foi corrigido por esta auditoria. Conversões reais e demais bloqueios operacionais continuam preservados. Não houve PR ou merge na main.
