# Contrato da projeção FUN-01

## Dados existentes usados, sem ampliar HTTP

| Campo | Uso | Limite |
|---|---|---|
| detalhes.decisoes[].id | Identidade do lançamento, deduplicação e navegação | ID ausente não gera vínculo; ID repetido conflitante é segregado e anunciado |
| unidade_id | Única chave de agrupamento financeiro | IDs distintos permanecem distintos, mesmo com rótulos iguais |
| bloco / unidade | Original do lançamento | Apenas apresentação e busca, nunca união de IDs |
| codificacao_template.unidades[id].bloco_original / unidade_original | Conferir originais do grupo | Divergências/ausências impedem afirmar um original inequívoco; ID e limitação permanecem visíveis |
| situacao | Contagem da decisão efetiva | elegivel→incluidos, nao_elegivel→excluidos, revisao→retidos; desconhecido→não classificado com aviso |
| situacao_financeira | Régua informada pelo motor | Não substitui decisão efetiva; apresentada literalmente no lançamento |
| valor / vencimento | Valor e data originais | Sem soma, juros, recálculo ou ordenação financeira nova |
| motivo_selecao / motivos / pendencias_documentais / alertas_cadastrais | Códigos e explicações recebidas | Não criar motivos nem promover documentos/contatos |
| contato.documento == revisao | Pendência documental explícita do lançamento | Não equivale a retenção financeira; vínculo já é d.unidade_id |
| current.revisao_cadastral_<perfil> | Ocorrências cadastrais atuais | Só ligar por ID explícito ou original literal único dentro deste resultado |
| previa_template.linhas[].tipo / boleto_id / unidade_id | Navegar para uma única linha comprovada | Exige tipo divida, IDs exatos e cardinalidade um; nenhuma ligação por ordem/valor/texto |
| validacao_conversao | Central existente, apenas contextualização | Não participa de classificação de unidade; conforme não libera cadastro/operação |

## Identidade, cardinalidade e ambiguidades

Map é indexado por unidade_id, sem transformação de bloco/unidade, CPF, nome ou similaridade. As unidades da codificação e decisões compõem o inventário; unidades sem decisões ficam com zero e não contam cadastro como dívida. Os originais existentes para um mesmo ID só são apresentados como inequívocos quando há um único par literal coerente. Valores em branco/ausentes não são preenchidos por aproximação. O usuário pode consultar o ID interno no detalhe.

Repetições com o mesmo ID de lançamento e conteúdo JSON semanticamente idêntico (incluindo ordem irrelevante de propriedades) são contadas uma vez, com aviso de duplicação. Diferença de conteúdo ou unidade no mesmo ID exclui as ocorrências conflitantes da projeção agregada e anuncia a limitação, preservando a tabela original para inspeção. Não escolher uma versão vencedora. Registros sem IDs suficientes são anunciados e não agrupados por texto. Isso é apresentação conservadora de contrato inconsistente, não alteração do resultado/seleção do motor.

Revisão cadastral: se houver unidade_id explícito, usa somente esse ID e não tenta outro vínculo caso seja desconhecido. Sem ID, exige igualdade literal de unidade original, e também bloco quando o registro o fornecer, com exatamente um ID candidato no inventário atual. Sem remover zeros/espaços, normalizar letras, concatenar códigos ou herdar origem de outra sessão. Se dois IDs compartilham a referência ou o formato cadastral usa outra codificação, a ocorrência fica sem ligação e é anunciada globalmente. A igualdade literal única prova somente a correspondência estrutural dentro desse resultado; não comprova titularidade, validade de documento ou proveniência. Alertas diretamente contidos na decisão são ligados pelo ID já existente. Nenhum CPF/nome é usado como chave.

## Contagens e eixos

Analisados é número de IDs de lançamento aceitos na projeção. Incluídos/excluídos/retidos refletem exclusivamente situacao; desconhecidos são exibidos como limitação e não forçados a uma categoria. Em contrato válido, a soma desses três é igual aos analisados; com estado desconhecido, a diferença fica explicitamente em não classificados. Quantidades nunca usam valores da planilha, cotas, subtotal, documentos ou número de linhas cadastrais.

Situação mista significa duas ou mais contagens positivas entre incluídos, excluídos e retidos. As tags coexistem; não há uma categoria exclusiva que esconda os estados. Pendência cadastral/documental é eixo independente, podendo existir com uma única situação financeira incluída. Sem pendência ligada não equivale a ausência comprovada de pendências.

A contagem de incluídos refere-se ao plano do motor: o XLSX pode estar ausente ou bloqueado por erro crítico. A Central conserva toda responsabilidade sobre a conferência do arquivo/download. Modo A/B não muda essa definição. Não há monetário agregado; formatador usa os decimais textuais originais, sem Number/parseFloat/soma ou arredondamento novo.

## UI, memória e navegação

Projeção única após receber detalhes; filtros e busca derivam visualizações locais sem alterar decisões. Até 100 unidades no DOM, com páginas substituídas; até 100 lançamentos no detalhe. Busca apenas sobre bloco/unidade originais em minúsculas para localizar, nunca para vincular. Trocar filtro/página limpa seleção. Ligações exatas de prévia exibem só uma linha no painel anterior; Mostrar prévia geral restaura as 50 iniciais, sem expandir milhares de linhas para encontrar um índice.

Detalhes do boleto reutiliza showBill e a rastreabilidade existente. Não há endpoint, download, CSV ou consulta de documento adicional. Event handlers de cada página pertencem a nós removidos; arrays/Maps/seleção/foco de prévia são liberados no ciclo de limpeza da nova seção. Controles Host/Origin/CSRF/sessão e descarte de respostas ativas continuam exclusivamente no backend intacto. Não inferir entrega a partir de falha de rede. Nada é gravado em armazenamento persistente de navegador ou cliente.

A operação de projeção não autentica que os dados financeiros são verdadeiros, não revalida CPF, não altera documentos retidos, não homologa DACL e não autoriza cobrança. Windows continua pendente. Desempenho verificado com 3.500 unidades na projeção e 2.501 na navegação Chromium; nenhuma alegação de consumo máximo global de RAM.
