# Inicialização padrão de ctypes e limite operacional ABI-02

## Referência examinada

[CPython 3.12.10, Lib/ctypes/__init__.py](https://github.com/python/cpython/blob/v3.12.10/Lib/ctypes/__init__.py#L479), 18.210 bytes, SHA-256 `e0db1242e78267cba0124ee9fe5963b72d1c8a1832bb51a88abcf012a9cbce76`. O ramo Windows inicializa pythonapi, os loaders padrão e a referência kernel32.GetLastError. LibraryLoader obtém a biblioteca por seu tipo WinDLL; a imagem pode já estar carregada. Não é correto prometer ausência global de DLLs num processo Python por não chamar explicitamente WinDLL no script.

## Distinção formal

| Categoria | ABI-02 |
|---|---|
| Importar biblioteca padrão ctypes, incluindo sua inicialização Windows | Permitido somente na nova sonda, de modo explícito/controlado, em futura execução autorizada |
| Construir classes de estruturas e tipos, sizeof/alignment/offsets e objetos escalares artificiais | Permitido |
| Consultar versão básica do processo/Windows e metadados de arquitetura necessários ao perfil | Permitido; sem token/DACL/arquivo de laboratório |
| Solicitar DLL arbitrária ou adicional manualmente, resolver API operacional | Não implementado/proibido |
| CreateFileW, ReadFile, GetTokenInformation, DACL ou acesso por conta A/B | Não implementado/proibido |
| Interpretar layout correspondente como interoperabilidade/DACL/P1-B autorizada | Sempre falso |

A medição não chama GetLastError. A referência criada pela biblioteca padrão é distinta de resolver funções de arquivo/token/DACL pelo agente. O campo de relatório que nega DLLs adicionais deliberadamente solicitadas refere-se ao código da sonda, excluindo a inicialização normal explicitamente admitida; não é inventário de módulos carregados por Python/host.

O módulo de entrada e layout não importam ctypes no topo. O controlador primeiro examina o perfil e depois solicita o único nome fixo 'ctypes'. Nenhum nome de DLL/path/conta é recebido pela CLI. Se ctypes já existir, o importador padrão o reutiliza; isso é registrado, sem descarregar/reinicializar bibliotecas. Falha de importação não é corrigida por carregamento manual ou fallback.

## Layout SDK

Mantém-se o perfil estrutural SDK documentado em P1-PR, com referência Microsoft `win32metadata` na revisão `a40ed3186943620f304649a077b78f8271034736`. Os índices oficiais e hashes são reproduzidos em FONTES_REFERENCIA.json; headers não foram instalados/executados.

- DWORD/BOOL/LONG têm quatro bytes, BOOLEAN um e WCHAR SDK dois. BOOL/LONG são assinados; DWORD é sem sinal. Ponteiros/HANDLE têm oito no perfil.
- FILE_ID_128 tem 16 bytes; FILE_ID_INFO 24/alinhamento 8; não existe padding de um FileIndex de 64 bits para fingir 128.
- FILE_BASIC_INFO tem 40/alinhamento 8; FILE_STANDARD_INFO 24/alinhamento 8, com BOOLEAN nos offsets 20/21.
- LUID tem 8/alinhamento 4; TOKEN_STATISTICS 56/alinhamento 8 e AuthenticationId no offset 8. Só a estrutura é definida, não é consultada uma identidade.

Offsets completos constam das medições e contrato de layout. A sonda não demonstra o retorno de uma API que preencha os buffers nem concede direito a leitura/metadata. A assinatura/convenção de funções Win32 continua fora do teste de execução estrutural.

## Histórico preservado

A sonda e abi.py de P1-PR continuam com a guarda original. Não foram usados como módulo de suporte da ABI-02, nem foi removida sua recusa Windows. A mudança de interpretação autorizada é restrita à capacidade nova separada. Nenhuma descoberta estrutural Linux foi aplicada como correção silenciosa a P1-A/P1-PR.
