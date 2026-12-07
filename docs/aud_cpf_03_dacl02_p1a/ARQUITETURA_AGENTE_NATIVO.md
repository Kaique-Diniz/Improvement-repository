# Arquitetura preparada — operacionalmente bloqueada

## Fronteiras

1. Entrada publicada: CLI sem caminhos e sem backend nativo; ou `MotorModelo` com plano e BibliotecaModelo concretos. Origem NATIVO, flag de política real, DLL externa ou biblioteca já consumida são recusadas. `executar_real()` sempre lança Bloqueio. A ativação futura exige alteração de código separada, revisada e autorizada, não flag/variável de ambiente.
2. Contexto: coordenador P0 inalterado. Reutiliza suas identidades, política, laboratório virtual e eventos A1/B1/A2/B2, preservando a diferença entre hipótese aprovada no modelo e política real. Nenhum JSON/JUnit externo é aceito como relato autenticado.
3. Identidade: tokens.atual é preservado. A extensão simulada confere sessão/AuthenticationId e flags de privilégios. Coleta real adicional não foi implementada; não se atribuem esses dados ao coletor atual.
4. ABI: bindings ctypes apontam somente a funções Python de simulação, sem WinDLL. O código de buffers/assinaturas e o fluxo são preparados para revisão futura, não mecanismo de execução nativa disponível.
5. Evidência: dados privados em DTOs sem repr; somente projeção explícita publica números, flags e códigos. Snapshots físicos e bytes não são serializados. Metadados antes/depois permanecem privados quando disponíveis; ausência de handle não é substituída por identidade presumida.

## Contratos ABI

| API | Retorno e parâmetros essenciais |
|---|---|
| CreateFileW | HANDLE; LPCWSTR, DWORD access/share, ponteiro security, DWORD disposition/flags, HANDLE template |
| ReadFile | BOOL32; HANDLE, LPVOID, DWORD count, ponteiro DWORD retornado, ponteiro OVERLAPPED nulo |
| GetFileInformationByHandleEx | BOOL32; HANDLE, enum int32, LPVOID, DWORD tamanho exato |
| CloseHandle | BOOL32; HANDLE |
| GetFileType | DWORD; HANDLE |
| GetFinalPathNameByHandleW | DWORD; HANDLE, buffer wchar, DWORD capacidade, DWORD flags |
| GetDriveTypeW | DWORD; LPCWSTR da raiz |
| GetVolumeInformationByHandleW | BOOL32; HANDLE e buffers/ponteiros de metadados explícitos |

`DWORD=c_uint32`, `BOOL=c_int32`, HANDLE/LPVOID são ponteiros. Não usar c_ulong do host Linux como DWORD. wchar é o do ctypes do host; testes Linux não validam sua largura Windows. FileBasicInfo=0, FileStandardInfo=1, FileIdInfo=18. FILE_ID_INFO contém serial uint64 e **16 bytes** de FILE_ID_128. FILE_STANDARD_INFO usa BOOLEAN de um byte para DeletePending/Directory, não BOOL de quatro bytes. TOKEN_STATISTICS contém LUIDs e LARGE_INTEGER com larguras explícitas.

A implementação não oferece GetFileInformationByHandle de 64 bits nem conversão implícita para 128. Se FileIdInfo não funcionar, parar; revisar um contrato versionado se a representação precisar mudar. Não reinterpretar bytes ou fabricar zeros.

## Fluxo de leitura modelado

- Validar contrato, identidade, política hipotética, run/role e escopo antes de qualquer API modelada.
- Fixar ancestrais por handles de atributos, com OPEN_REPARSE_POINT/BACKUP_SEMANTICS e share declarado. Conferir diretório/reparse/disco/caminho final e NTFS.
- Abrir somente o alvo esperado com FILE_READ_DATA. Não aceitar diretório, hardlink inesperado, volume/ID/tamanho divergente ou reparse.
- Snapshot ID/volume/basic/standard, leitura limitada e acumulada, EOF e SHA-256, snapshots novamente. O valor limite é pequeno e o conteúdo de modelo é fixo, não um arquivo de cliente.
- Encerrar todos os handles, inclusive em falha de abertura/leitura/metadados. Capturar erro imediatamente; não permitir CloseHandle sobrescrever a primeira falha. Preservar separadamente falhas simultâneas.

Share 7 evita usar artificialmente exclusão de compartilhamento como prova de DACL. Não é controle suficiente de concorrência: P1-B terá de demonstrar estabilidade na janela. Pins 0x3 existentes e escritores aprovados permanecem intactos. Uma futura observação nativa com outros handles/flags precisa de revisão e de testes; não modificar o writer para facilitar auditoria.

Referências normativas: documentação Microsoft de CreateFileW, ReadFile, GetFileInformationByHandleEx, FILE_ID_INFO, FILE_STANDARD_INFO, FILE_BASIC_INFO, CloseHandle e TOKEN_STATISTICS. As classes ctypes foram verificadas no host Linux; nenhum comportamento real dessas APIs foi certificado por esta entrega.
