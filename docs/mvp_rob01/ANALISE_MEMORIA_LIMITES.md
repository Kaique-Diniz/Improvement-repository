# Memória e limites — medições sintéticas Linux

## Alocações e cópias

Upload e parser mantêm bytes em memória; extração/leitura do serviço cria estruturas canônicas e bibliotecas PDF/XLSX, e a conversão grava intermediários em diretório próprio. XLSX passa de arquivo a bytes (até 10 MiB). Em modo sem login há canonico.json carregado, payload de detalhes, texto JSON transitório e bytes JSON. Resumo mantém dicionários/listas de revisão; a serialização para medir UTF-8 é temporária. Retorno HTTP acrescenta outro objeto de serialização/corpo. Response/cliente/requisição de teste podem prolongar referências mesmo após remover cache. Dois workers e respostas ativas podem coexistir.

Orçamento lógico anterior somava XLSX+detalhes; agora soma também tamanho serializado UTF-8 do resumo. MAX_CACHE=33.554.432 bytes, oito resultados e TTL=900 s permanecem. Essa aproximação conservadora conta representações lógicas, podendo contar dados compartilhados mais de uma vez; não mede overhead de dict/list/strings, alocações nativas, uploads/threads, HTTP em trânsito ou RSS. Detalhes já limitados não eliminam a lacuna de resumo. Não foi adicionado novo limite arbitrário nem houve truncamento.

## Método reproduzível

`python -B -m tests.mvp_rob01.measure_memory --saida <arquivo-novo-absoluto-fora-Git>` usa tracemalloc, weakref e gc da biblioteca padrão e o TestClient instalado. Não importa módulo de monitoramento, não instala dependências e não altera limites. Quatro casos demo pequenos exercitam descarte/TTL/logout/shutdown. Os outros dois inserem, somente no mock do serviço do ensaio, um campo ASCII repetido no resumo; ele aparece também na prévia. Essa inserção não representa fluxo de dados privados, nem capacidade de converter uma planilha real com esse volume. Resultados completos em evidencias_linux/MEDICAO_MEMORIA.json.

| Cenário | Cache lógico (bytes) | HTTP | Pico tracemalloc (bytes) | Após fechamento de contexto (bytes) |
|---|---:|---:|---:|---:|
| Demo, descarte | 29.588 | 200 | 2.225.391 | 1.257.230 |
| Demo, expiração | 29.588 | 200 | 1.323.220 | 197.103 |
| Demo, logout | 29.588 | 200 | 1.321.952 | 201.727 |
| Demo, encerramento | 29.588 | 200 | 1.308.995 | 191.667 |
| ASCII injetado, próximo ao limite | 33.453.038 (99,70%) | 200 | 71.789.637 | 192.545 |
| ASCII injetado, acima do limite | não publicado | 503 | 72.066.883 | 190.308 |

O primeiro cenário inclui inicializações Python preguiçosas; não comparar seus bytes residuais como vazamento por conversão. No caso próximo ao limite, corpo HTTP tinha 16.713.157 bytes e cache XLSX=5.541, detalhes=16.734.404, resumo=16.713.093. O pico Python excedeu duas vezes o cache lógico, reforçando que não há teto de RAM global. Recusa também ocorre após alocações transitórias: ela impede retenção/publicação, não toda alocação antes da decisão.

Em todos os casos, cache vazio e weakref do ResultadoTemporario liberada após ação final/remoção de referências do cliente de teste. Permaneceram alocações do interpretador/bibliotecas; gc/weakref não comprovam apagamento de bytes físicos, RSS devolvido ao SO ou ausência de referências fora do cenário medido. Sem perfil de alocações nativas/Windows nesta etapa.

Uma tentativa intermediária usou resumo grande demais sem considerar sua cópia na prévia: encontrou recusa e falhou a expectativa do harness, sem alterar produção. O harness foi ajustado para medir ambas as representações; esse erro de medição está separado dos testes finais. Chamadas iniciais com destino lexical contendo `candidata/..` foram recusadas como saída inadequada; repetidas com caminhos absolutos externos, sem mudar guardas.

## Pendências

Validação Windows com handles abertos, reparse e encerramento local segue pendente. Não há garantia contra pressão global de RAM, syscall travado, processo abruptamente encerrado ou processo hostil da mesma conta. DACL efetiva e conversões operacionais continuam bloqueadas. Uma política global de memória/isolamento exigiria etapa específica, sem elevar limites para disfarçar falhas.
