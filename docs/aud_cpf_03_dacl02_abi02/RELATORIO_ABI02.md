# AUD-CPF-03-DACL-02/ABI-02

Data: 02/12/2026 — America/Sao_Paulo.

**ABI-02 PREPARADA — SONDA ESTRUTURAL WINDOWS AGUARDANDO VALIDAÇÃO.**

## Base e escopo

Base: `983007f3ea4197ed2c041764203ae0fe8aeb03ee`, árvore inicialmente limpa. Foram autenticados os 695 hashes/tamanhos do manifesto P1-PR, SHA-256 `5502804f547d349fecccdf1fa9f07e239ac625db396ed8f9e88cf77caf66aec9`; com o próprio manifesto, 696 arquivos preexistentes foram preservados. Nova branch/worktree: `fix/aud-cpf03-dacl02-abi02-sonda-windows`.

O escopo foi registrado antes de implementar: somente arquivos novos em `tools/aud_cpf_03_dacl02_abi02/` e `docs/aud_cpf_03_dacl02_abi02/`. Nenhum arquivo P1-A/P1-PR ou de produção foi modificado. A prova integral de preservação e o manifesto novo acompanham a entrega. Commit final e ZIP são identificados no recibo externo/entrega para evitar autorreferência.

## Revisão de inicialização e distinção de escopo

Foi reexaminada a fonte CPython 3.12.10 `Lib/ctypes/__init__.py`, SHA-256 `e0db1242e78267cba0124ee9fe5963b72d1c8a1832bb51a88abcf012a9cbce76`. O ramo Windows cria o loader padrão e inicializa a referência `GetLastError = windll.kernel32.GetLastError` na linha 479. Isso pode resolver/referenciar kernel32 já presente no processo; não significa que o nosso agente executou CreateFileW ou consultou um token. Não se afirma que o processo inteiro não carregue DLLs, nem se inventaria seu loader.

A nova autorização distingue essa inicialização normal de biblioteca padrão da criação de bindings operacionais. A ABI-02 pode solicitar **explicitamente apenas importlib.import_module('ctypes')**, após conferir o perfil, e então usar tipos/propriedades em memória. Não usa WinDLL/CDLL/LoadLibrary manualmente, não resolve nomes de APIs operacionais e não chama arquivo/token/DACL. A importação pode falhar, e nesse caso produz diagnóstico sanitizado e bloqueio.

A guarda histórica P1-PR permanece byte a byte intacta, inclusive a recusa de inicialização de ctypes em Windows novo. A nova sonda não importa os módulos P1-PR para obter tipos e não modifica seu sys ou cache de importação artificialmente. Os contextos são distintos; a presença normal de ctypes em um processo é um estado do runtime, não uma alteração da guarda anterior.

## Implementação entregue

- `layout.py`: definições independentes de FILE_ID_128, FILE_ID_INFO, FILE_BASIC_INFO, FILE_STANDARD_INFO, LUID e TOKEN_STATISTICS; larguras, alinhamentos, offsets, Unicode, ponteiros e signedness. Não importa ctypes no topo nem carrega biblioteca.
- `sonda.py`: detecta metadados básicos do processo, valida CPython 3.12, processo AMD64/little-endian e Windows workstation compatível pelo build; faz uma única solicitação de importação do módulo fixo ctypes e mede estruturas. Falhas de ambiente/importação/observação são sanitizadas. Operações reais fora do escopo são recusadas.
- `__main__.py`: CLI JSON sem paths, DLLs, token ou modo ativo. Padrão é a inspeção estrutural no perfil suportado; `--modelo-estrutural` mede o host com rótulo MODELO e retorno 2, sem validar Windows.
- `test_sonda.py`: cenários simulados de perfil errado antes da importação, falha/incompletude de importação, layouts incompatíveis, proteção contra vazamentos, fluxo positivo Windows simulado, preservação da guarda P1-PR e ausência de chamadas operacionais.

Não há chave, serviço, listener, canal entre contas, autorização automática ou persistência de laboratório. Nenhuma função de API de arquivo é necessária para preencher estruturas: trata-se de classes ctypes e objetos escalares artificiais em memória, não de FILE_ID ou TOKEN_STATISTICS consultados do sistema.

## Resultado e limites

Código 0 só é possível para correspondência estrutural no perfil observado. O relatório mantém sempre:

- interoperabilidade_API_comprovada=false
- DACL_efetiva_homologada=false
- P1B_autorizado=false
- ensaio_real_AB_executado=false

Não usar APROVADO sem qualificação. Modelo com dependências injetadas ou `--modelo-estrutural` nunca produz correspondência real na plataforma, mesmo com layouts compatíveis. Resultado estrutural divergente tem retorno 2; Linux padrão é bloqueado antes de importar ctypes. `--help` é ajuda estática do parser, não inspeção nem aprovação.

O perfil usa metadados do processo: CPython 3.12, marcador AMD64 da compilação, ponteiro de oito bytes, wchar nativo de dois bytes, little-endian, NT workstation 10.0 e build relatado >=22000. A identificação de Windows 11 pelo build é um critério de compatibilidade conservador do alvo declarado; não consulta marketing/registro/WMI nem atesta hardware. O responsável deve confirmar Windows 11 no ambiente revisado. Server, x86/ARM64 de processo e outros perfis são recusados. Não se promete proteção contra interpretador/biblioteca padrão ou código Python malicioso já adulterado no processo.

Correspondência Linux em memória não prova ABI Windows. Mesmo uma futura correspondência Windows não prova convenção de chamada em execução, marshalling, comportamento de API, metadata sob FILE_READ_DATA, token, DACL, autenticidade de eventos ou estabilidade de arquivo. Esses itens permanecem pendentes e não são executados pelo roteiro ABI-02.

## Evidências e parada

Os comandos/resultados finais estão em `RESULTADOS_TESTES.json`, com logs/JUnit sanitizados vinculados aos brutos locais. Rodadas sobrepostas não são somadas. A análise estática e a prova dos 696 arquivos preexistentes distinguem as adições da preservação dos módulos antigos. O patch de ferramentas/testes novos está incluído; a comparação base/final e o patch externo fornecem o diff integral também dos documentos.

A nova sonda não foi executada em Windows real nesta entrega. O roteiro depende de revisão e autorização separadas; nenhum comando foi enviado ao computador do usuário. Não foram alteradas contas, DACLs, privilégios, políticas, dependências, produção ou virtualização. Publicar apenas a branch isolada, sem PR/merge/rebase/main, e parar para revisão. P1-B/P2/P3, homologação DACL, integração aos escritores, AUD-CPF-02, conversões e demais bloqueios operacionais permanecem preservados.

### Resultados finais reais em Linux

| Escopo | Aprovados | Falhas | Skips | Erros | Avisos |
|---|---:|---:|---:|---:|---:|
| ABI-02 novos | 50 | 0 | 0 | 0 | 0 |
| ABI-02 + regressões P1-PR/P1-A/P0/DACL-01/NTFS/segurança | 650 | 0 | 0 | 0 | 1 |
| Suíte completa `tests/` | 3.058 | 0 | 0 | 0 | 1 |

CPython 3.12.14 / pytest 8.4.2, sem instalações. O foco contém os 50 novos e 600 regressões; não somar rodadas sobrepostas. `tests/` não coleta automaticamente os módulos de ferramentas, executados explicitamente. O aviso conhecido é a referência depreciada Starlette/anyio.abc.BlockingPortal. A rodada intermediária de 47 casos precedeu os três últimos testes; os 50 foram executados na rodada final. Logs/JUnit sanitizados e respectivos hashes brutos/publicados acompanham esta entrega. Nenhum arquivo de código foi alterado após a suíte final.

AST dos cinco novos Python e do snippet de integridade do roteiro, pip check e CLI Linux concluídos. PowerShell 5.1 e Windows nativo não foram executados nem tiveram sintaxe nativa validada. Os modelos positivos Windows são mocks explicitamente simulados, não evidência nativa. Código 0 modelado não comprova API ou DACL; todos os quatro flags de bloqueio continuam falsos.
