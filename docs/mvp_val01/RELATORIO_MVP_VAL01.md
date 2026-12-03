# MVP-VAL-01 — Central de Validação efêmera

Data: 03/12/2026 — America/Sao_Paulo.

## Resultado e base

Central integrada ao visual clássico do MVP local, utilizando a única conferência pós-escrita já produzida pelo serviço. Não foi criado motor financeiro nem segunda validação de XLSX. A preparação destina-se à revisão técnica e à futura validação Windows do usuário; não é homologação de produção ou financeira histórica.

Base `3fc769e9c664752888cea72f75be32a724091bb9`, branch nova `feat/mvp-val01-painel-validacao-efemero`, worktree isolada. Antes de implementar, HEAD e árvore limpa conferidos; manifesto P1-B0 SHA-256 `9168d7b1ef53b0f0867394aa967865c9b0548bbf215db1cf6ae473fe8fcf5257` autenticado, com 731 tamanhos/hashes conferidos e 732 arquivos na árvore. O manifesto anterior representa a base antes da alteração; para a nova candidata usar o manifesto MVP-VAL-01, que inclui os quatro arquivos modificados e todas as adições.

## O que mudou e por quê

- `src/conversor/web/validation_view.py`: projeção por lista positiva do relatório `validacao_conversao@1` já produzido. Expõe apenas contrato versionado, estado, seis contadores, códigos/quantidades e mensagens de catálogo. Descrições livres, linhas/células, identificadores de unidade/boleto, valores, nomes, contatos, documentos, caminhos e exceções não são copiados. Contrato incompatível bloqueia sem fabricar indicadores verificados.
- `src/conversor/web/ephemeral.py`: inclui a projeção em `POST /api/conversoes` e `/api/exemplo`; oferece consulta autenticada `GET /api/conversoes/{id}/validacao`. Mantém a projeção no resumo temporário, com o mesmo proprietário/TTL/descarte. Só mantém bytes XLSX quando o serviço disponibiliza e a projeção é compatível; o GET Excel recusa erro crítico com HTTP 409. A recusa existe no servidor, independentemente do botão.
- `classico.html`, `classico.js`, `classico.css`: seção Central de validação antes do resumo existente, quatro estados em português, seis indicadores, códigos acompanhados de mensagens controladas, aviso de alcance diagnóstico. Usa textContent e não cria histórico no browser. Ao descartar/expirar/baixar, os campos do painel são limpos. Cores são acompanhadas de texto, status aria-live e grid adaptável.
- `tests/mvp_val01/`: regressões de contrato, corrupção pós-escrita, bloqueio HTTP, isolamento, expiração, determinismo e seis perfis A/B. Harness de Chromium e fábrica de servidor exclusivamente sintéticos em diretório de testes; nenhuma rota operacional de corrupção ou flag de negócio foi adicionada.

O serviço `analisar()` continua chamando `validar_conversao()` uma única vez, depois do escritor. Conversão/seleção, escrita XLSX, parsers, reconhecimento, CPF/CNPJ, retenções, unidades e endereços não foram alterados. Os módulos DACL-01/P0/P1-A/P1-PR/ABI-02/P1-B0 também permanecem idênticos. A prova byte a byte e os hashes da fonte congelada estão nas evidências.

## Comportamento visível e bloqueios

Conforme permite download diagnóstico se o serviço o permitir; conforme com ressalvas mantém esse critério e avisa sobre revisão; erro crítico mostra o motivo controlado e bloqueia HTTP; sem arquivo informa que não há linhas, sem transformar esse estado em falha técnica. Projeção ausente/incompatível gera erro crítico seguro com indicadores nulos (traço na UI), não aprovação por ausência de evidência.

A consulta da validação exige a sessão proprietária, mesmo host/origem e proteção existente do MVP. Outra sessão recebe 404; sem autenticação, 401; resultado expirado/descartado, 404. GET validação tem cache-control no-store. O download clássico mantém CSRF e uso único; ao finalizar a resposta, a validação desaparece com o resultado. Encerramento remove os resultados/contextos; endereços persistentes existentes seguem sua política própria, sem migração ou novo armazenamento.

Conforme significa correspondência do XLSX às linhas planejadas e controles conhecidos. Não é prova de fidelidade integral à fonte, titularidade, cobrança ou segurança DACL. Os flags autoriza_cobranca e permite_exportacao_operacional seguem falsos e a rota operacional continua HTTP 409. Os quatro perfis EXP-04 não foram desbloqueados. AUD-CPF-02 e P1-B/P2/P3 continuam bloqueados.

## Limitações preexistentes observadas, sem correção fora do escopo

1. O conferidor não agrega toda a revisão cadastral ao estado XLSX. Seus avisos de contato protegido dependem do contexto de retenção recebido; retenções cadastrais específicas também aparecem no resumo/quadro cadastral já existente. Um Excel correto pode ser `conforme` com associações pessoais retidas em outro eixo. O teste `test_retencao_cadastral_nao_exclui_financeiro_e_estado_reflete_motor` preserva essa distinção, sem inventar novos avisos nem remover retenções para obter aprovação.
2. Passaredo e Forest Hill conservam CPF vazio nas linhas cadastrais adicionais B da fixture; a dívida mantém seu documento comprovado. Foi respeitado o contrato existente, sem promover documento financeiro à linha adicional.
3. A igualdade determinística foi conferida em estados/contadores e valores das células, não em bytes ZIP/XLSX cujos timestamps podem variar. Não houve alteração do escritor para impor bytes iguais.
4. Risco herdado filelock 3.20.0, requisitos Windows/symlink e DACL continuam pendentes em suas frentes; nenhuma dependência ou controle foi atualizado.

## Evidências, testes e ponto de parada

Resultados finais, comandos e distinção de rodadas em RESULTADOS_TESTES.json. JUnit/logs públicos são cópias sanitizadas ligadas aos brutos externos ao Git. Os testes são inteiramente sintéticos; nenhum documento privado desta conversa foi acessado para MVP-VAL-01. Rodadas se sobrepõem e não devem ser somadas.

Chromium já instalado foi usado sem instalação: três cenários de servidor sintético (normal, revisão inserida apenas na entrada do conferidor e cabeçalho adulterado só pelo teste), cobrindo quatro estados com o caso sem linhas. Conferidos desktop 1440 px, mobile 390 px sem overflow, descarte, expiração do timer, escape de HTML, bloqueio HTTP mesmo após habilitar o botão manualmente, zero erros de página e ausência de localStorage/sessionStorage. O cenário de ressalva artificial é ensaio de integração/UI, não evidência de uma dívida real retida. Capturas públicas mostram apenas demonstração fictícia.

As primeiras rodadas de desenvolvimento registram ajustes na montagem multipart dos testes, expectativas conservadoras B e espera de elemento oculto no harness. Foram corrigidos os testes novos/harness, preservando os testes e gabaritos anteriores. Contagens e limites estão registradas; não apresentar essas falhas intermediárias como Windows ou falhas financeiras corrigidas.

Nenhuma validação Windows nativa foi executada nesta tarefa. O roteiro usa uma sessão normal, sem administrador, ACL, segunda conta ou alteração de ExecutionPolicy. Publicar só a branch nova e seu ZIP verificável, sem PR/merge/rebase/main, e encerrar para revisão. Não iniciar DACL ou conversões operacionais.

## Resultados finais reais

| Rodada Linux/Python 3.12.14 | Aprovados | Falhas | Skips | Erros | Avisos |
|---|---:|---:|---:|---:|---:|
| Novos MVP-VAL-01 | 80 | 0 | 0 | 0 | 1 |
| Seis condomínios | 649 | 0 | 0 | 0 | 1 |
| Central + conferidor + web + endereços + segurança afetada | 496 | 0 | 0 | 0 | 1 |
| Suíte completa tests/ | 3.138 | 0 | 0 | 0 | 1 |

O aviso conhecido é Starlette/anyio.abc.BlockingPortal. Não somar rodadas sobrepostas. Chromium 155.0.8059.79: três cenários aprovados, quatro estados cobertos, zero erros de página, desktop/mobile, bloqueio HTTP crítico confirmado 409. Nenhum browser/dependência foi instalado. AST Python, node --check e pip check concluídos. Roteiro Windows teve apenas sintaxe dos snippets Python conferida; PowerShell/Windows não executados ou aprovados nativamente. Fonte de produção/testes permaneceu idêntica ao snapshot congelado antes das rodadas finais.

Parecer: **MVP-VAL-01 PREPARADA — CENTRAL EFÊMERA IMPLEMENTADA; VALIDAÇÃO WINDOWS LOCAL PENDENTE.**
