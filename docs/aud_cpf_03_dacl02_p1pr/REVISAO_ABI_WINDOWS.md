# Revisão ABI — perfil WIN64_AMD64

## Referências e critérios

Foram consultados os headers do Windows SDK publicados pela Microsoft em `microsoft/win32metadata`, revisão fixa `a40ed3186943620f304649a077b78f8271034736`: WinBase.h (FILE_*_INFO/GetFileInformationByHandleEx), fileapi.h (operações de arquivo), winnt.h (TOKEN_STATISTICS/LUID/FILE_ID_128), minwinbase.h (classes de informação) e basetsd.h (tipos de ponteiro). URLs e SHA-256 em `FONTES_OFICIAIS.json`. Não se afirma que essa revisão seja o SDK instalado no Windows do usuário.

O perfil restringe processo CPython 3.12 Windows AMD64, ponteiro de oito bytes, ordem little-endian e layout padrão do SDK. x86/ARM64/outras configurações ficam pendentes, não presumidas equivalentes. A [documentação ABI x64 Microsoft](https://learn.microsoft.com/en-us/cpp/build/x64-software-conventions?view=msvc-170) sustenta larguras de escalares, ponteiros e regras de agregados. O label WINAPI é conservado nas assinaturas; no x64 usa-se a ABI unificada do alvo, não uma prova por executar cdecl no Linux.

| Tipo/estrutura | Tamanho | Alinhamento | Offsets importantes |
|---|---:|---:|---|
| DWORD / BOOL | 4 | 4 | BOOL é inteiro assinado, DWORD sem sinal |
| BOOLEAN / WCHAR SDK | 1 / 2 | 1 / 2 | WCHAR modelado por unidade UTF-16 explícita |
| HANDLE / ponteiros | 8 | 8 | Não são DWORD; 0 e INVALID_HANDLE_VALUE são inválidos |
| FILE_ID_128 | 16 | 1 | Identifier 0 |
| FILE_ID_INFO | 24 | 8 | VolumeSerialNumber 0; FileId 8 |
| FILE_BASIC_INFO | 40 | 8 | Creation 0; Access 8; Write 16; Change 24; Attributes 32 |
| FILE_STANDARD_INFO | 24 | 8 | Allocation 0; EOF 8; Links 16; DeletePending 20; Directory 21 |
| LUID | 8 | 4 | LowPart 0; HighPart 4 |
| TOKEN_STATISTICS | 56 | 8 | TokenId 0; AuthId 8; Expiration 16; Type 24; Impersonation 28; Charged 32; Available 36; Groups 40; Privileges 44; ModifiedId 48 |

Offsets completos são verificados pelo código. BOOLEAN de um byte não pode virar BOOL de quatro bytes. LUID.HighPart é LONG assinado; o contrato privado usa seus 32 bits preservados explicitamente. Não converter FileIndex de 64 bits em FILE_ID_128 por padding. Uma medição Linux compatível apenas valida o modelo estrutural naquela memória.

## Assinaturas e saídas

As oito assinaturas constam de `abi.ASSINATURAS`, com convenção declarativa WINAPI, retorno e sequência de tipos. CreateFileW retorna HANDLE; ReadFile/GetFileInformationByHandleEx/GetVolumeInformationByHandleW/CloseHandle usam BOOL; GetFileType/GetFinalPathNameByHandleW/GetDriveTypeW usam DWORD. ReadFile tem ponteiro DWORD de bytes lidos; strings de saída são PWSTR, não ponteiro ANSI/const de entrada. Nenhuma função é resolvida para endereço em DLL.

FileBasicInfo=0, FileStandardInfo=1 e FileIdInfo=18 são classes Win32, não números da enumeração NT homônima. TokenUser=1, TokenPrivileges=3, TokenStatistics=10 e TokenSessionId=12 são contratos futuros de token. Um handle opaco não é dereferenciado nem truncado para DWORD.

`SaidaModelo` valida endereço hipotético, capacidade, alinhamento, gravabilidade e preenchimento modelado, sem tocar o endereço. GetFileInformationByHandleEx **não retorna ReturnLength**: o preenchimento é conhecimento do mock, não campo nativo inventado. No futuro, conferir buffer de entrada com tamanho de estrutura e sucesso da API conforme seu contrato; token/ReadFile têm contagens próprias. Ponteiros modelados inválidos nunca são usados em ctypes.memmove.

## Sonda futura e limitação de importação

A [fonte CPython 3.12.10 de ctypes](https://github.com/python/cpython/blob/v3.12.10/Lib/ctypes/__init__.py#L479) inicializa uma referência a kernel32.GetLastError no ramo Windows. Não prometer um processo sem DLLs ao importar ctypes normalmente. A sonda detecta ausência de ctypes preexistente em Windows e retorna BLOQUEADO antes de importá-lo; `abi.py` também recusa essa inicialização. Não há autorização/flag para remover a guarda. Se o host já tiver ctypes, a sonda não cria bindings operacionais novos, só sizeof/alignment/offsets; não inventaria DLLs já presentes.

Código 0 futuro só poderá indicar correspondência estrutural no perfil observado, nunca interoperabilidade, identidade real, DACL ou ensaio A/B. Windows novo que fique bloqueado exige revisão de escopo/forma de hospedagem; não executar import ctypes como contorno automático. Nenhuma execução Windows foi feita nesta entrega.
