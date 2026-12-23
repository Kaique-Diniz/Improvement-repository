# Revisão cadastral CPF/CNPJ — 30/11/2026

## Resultado e limites de proveniência

Dois defeitos foram demonstrados e corrigidos com dados sintéticos: perda da associação cadastral já aprovada na projeção B de Santa Mônica, Vero e Itajubá; perda de zeros iniciais comprovados por máscara explícita de célula numérica no cadastro Itajubá. Nenhuma regra financeira ou de identidade foi flexibilizada. A candidata é entregue para revisão técnica, sem autorização operacional.

**Atualização após recebimento dos anexos:** os oito diagnósticos e as fontes foram analisados privadamente depois da publicação inicial do código. A classificação das amostras recebidas, os hashes e a comparação Itajubá estão em ADENDO_AUDITORIA_ANEXOS.md (`docs/mvp_cpf/ADENDO_AUDITORIA_ANEXOS.md`, removido; ver histórico do Git). Foram recebidas amostras de uma unidade/três lançamentos por perfil, não os conjuntos históricos completos. Os A pertencem a outra referência específica, conforme esclarecimento do usuário. A origem do cadastro Itajubá atual permanece não comprovada e bloqueada. Não se atribuem contagens históricas reais a essas amostras; os critérios de reconciliação histórica integral continuam pendentes.

A informação do usuário de que em 07/10/2026 não havia dívidas elegíveis, o modo B continha uma linha e 30 colunas e os endereços estavam corretos foi preservada como relato. As reproduções abaixo usam documentos inteiramente fictícios. Não são reprodução documental das oito execuções reais.

## Base exata e isolamento

A base funcional é o conjunto autenticado de 474 arquivos da MVP-F1 acrescida da correção pontual de asserção Windows do lock, preservando EXP-04/R1-FIX e BPQ-02/03/04. Sua origem Git é `770d062d29c4361d6932592883df9339bb4089bc`, mas o HEAD sozinho não identifica esses acréscimos históricos. O manifesto de 474 hashes consta das evidências externas e sua impressão está em `MVP_REVISAO_CPF_PROVENIENCIA.json`.

Foi criada exclusivamente a worktree `/workspace/work/MVP-REVISAO-CPF-CADASTRAL/candidata`, branch `fix/mvp-revisao-cpf-cadastral`. O primeiro commit, `9462866a6c492c1ae5b7e5685d68a294405dd13f`, materializa byte a byte a base composta já existente; não é uma nova correção de ACL, endereço ou Windows. O commit seguinte contém somente esta revisão e seus documentos/evidências. O diff desse segundo commit é a referência pontual de auditoria. A main, a branch BPQ-04, as cópias MVP-F1, a correção do lock e os pacotes anteriores foram preservados. Nenhum merge foi realizado.

## Diagnóstico anterior à correção

O fluxo examinado foi: reconhecimento documental → leitores OMA/Vero/Itajubá/Beach → normalização existente → associação A1 por titular/unidade/condomínio → resolução documental → projeção A/B → XLSX.

Os leitores cadastrais das três primeiras famílias já extraíam e validavam o CPF sintético. A associação A1 também o aprovava para os lançamentos. `service.analisar` aplicava `pessoas_passaredo[boleto.id]` à linha financeira, mas montava a linha cadastral B a partir da pessoa estrutural original, sem esse enriquecimento. Beach já possuía sua resolução B1 própria, que foi preservada.

O diagnóstico abaixo usa uma unidade, um documento válido do titular e três lançamentos por perfil. Quantidades de documentos são por titular; contadores de associação dos relatórios A1 são por lançamento e não devem ser somados como pessoas.

| Perfil sintético | Documentos do titular encontrados | Válidos lidos | Inválidos | Ausentes | Retidos por associação | CPF em B antes/depois, em 07/10/2026 |
|---|---:|---:|---:|---:|---:|---|
| Santa Mônica | 1 | 1 | 0 | 0 | 0 | vazio → preenchido |
| Vero | 1 | 1 | 0 | 0 | 0 | vazio → preenchido |
| Itajubá | 1 | 1 | 0 | 0 | 0 | vazio → preenchido |
| Beach Parque | 1 | 1 | 0 | 0 | 0 | preenchido → preenchido |

Nos quatro cenários, 07/10/2026 produziu zero dívidas, nenhum arquivo A e uma linha cadastral B. Não foi alterada a elegibilidade para fabricar dívida. As referências próprias das fixtures são Santa Mônica 13/10, Vero 06/11, Itajubá 20/10 e Beach 16/10 de 2026. Nessas referências, os cenários de limite conservam uma dívida elegível e uma linha adicional B.

A segunda reprodução utiliza uma célula numérica D3 de Itajubá cujo valor perde os zeros de apresentação, mas cujo formato explícito contém onze posições de CPF. O normalizador anterior recebia apenas `cell.value` e descartava o formato. A mesma célula sem máscara suficiente permanece corretamente retida; não há preenchimento por hipótese.

A matriz contém 84 observações sintéticas antes/depois: válido, inválido, ausente, divergência nominal, multiplicidade e o caso de máscara Itajubá, em A/B e nas duas referências pertinentes. Há ainda quatro linhas separadas explicitando a indisponibilidade das fontes reais. Valores financeiros, quantidades de dívidas/cadastros e linhas não mudaram em nenhuma das 84 comparações. Para A sem arquivo, colunas observadas são `NAO_APLICAVEL_SEM_XLSX`, não uma alegação de XLSX produzido.

## Correções mínimas e barreiras mantidas

- `application/cadastral_rows.py::associacao_cadastral_b`: reutiliza somente associações A1 dos lançamentos fora da seleção que justificam a linha B. Exige todos os lançamentos presentes e concordantes; mesma administradora/condomínio, unidade, nome integral normalizado, papel cadastral autorizado, documento válido, ausência de conflito, evidências do mesmo titular e contatos equivalentes ao cadastro. Não escolhe o primeiro CPF disponível. O primeiro registro só é utilizado depois de demonstrada a equivalência integral. O retorno de auditoria contém códigos seguros, sem CPF, nome ou contato.
- `web/service.py::analisar`: usa essa projeção apenas em OMA, Lello Vero e BN Planner. O endereço explícito continua prioritário nos seis campos, com complemento individual preservado. Os critérios existentes para criar ou bloquear uma linha B permanecem intactos. A nova chave `associacoes_cadastrais_modo_b` informa as decisões seguras no resultado técnico. Nenhum cadastro novo, dívida ou linha duplicada é criado por esse helper.
- `readers/passaredo_cadastro.py::normalizar_documento`: reutiliza os validadores existentes e acrescenta argumento opcional de formato Excel. Somente células efetivamente numéricas, inteiras, não negativas e dentro da largura declarada podem recuperar zeros por uma máscara exata da lista fechada. Suporta onze/quatorze zeros e máscaras literais equivalentes explicitamente listadas. Texto curto, `General`, frações, booleanos, não finitos, comprimentos indevidos e dígitos verificadores inválidos não são promovidos. As larguras aceitas, no máximo quatorze dígitos, ficam abaixo do limite de inteiros exatos de IEEE-754. Nenhuma operação financeira utiliza esse caminho.
- `readers/itajuba_cadastro.py::LeitorCadastroItajuba.ler`: passa o formato da própria célula D e registra ressalva informativa `ITAJUBA_DOCUMENTO_RECUPERADO_MASCARA_EXCEL`, com valor original, máscara e origem. A evidência bruta permanece no contexto diagnóstico existente; não é impressa em logs nem adicionada ao armazenamento de endereços.

Não foram modificados validadores de domínio, leitores financeiros, réguas, seleção A/B, mecanismo de endereço persistente, limites de upload, descarte, isolamento de sessões, locking ou controles Windows. O CPF/CNPJ continua sendo texto na coluna contratual, com validação fiscal inalterada.

## Retenções legítimas e estados de diagnóstico

Documento válido e titular/unidade/papel comprovados podem ser aproveitados. Documento válido com nome divergente, multiplicidade sem individualização, conflito entre fontes ou pertencente a pagador/locatário continua retido. Documento inválido permanece vazio com ressalva; ausente permanece vazio sem fabricação de evidência. Ilegibilidade de fonte real não foi quantificada sem os originais. Não há busca de documento em template financeiro, associação aproximada nem transferência entre unidades/condomínios.

A regra individual Beach Parque dos casos equivalentes a B02108/Santos e Silva e A00007 foi mantida byte a byte e coberta pela suíte existente. Nomes com E não passaram a autorizar associação por si mesmos. Fora das exceções documentais já aprovadas, uma declaração textual ambígua continua exigindo revisão. Não foi criada política automática de individualidade para os outros perfis.

## Testes e comandos reais

Linux, Python 3.12.14 e dependências já instaladas do projeto. Nenhuma instalação foi realizada. Não houve execução Windows real, DACL, WMI ou operação sobre a custódia. Os autotestes e matrizes utilizaram fontes desenhadas do zero, hashes de fixtures temporariamente vinculados somente nos testes e diretórios sintéticos descartáveis.

| Rodada | Executados | PASS | FAIL | ERROR | SKIP | Segundos |
|---|---:|---:|---:|---:|---:|---:|
| ANTES_CORRECAO | 57 | 49 | 8 | 0 | 0 | 5.67 |
| FOCADOS_FINAL | 629 | 629 | 0 | 0 | 0 | 63.77 |
| SUITE_COMPLETA_FINAL | 2969 | 2969 | 0 | 0 | 0 | 205.56 |

A rodada anterior à correção continha 57 testes e oito falhas esperadas de regressão: seis casos de perda em B nos três perfis e duas máscaras Excel. O complemento final tem 76 testes novos. Uma execução intermediária teve dois casos de fixture incorreta: CPF com máscara havia sido rotulado CNPJ por uma fábrica de teste que escolhia o rótulo pelo comprimento bruto. Foi corrigida somente a construção dessa fixture nova; o caso contraditório recebeu teste negativo próprio e continua retido.

A primeira execução completa passou 2.969 casos. Depois foi reforçado o teste de endereço para exercitar também B sem nenhuma dívida em 07/10; por isso os 629 focados e a suíte integral foram executados novamente com os arquivos finais. Nenhum código ou teste mudou depois dessa execução final. Não houve skips ou deseleções na suíte integral. O aviso é a depreciação conhecida de `anyio.abc.BlockingPortal` em Starlette. Não somar rodadas sobrepostas como uma aprovação única.

```bash
PY=/workspace/work/win01a-venv/bin/python
$PY -B -m pytest tests/mvp_cpf tests/int02 tests/beach_parque tests/oma tests/vero tests/itajuba tests/mvp_f1 -q -p no:cacheprovider --tb=short --junitxml=../evidencias/FOCADOS_FINAL.xml
$PY -B -m pytest tests -q -p no:cacheprovider --tb=short --junitxml=../evidencias/SUITE_COMPLETA_FINAL.xml
PYTHONPATH=src:. $PY -B ../gerar_matriz_sintetica.py ../evidencias/MATRIZ_DEPOIS_FINAL.json
```

A matriz anterior final foi obtida com a mesma sonda apontando via PYTHONPATH para a cópia autenticada MVP-F1 anterior. Assim a comparação usa versões diferentes conhecidas e entradas/referências iguais. O script de auditoria e os JSON agregados ficam nas evidências externas; o CSV consolidado acompanha a branch. As cópias públicas dos logs/JUnit substituem documentos numéricos sintéticos completos por rótulos estáveis e removem espaços finais de linha. Os hashes dos originais e das cópias e as quantidades de redações constam da proveniência; os originais permanecem fora do Git.

Coberturas adicionais: CPF com/sem máscara e zero inicial; CPF/CNPJ válidos, inválidos e ausentes; células numéricas e máscaras explícitas; CPF de pagador não atribuído ao titular; divergência nominal; multiplicidade; cruzamento entre os quatro perfis; consistência de todos os lançamentos; endereços recuperados e mantidos após alternância de CPF válido/inválido, com e sem dívida; concorrência e versionamento de endereço; seis perfis anteriores e bloqueios EXP-04.

## Referências financeiras reais não reexecutadas

| Condomínio | Referência indicada | Dívidas históricas informadas | Valor original informado | Situação desta auditoria |
|---|---|---:|---:|---|
| Santa Mônica | 13/10/2026 | não informado nesta instrução | não informado | fontes/parametrização não conferidos |
| Vero | 06/11/2026 | 445 | R$ 161.001,95 | informado pelo usuário; não reexecutado |
| Itajubá | 20/10/2026 | 3.784 | R$ 1.044.815,15 | informado pelo usuário; não reexecutado |
| Beach Parque | 16/10/2026 | 850 | R$ 603.477,71 | informado pelo usuário; não reexecutado |

Beach B histórico: 1.009 linhas, 850 financeiras e 159 cadastrais, conforme referência fornecida. Esses totais não foram exigidos para 07/10 ou substituídos por fixtures; falta confirmar o conjunto original e os parâmetros antes de qualquer comparação privada. Nenhuma homologação financeira real foi declarada a partir dos testes sintéticos.

## Pendências e decisão de entrega

Apta para revisão do código, evidência sintética e classificação agregada das amostras recebidas, nos limites do adendo. A leitura dos oito diagnósticos e das fontes amostrais está concluída; permanecem pendentes a proveniência independente de Itajubá, os manifestos/referências exatas das gerações e a conferência dos conjuntos históricos completos em referências idênticas. Windows nativo e DACL efetiva permanecem NÃO_VALIDADO. A dependência filelock 3.20.0 mantém a vulnerabilidade TOCTOU já relatada, sem atualização nesta tarefa; o plano de atualização separado continua pendente. Não houve regressão demonstrada nos testes existentes, o que não equivale a homologação de segurança.

Os quatro perfis EXP-04 continuam com conversões reais bloqueadas; nenhum bloqueio operacional foi removido. Não foram persistidos documentos de clientes ou incluídos dados pessoais reais na branch. A preparação WIN19/DEV-2 e as candidatas auditadas permanecem preservadas. Não foi aberto PR nem realizado merge na main. O trabalho encerra nesta etapa para auditoria independente, sem iniciar outra etapa.
