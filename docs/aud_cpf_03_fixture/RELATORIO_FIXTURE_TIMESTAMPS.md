# AUD-CPF-03 — Correção pontual da preparação de fontes sintéticas

Data: 30/11/2026 — America/Sao_Paulo.

Base: `78d6863ec14eebcc92444e4dca3768f1b75808c2`. Nova branch isolada: `fix/aud-cpf03-fixture-timestamps`. Worktree: `/workspace/work/AUD-CPF-03-FIX-FIXTURE/candidata`. Os checkouts e as entregas anteriores foram preservados.

## Defeito e reprodução

`test_perfil_cadastral_nao_se_transfere_por_unidade` chamava `caso(financeiro)` e `caso(cadastral)` independentemente, inclusive quando ambos os perfis eram Itajubá. Metadados de data/hora dos membros ZIP podem mudar os bytes de um XLSX sem mudar seus conteúdos XML. A configuração sintética temporária de `homologar()` mantém um único hash por perfil/papel: ao registrar a segunda fonte, substituía o hash da primeira. O serviço usava a primeira fonte, e a barreira de proveniência corretamente a recusava porque seu hash não era mais o registrado no teste. Não se trata de defeito dessa barreira nem de justificativa para flexibilizá-la.

A regressão nova constrói duas fontes integralmente sintéticas a partir do mesmo caso, reempacotando o cadastro com timestamps ZIP de 00 e 02 segundos. Exige bytes e SHA-256 distintos, nomes de membros iguais, conteúdo descompactado idêntico em todos os membros e timestamps distintos. Não espera o relógio, não modifica globalmente openpyxl e não altera o arquivo de fixtures compartilhadas.

Uma fábrica controlada fornece essas fontes em chamadas independentes. A regressão chama a função real do teste original, com `homologar`, reconhecimento, serviço e asserção de saída preservados. Na versão anterior, a segunda chamada substitui a referência e ambas as ordens de timestamp falham com `ITAJUBA_CADASTRO_IDENTIDADE_NAO_COMPROVADA`. Essas duas falhas foram efetivamente reproduzidas em Linux antes da alteração do teste original e mantidas em ANTES.log/ANTES.xml.

## Correção limitada

Em `tests/mvp_cpf/test_revisao.py`, somente a preparação da função autorizada mudou:

```python
c = caso(financeiro)
other = c if financeiro == cadastral else caso(cadastral)
homologar(monkeypatch, [c, other])
```

O objeto é reutilizado quando os perfis são iguais; quando distintos, as duas fontes continuam independentes. O bloco condicional que exige um cadastro adicional no perfil correto e ErroLeitura no cruzamento permaneceu idêntico, conferido inclusive por AST. Nenhuma asserção anterior foi removida, relaxada ou condicionada à plataforma. A igualdade de hashes não passou a ignorar timestamps: o teste agora registra exatamente os bytes que utilizará.

`tests/mvp_cpf/test_fixture_timestamps.py` acrescenta somente as duas regressões determinísticas, nas ordens crescente e decrescente. Elas exigem que a fábrica seja chamada uma única vez no caso de perfil igual e que o teste real produza a saída B esperada. Se a preparação antiga for restaurada, a barreira real volta a recusar a fonte, sem mocks de acesso ou captura para converter a falha em aprovação.

## Escopo preservado

Todos os 190 arquivos rastreados de `src`, `tools` e `pyproject.toml` foram confrontados byte a byte com a base e estão inalterados. Os demais testes preexistentes também estão idênticos. Nenhum leitor, cadastro real, regra financeira, normalização, hash homologado persistente, política de reconhecimento, configuração de endereço ou mecanismo de segurança foi modificado.

Os hashes de fixture são temporários e revertidos por monkeypatch, como no teste original. Não são novas homologações de fontes reais. Não foram abertos documentos privados. Nenhum teste de symlink, junction, hardlink, ACL ou permissões foi alterado para obter aprovação.

## Comandos e evidências novas

Python 3.12.14/Linux, ambiente de dependências já existente; sem instalações/atualizações. Com `PYTHONDONTWRITEBYTECODE=1` e `PYTHONPATH=src:.`, a partir da worktree:

```bash
# Antes de corrigir a preparação original, com a regressão nova já presente
/workspace/work/win01a-venv/bin/python -B -m pytest tests/mvp_cpf/test_fixture_timestamps.py -q -p no:cacheprovider --tb=short --junitxml=../evidencias/ANTES.xml
# Após a correção
/workspace/work/win01a-venv/bin/python -B -m pytest tests/mvp_cpf tests/int02 -q -p no:cacheprovider --tb=short --junitxml=../evidencias/FOCADOS.xml
# Integral
/workspace/work/win01a-venv/bin/python -B -m pytest tests -q -p no:cacheprovider --tb=short --junitxml=../evidencias/SUITE_COMPLETA.xml
```

Os 273 focados passaram, incluindo quatro combinações de perfil igual, doze cruzamentos entre perfis diferentes e duas regressões de timestamp. Os testes de léxico Excel e as regressões CPF/CNPJ continuam no conjunto. O fechamento da integral é registrado em RESULTADOS.json antes da publicação. Não somar focados e integral como testes únicos. O aviso conhecido é a depreciação anyio.abc.BlockingPortal em Starlette.

O diff dos dois arquivos de teste, os logs/JUnit sanitizados, a conferência de escopo e o manifesto da nova árvore acompanham a entrega. O manifesto corrente de 78d6863 continua preservado como documento da base; o manifesto novo deve ser usado para a branch desta correção. O commit e a confirmação dos bytes públicos serão identificados no recibo externo, evitando autorreferência nos hashes.

## Limites

Nenhum teste Windows/DACL foi executado nesta rodada. A aprovação Linux não valida privilégios Windows de symlink nem a DACL efetiva; os respectivos controles permanecem NÃO_VALIDADO. A incompatibilidade do executor legado com outro HEAD não foi corrigida. As limitações da AUD-CPF-02 também não foram reabertas. Conversões operacionais continuam bloqueadas; sem PR ou merge. Encerrar após publicar a correção isolada e suas evidências, sem integração automática.

## Fechamento real e decisão

| Execução | Aprovados | Falhas | Erros | Skips |
|---|---:|---:|---:|---:|
| Regressões de timestamp antes da correção | 0 | 2 | 0 | 0 |
| Focados CPF/INT-02 depois da correção | 273 | 0 | 0 | 0 |
| Suíte Linux completa depois da correção | 3.058 | 0 | 0 | 0 |

As duas regressões novas passaram nos focados e estão incluídas na suíte integral. A quantidade integral aumentou de 3.056 para 3.058 exclusivamente por esses casos. O aviso preexistente de Starlette/AnyIO permaneceu. `git diff --check` e a conferência estrutural das asserções passaram. Nenhuma linha de produção ou teste de symlink foi alterada após os testes.

**Correção de preparação de teste apta para revisão, com validação Linux concluída.** Publicação autorizada somente na branch isolada, sem PR/merge. Resultado Windows/DACL permanece NÃO_VALIDADO e conversões operacionais BLOQUEADAS.
