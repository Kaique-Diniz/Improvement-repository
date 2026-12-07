# MVP-ROB-01 — relatório técnico

Preparada em 03/12/2026. Base autenticada `2bce5d781806c7f4828d56cfabd4afca5ea0af45`, branch `feat/mvp-rob01-ciclo-efemero`. Manifesto da base SHA-256 `47c67e38ab3f416d5d633b8d85b403d38f95aa8fdfa21143f91cc1dad1cb8cf9`: 799 entradas conferidas, 800 arquivos incluindo o próprio manifesto. Worktree nova; 43 worktrees anteriores inventariadas antes da alteração e preservadas.

**MVP-ROB-01 PREPARADA — CICLO EFÊMERO FORTALECIDO; VALIDAÇÃO WINDOWS PENDENTE.** Os resultados finais e respectivas contagens/JUnit estão em RESULTADOS_TESTES.json e evidencias_linux/. Nenhum teste Windows/DACL, conversão operacional ou documento privado foi utilizado. A publicação autorizada limita-se à branch isolada. Não há PR/merge/rebase/alteração de main.

## Diagnóstico e mudanças justificadas

Antes de editar produção, seis regressões falharam na base. DIAGNOSTICO_BASE registrou cinco; DIAGNOSTICO_BASE_2 repetiu o diagnóstico com seis, incluindo a substituição do diretório e uma limpeza pendente real do próprio teste. REPRODUCOES_CANDIDATA confirmou as seis após a correção. As falhas intermediárias permanecem identificadas como diagnóstico, não como resultado final.

| Problema reproduzido na base | Alteração e efeito | Evidência principal |
|---|---|---|
| Cancelar POST após iniciar worker deixa resultado sem destinatário até TTL | EntregaPendente identifica abandono; worker termina/limpa e não publica; se já publicou antes do envio, marca descarte | test_reproductions::test_cancelar_worker_nao_retem_resultado_sem_destinatario; test_cancellation |
| Identificação usa thread padrão e devolve slot na saída do request cancelado enquanto trabalho continua | Identificação passa pelo mesmo pool de dois workers; slot pertence ao worker após submit | test_reproductions::test_cancelar_identificacao_mantem_slot_ate_fim_do_worker; test_completion |
| Retentativa de limpeza segura runtime.lock durante I/O | limpar cuida somente de metadados; retomar_limpezas executa fora do lock, um consumidor, lote dois/rotação; coletor asyncio continua ativo | test_limpeza_pendente_nao_se_executa_com_lock_de_estado; test_coletor_de_metadados_nao_bloqueia_em_IO_pendente |
| Resumo não entra no orçamento de cache | Conta representação JSON UTF-8 do resumo junto a XLSX e detalhes, sem truncar ou aumentar 32 MiB | test_orcamento_inclui_resumo_sem_truncar_payload; test_limite_exato_inclui_resumo_e_ativos_nao_sao_excluidos |
| Exceção ao fechar formulário pode impedir liberação do slot não agendado | finally aninhado garante liberação; worker agendado mantém responsabilidade exclusiva | test_falha_no_close_do_formulario_libera_slot_nao_agendado |
| Mesmo nome de diretório substituído pode levar cleanup a remover o substituto | Registra caminho/dev/inode dos TemporaryDirectory próprios, recusa alteração/reparse/symlink nos componentes antes de tentar cleanup | test_limpeza_recusa_diretorio_substituido_no_mesmo_caminho |

Somente `src/conversor/web/ephemeral.py` muda em produção. `local_context.py`, projeção VAL-01, HTML/JS/CSS UX-02, motor, leitores, regras, cadastro/CPF, endereços, XLSX, perfis e dependências continuam byte a byte iguais à base. Não há novo endpoint, persistência de resultados, fila externa, monitor ou retry na interface.

## Cancelamento, resposta e sincronização

A requisição mantém o slot até submit; a partir de submit, apenas o worker o libera, inclusive em exceção/abandono. asyncio.shield protege o worker, sem cancelamento forçado. O objeto de entrega é por requisição/owner, compartilhado sob runtime.lock nas transições de publicação/abandono. Future tem callback que recupera exceção sem registrar conteúdo; isso não altera a propagação ao await original.

Antes de tentar enviar o corpo ASGI, cancelamento comprova que aquela entrega não enviou seu ID. Descarta somente o resultado/contexto dessa entrega; não apaga configuração administrativa salva. Ao iniciar tentativa de envio do corpo, uma falha de transporte é ambígua: conserva o resultado pelo TTL original. Não infere recebimento nem promete idempotência entre abas. Download/prévia ativos conservam bytes até finally da resposta; os contadores já existentes permanecem responsáveis pela última referência.

Duas conversões, identificação+conversão, terceiro pedido recusado, logout/TTL/descarte durante respostas e encerramento com worker ativo são exercitados com Events. O teste antigo de dois downloads autorizados em paralelo continua intacto: ambos podem concluir; novos acessos depois do consumo são recusados. Não foi imposto um contrato novo de download atomicamente exclusivo.

## Limpeza e limites de segurança

Somente objetos TemporaryDirectory criados/registrados pelo runtime são retomados. Não há busca por prefixo, limpeza de execuções anteriores ou recursão própria. A remoção usa a implementação padrão CPython 3.12 após verificação de metadados. Falhas mantêm referência, retornam LIMPEZA_TEMPORARIA_PENDENTE e impedem publicação daquele resultado. Outra conversão cuja própria limpeza terminou pode concluir, sem declarar resolvida a pendência anterior.

Em suspeita de substituição ou erro de cleanup, desanexa o finalizer do próprio objeto (e da raiz em suspeita de identidade), para que GC/atexit não contorne a recusa com remoção automática. Uso explícito do detalhe privado CPython `_finalizer`: versão 3.12 exigida; validar comportamento nativo antes de homologar outra plataforma/versão. Shutdown aguarda workers, invalida sessões, tenta cada pendência uma vez e só remove a raiz após resolver filhos. Falha persistente causa RuntimeError seguro, preserva referências/raiz, não declara sucesso. Nova chamada explícita pode concluir depois que a causa desaparece; fechamento normal é idempotente e reinício normal usa área nova.

A guarda é snapshot de caminho/dev/inode, não pin por handle nem autenticação física Windows. Recusa links/reparse observáveis em componentes; a remoção interna padrão não deve seguir links. A corrida hostil entre lstat e cleanup não foi homologada; não se promete isolamento de outros escritores da mesma conta nem DACL. Um syscall de remoção que não retorna ainda pode atrasar seu thread/shutdown; o lote limita tentativas e o lock de estado permanece disponível, sem timeout nativo ou thread morto à força. Encerramento abrupto/SIGKILL não oferece recuperação automática de resíduos.

## Compatibilidade e asserções históricas

Em tests/web/test_ephemeral.py, apenas duas funções mudam: a regressão de limpeza chama explicitamente retomar_limpezas antes da coleta de metadados; a de cancelamento passa a exigir ausência de cache órfão depois de aguardar término sincronizado do worker. Esta última substitui a expectativa histórica de retenção por uma exigência mais forte. Permanecem asserts de arquivos removidos/slots/TTL. Nenhum gabarito financeiro foi alterado; nenhum teste anterior foi removido/skipado para obter aprovação.

Orçamento mantém 32 MiB, oito resultados, 10 MiB por XLSX e TTL de 900 s. A inclusão do resumo pode recusar antes uma carga que anteriormente ultrapassava o orçamento lógico sem ser contada, com o mesmo HTTP 503/código já existente. Não se trata de teto RSS. Ativos marcados para descarte continuam contabilizados até liberar a última resposta. Detalhes e resumos não são truncados.

## Validação e parada

A comparação independente de 12 cenários sintéticos A/B (seis perfis) executou a base e candidata em processos com PYTHONPATH distintos. Hash das células completas/cabeçalho e resumos/cadastro/revisões iguais; endereço fictício configurado em todos, 30 colunas e bloqueios operacionais preservados. Não é reconciliação de arquivos privados históricos, não requer igualdade de timestamps ZIP.

Reutilizados sem editar os harnesses Chromium UX-02 (40 casos) e VAL-01 (3 cenários, desktop/mobile), com HTTP local e fixtures/interceptações declaradas. São regressões Linux, não ensaios Windows. Referências de cache liberadas por weakref após descarte, TTL, logout e shutdown; isso não prova zeragem física da RAM. Medições e limitações em ANALISE_MEMORIA_LIMITES.md.

O manifesto novo cobre a árvore completa da candidata, exceto ele próprio; seu hash é autenticado na entrega/recibo externo. O diff completo é o compare GitHub da base ao commit final e o patch externo entregue. Logs/JUnit sanitizados preservam resultados, eliminando caminhos/hostname locais. Brutos e snapshot dos checkouts ficam fora do Git. Conferir roteiro Windows, manifesto, estado limpo e limites antes de qualquer validação futura. Encerrar após publicação, sem iniciar outra fase.
