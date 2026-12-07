# Índice da entrega ABI-02

Parecer: **ABI-02 PREPARADA — SONDA ESTRUTURAL WINDOWS AGUARDANDO VALIDAÇÃO.**

- RELATORIO_ABI02.md: escopo, implementação, resultados Linux e preservação.
- REVISAO_CTYPES_E_LIMITES.md: inicialização CPython e distinção de bindings operacionais.
- CONTRATO_SONDA.md: interfaces, perfil, códigos e flags obrigatoriamente falsos.
- ROTEIRO_WINDOWS_ESTRUTURAL.md: procedimento futuro, sem execução nesta entrega.
- RESULTADOS_TESTES.json e MATRIZ_TESTES_ABI02.csv: 50 novos, 650 focados, 3.058 suite; rodadas sobrepostas.
- FONTES_REFERENCIA.json: referências públicas CPython/SDK, hashes e proveniência.
- REGISTRO_PENDENCIAS.json: limites nativos e bloqueios operacionais.
- DIFF_FERRAMENTAS_E_TESTES.patch: adições integrais dos cinco arquivos Python. O diff Git base/final e o patch externo contêm também todos os documentos/evidências.
- evidencias/: logs/JUnit Linux sanitizados, custódia das cópias, medições/CLI do host, AST/pip check e igualdade dos 696 arquivos da base.
- MANIFESTO_SHA256_ABI02.json: tamanho e SHA-256 de cada arquivo da candidata, exceto ele próprio para evitar autorreferência; o hash do próprio manifesto é fornecido externamente na entrega/recibo.
- tools/aud_cpf_03_dacl02_abi02/: implementação isolada e testes sintéticos novos; nenhum módulo anterior alterado.

Publicação somente da branch isolada autorizada, sem PR/merge/main. O commit final e os hashes do ZIP/manifesto são autenticados no recibo externo e na entrega da conversa. Nenhum Windows, PowerShell ou ensaio A/B foi executado. Os quatro indicadores API/DACL/P1-B/ensaio real permanecem falsos. Parar para revisão antes de qualquer execução nativa.
