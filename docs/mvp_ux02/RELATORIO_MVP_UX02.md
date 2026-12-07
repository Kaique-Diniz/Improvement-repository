# MVP-UX-02 — identificação e revisão cadastral

Data: 03/12/2026 — America/Sao_Paulo.

## Escopo e base

Base exata `1520e794ff9de4c364eb95d619f95bfa1986ccd2`, branch-base `feat/mvp-val01-painel-validacao-efemero`; nova branch/worktree `feat/mvp-ux02-identificacao-revisao-cadastral`. HEAD e árvore limpa conferidos antes da implementação. Manifesto MVP-VAL-01 autenticado por SHA-256 `a13f44f5e9c7960d93ef997f2a20b4914cc306318b4aaa6e304eacc1b55a43d7`, com 770 tamanhos/hashes conferidos e 771 arquivos na base. Instrução do usuário identificada por hash no registro de pendências.

**Somente três arquivos existentes de produto foram modificados:** classico.js, classico.html e classico.css. Novos testes ficam em tests/mvp_ux02/; documentos/evidências neste diretório. Não houve novo endpoint nem mudança em local_context.py, ephemeral.py, validation_view.py, serviço, regras, leitores, associação cadastral, modo B, escritor, endereços persistentes, dependências ou DACL. Os 768 arquivos preexistentes restantes são comparados byte a byte com a base; 42 checkouts anteriores são preservados.

## Implementação funcional

Identificação: seis estados explícitos, indicador de carregamento e foco acessível; opção de identificar novamente somente por ação do usuário. Nome/administradora aparecem na configuração identificada só após retorno válido. Compatibilidade exige confirmação humana, com opções separadas sem escolha automática. Focar um botão não o aciona. Ticket de versão, arquivo corrente e contexto invalidam respostas e confirmações obsoletas. O nome do arquivo nunca decide a identidade. Análise fica bloqueada enquanto houver identificação/confirmacão pendente, contexto inválido, conflito ou operação em andamento.

O bloqueio contra cliques repetidos ocorre antes do primeiro await. Configuração usa contexto e versão capturados; resposta atrasada de outra seleção é descartada. Troca do arquivo financeiro limpa a confirmação e solicita uma única exclusão do resultado anterior, se houver, sem reenviar documentos. Falha dessa exclusão é informada e preserva o prazo de expiração, sem alterar a identidade nova.

Revisão cadastral: usa exclusivamente revisao_cadastral_<perfil> do resultado existente. Mostra total de ocorrências, contagens por motivo, filtro, busca somente por unidade, intervalo exibido/total e navegação anterior/próximas 100. Trocar página substitui o DOM, não acumula milhares de linhas. Até 99 motivos explícitos e um grupo residual Outros motivos (agrupados), para até 100 contadores e 101 opções incluindo Todos. O motivo original continua visível em cada ocorrência. Ocorrência não é sinônimo de dívida; não somar lançamentos para inventar contagem financeira.

Tags financeiras são observações do estado já emitido pelo motor, por unidade original com correspondência única no resultado atual. Podem coexistir dívida incluída e lançamentos bloqueados/excluídos na mesma unidade. O texto diz isso explicitamente e não atribui dívida ao responsável da ocorrência por semelhança nominal. Se o payload não individualizar unidade/torre inequivocamente, mostra revisão documental sem inferir situação financeira. Nenhuma pessoa é associada, nenhum CPF/contato é liberado e não há botão de aprovação/correção.

A Central de Validação mantém significado, versão e bloqueios. Sua função renderValidation permaneceu byte a byte igual à base; os módulos Python também. A mensagem de independência fica no painel cadastral: Excel conforme pode coexistir com retenção de documentos/contatos, e crítico continua bloqueado. Contadores financeiros/avisos não são recalculados na UI.

## Recuperação sem sobrescrita ou repetição silenciosa

- Contexto indisponível/arquivo alterado/conflito de identidade: contexto limpo, análise bloqueada, orientação para identificar novamente, sem reenvio automático.
- Revisão de configuração conflitante: servidor não é sobrescrito e campos locais permanecem. Recarregar com alterações pede escolha explícita entre manter edições ou substituir campos pela configuração atual; essa leitura não grava nada. Erro de rede no salvamento também exige conferir a configuração antes de novo envio.
- Prévia perdida após POST com ID conhecido: botão Consultar resultado existente usa somente GET da validação/detalhes. Se 404, informa consumo/expiração/descarte, sem novo POST.
- Resposta perdida sem ID: não afirma que a conversão falhou; bloqueia duplicação e orienta encerrar a sessão antes de recomeçar. Sem endpoint de listagem ou histórico novo, o cliente não pode descobrir um ID que nunca recebeu.
- Download interrompido: não o repete automaticamente; oferece consulta do resultado. Se o servidor já consumiu os bytes, preserva essa limitação sem afirmar que o usuário recebeu o arquivo.
- Mensagens HTTP vêm de catálogo controlado; corpo livre, stack e exceções de transporte não são exibidos. Nenhum texto de busca ou nome é enviado a analytics/logs/storage.

## Privacidade, acessibilidade e ciclo

Os nomes já existentes na revisão permanecem só na visualização da sessão autorizada, sem novos campos no payload. Busca indexa unidade; não copia CPF, contatos, endereço pessoal ou nome para índices/filtros. Usa textContent, Maps para agrupamentos, autocomplete off na busca, aria-live/role=status e foco após identificação/confirmacão/paginação. Desktop e mobile de 390 px mantêm rolagem de tabela interna sem overflow global.

Descarte, expiração e download limpam ocorrências, filtros e contexto visual. Endereços salvos no backend não são apagados por limpar a interface. Não há banco, histórico browser ou nova persistência. API continua autoridade para sessão, owner, TTL, CSRF e downloads. Todos os testes usam fontes fictícias; anexos privados anteriores da conversa não foram usados.

## Limitações e diferenças registradas

As classificações por unidade são apresentação, não decisão nova: se faltam IDs inequívocos no array de revisão (por exemplo unidade igual em torres distintas), não se infere vínculo. Gatilhos de revisão cadastral não modificam os quatro estados do conferidor. Os controles de requisição são por página; não implementam idempotência global entre abas/reloads. No caso de POST sem resposta/ID, encerrar a sessão é a recuperação segura indicada, sem promessa de recuperar um arquivo cujo ID se perdeu.

O primeiro harness Chromium encerrou por timeout durante desenvolvimento, sem relatório completo que isole a causa; não é uma rodada aprovada. A custódia de sessões do harness foi ajustada: cada caso sintético encerra a própria sessão e preserva resultados parciais, respeitando os limites existentes do backend. Nenhum limite do produto foi aumentado para obter aprovação. Os resultados finais e as rodadas intermediárias são identificados separadamente.

## Entrega e parada

Ver RESULTADOS_TESTES.json, as duas matrizes, evidências/JUnit sanitizados, fonte congelada e prova de preservação. O diff integral base/final e o ZIP/manifesto são vinculados na entrega externa para evitar autorreferência. Rodadas se sobrepõem; não somar aprovações. O roteiro Windows é posterior, para uma sessão normal e worktree isolada; não foi executado aqui. Nenhuma dependência/browser foi instalado.

Publicação somente da nova branch, sem PR, merge, rebase ou mudança de main. DACL/P1-B/P2/P3, AUD-CPF-02 e conversões operacionais continuam bloqueados. Itajubá sem origem cadastral comprovada segue recusado, sem hash novo ou exceção por escolha manual. Encerrar para revisão técnica e validação Windows, sem avançar automaticamente.

## Resultados finais reais Linux

| Rodada | Aprovados | Falhas | Skips | Erros | Avisos |
|---|---:|---:|---:|---:|---:|
| Novos contratos/API UX-02 | 18 | 0 | 0 | 0 | 1 |
| UX-02 + MVP-VAL-01 + web/endereço/segurança | 514 | 0 | 0 | 0 | 1 |
| Seis condomínios | 649 | 0 | 0 | 0 | 1 |
| Suíte completa tests/ | 3.156 | 0 | 0 | 0 | 1 |

CPython 3.12.14 / pytest 8.4.2. Aviso conhecido Starlette/anyio.abc.BlockingPortal. Não somar rodadas sobrepostas. Chromium 155.0.8059.79 / Playwright já instalados: 40 cenários UX-02 passaram, incluindo respostas obsoletas, confirmação humana, rede, conflito, muitas revisões, HTML, ciclo, foco e mobile; os três cenários MVP-VAL-01, cobrindo quatro estados, também passaram sem alteração de seus testes. AST, node --check e pip check concluídos, sem instalações. Fonte congelada permaneceu igual após as rodadas finais. PowerShell e Windows não executados.

**MVP-UX-02 PREPARADA — IDENTIFICAÇÃO E REVISÃO CADASTRAL APRIMORADAS; VALIDAÇÃO WINDOWS PENDENTE.**
