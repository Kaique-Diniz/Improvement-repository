# Ciclo de vida dos recursos — MVP-ROB-01

| Recurso | Aquisição | Retenção / dono | Liberação e falha |
|---|---|---|---|
| Upload multipart | parser em memória com limites existentes | requisição; sem spill deliberado para arquivo | close do formulário em finally; slot em finally interno mesmo se close falhar |
| Slot (dois) | converter/identificar, acquire não bloqueante | request antes de submit; worker depois | exatamente um release; cancelamento não libera slot de worker vivo |
| Worker | pool existente de dois threads | runtime até encerrar | shield mantém trabalho já iniciado; shutdown(wait=True), sem kill |
| EntregaPendente | POST aceito | request/worker e estado do scope | abandono impede publicação ou marca resultado próprio; início de envio do corpo torna entrega incerta, TTL conservado |
| Contexto identificado | administração local já existente | owner e TTL existentes | cancelamento certo remove só contexto da entrega; sessão/TTL removem conforme política existente |
| Raiz e conversão TemporaryDirectory | criar e registrar snapshot de diretório próprio | runtime e mapa de identidades | cleanup padrão fora de lock; nunca busca por nome/prefixo; suspeita recusa, detacha finalizer |
| Pendência de cleanup | falha na própria conversão | lista deduplicada de objetos + identidade; sem publicar resultado | lote de dois em thread separado; rotação; shutdown tenta todos uma vez; falha mantém referência |
| Resultado XLSX / detalhes / resumo | apenas depois da limpeza obrigatória | cache por owner, 900 s, oito entradas e orçamento lógico | descarte/logout/TTL marca remover; mantém ativos até zerar; expurgo de metadados sem I/O |
| Resposta de download | autorização já existente incrementa ativos | Response detém corpo próprio | finally limpa corpo e reduz ativo; consumo invalida novos acessos, sem interromper outro já autorizado |
| Resposta de prévia JSON | mesma autorização/contador | cache + Response | TTL/descarte/logout não elimina corpo em envio; finally libera e coleta |
| Configuração de endereços | mecanismo anterior intacto | política própria, distinta de resultado | não é apagada arbitrariamente por cancelamento/descarte de diagnóstico |

`limpar()` opera somente em metadados com RLock. `retomar_limpezas()` tem consumidor único não bloqueante; lê referências sob RLock e executa lstat/cleanup fora dele. O coletor a cada segundo continua expurgando sessões/TTL enquanto uma tarefa de limpeza está ocupada. Não cria outra tarefa de retry até a anterior concluir. Encerramento aguarda a tarefa existente e workers antes de tratar raiz.

O mapa não assegura prazo máximo de syscall, bloqueio entre contas/DACL, exclusão segura em memória ou atomicidade contra substituição hostil entre snapshot e remoção. Limpeza em Windows real e efeitos de arquivos abertos permanecem pendentes; as falhas PermissionError de Linux são injeções explícitas em recursos próprios. Nenhum resíduo antigo é acessado.
