# AUD-CPF-03-FIX-NTFS — Inventário nativo somente leitura

Data: 01/12/2026 — America/Sao_Paulo.

**Parecer: CORREÇÃO PREPARADA — VALIDAÇÃO NATIVA WINDOWS PENDENTE.** A implementação e os testes Linux foram concluídos. O executor disponível é Linux; a nova sonda não foi executada em Windows real. DACL efetiva, acesso entre contas e conversões operacionais continuam bloqueados/não validados.

## 1. Base e isolamento

Base obrigatória `fddf262ad2836f8338f5a448fe584345844d5a29`, branch de referência `fix/aud-cpf03-fixture-timestamps`. Foram conferidos HEAD, árvore limpa, 533 tamanhos/hashes do manifesto publicado e 534 arquivos na árvore, incluindo o próprio manifesto. SHA-256 do manifesto da base: `545f27891c179ca4e42c967846ece5649e54a5ea2df079880e350e3a5b234fcf`.

Foi criada uma worktree própria, na nova branch `fix/aud-cpf03-ntfs-nativo`. Main, branch de referência, candidatas e relatórios anteriores foram preservados. O novo manifesto da candidata identifica a árvore entregue; os manifestos históricos continuam intactos e não foram reinterpretados como se cobrissem os arquivos novos. O commit completo e o recibo de publicação serão informados na entrega, sem autorreferência nos hashes.

## 2. Causa original e proveniência Windows

A implementação anterior de `tools/exp04_win/ntfs.py` dependia de `powershell.exe -NoProfile -NonInteractive -File inventario_ntfs.ps1`, com decodificação UTF-8 estrita de stdout/stderr e timeout do processo. O usuário relatou PowerShell 5.1, política efetiva Restricted, script NotSigned, ausência de Zone.Identifier, retorno 1/stdout vazio e UnauthorizedAccess por política. O stderr também não era compatível com a decodificação estrita. Não se interpretou esse bloqueio como falha comprovada de DACL.

A instrução forneceu ainda: Windows/Python 3.12.10; suíte completa 3.037 aprovações, 18 skips, três deseleções e zero falhas; grupo nativo inicial 81 aprovações, cinco skips e duas falhas. Share3 passou isoladamente após usar diretório exclusivo; a falha anterior era colisão com evidência existente. Hardlink foi relatado como aprovado. Symlinks permanecem não validados por WinError 1314.

O inventário manual fornecido pelo usuário indicou NTFS, herança habilitada no arquivo/pasta, três regras, zero regras amplas e zero não resolvidas. Os três indicadores de homologação ficaram falsos. **Esses resultados são fornecidos pelo usuário, não execuções do Codex nem aprovação da implementação nova.** O registro sanitizado e o hash da instrução estão em `EVIDENCIAS_WINDOWS_FORNECIDAS_USUARIO.json`.

## 3. Alterações delimitadas

| Arquivo | Alteração |
|---|---|
| `tools/exp04_win/ntfs.py` | Substitui o processo PowerShell pela coleta nativa; preserva assinatura e validação dos onze campos/tipos do DTO |
| `tools/exp04_win/ntfs_native.py` | Novo coletor Win32 de consulta, com leitura limitada e falha fechada |
| `tools/exp04_win/test_compatibilidade.py` | Mantém 14 casos e suas proteções; três testes do transporte antigo passam a injetar a coleta nativa |
| `tools/exp04_win/test_ntfs_native.py` | 107 casos de modelo, caminho, contrato, estruturas, recursos e falhas |
| `docs/aud_cpf_03_ntfs/` | Contrato, resultados, matrizes, evidências sanitizadas, manifesto e roteiro direto |

O caso antigo de saída `NAO_JSON` representava falha de transporte/decodificação. Agora o coletor retorna objeto Python: o mesmo valor textual é uma resposta de tipo incorreto, rejeitada com `SONDA_RESULTADO_INVALIDO`. O caso de informação extra/privada continua rejeitado, e TimeoutError injetado no coletor continua convertido em erro sanitizado. Nenhum teste anterior foi removido ou convertido em skip.

O script `inventario_ntfs.ps1` foi preservado byte a byte. O teste integrado `test_inventario_ntfs_da_escrita_preserva_pendencia` e todas as suas asserções permanecem intactos. O teste exige NTFS, preservação do JSON/SHA-256 e os três campos falsos; a função `inventariar` mantém adicionalmente a validação completa do contrato. Share3, limpeza, hardlinks, junctions, symlinks e diagnóstico ACL de produção não foram alterados.

## 4. APIs e consultas realizadas

O novo módulo utiliza somente a biblioteca padrão e bibliotecas nativas do Windows, com assinaturas ctypes explícitas e larguras Win32 fixas. Não instala componentes, não executa PowerShell e não consulta nomes de contas, SDDL ou identidades textuais.

| Finalidade | APIs |
|---|---|
| Localidade e raiz | GetDriveTypeW; GetFinalPathNameByHandleW |
| Abertura de consulta e identificação | CreateFileW; GetFileInformationByHandle; GetFileType |
| Tipo de sistema de arquivos | GetVolumeInformationByHandleW |
| Snapshot do descritor por handle | GetSecurityInfo; IsValidSecurityDescriptor; GetSecurityDescriptorLength |
| DACL e controle de herança | GetSecurityDescriptorControl; GetSecurityDescriptorDacl; IsValidAcl |
| Percurso limitado de regras | GetAclInformation; GetAce |
| Identificação binária e grupos amplos | IsValidSid; GetLengthSid; IsWellKnownSid |
| Liberação | LocalFree; CloseHandle |

Referências oficiais: [GetSecurityInfo](https://learn.microsoft.com/en-us/windows/win32/api/aclapi/nf-aclapi-getsecurityinfo), [GetSecurityDescriptorDacl](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-getsecuritydescriptordacl), [GetAclInformation](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-getaclinformation), [GetAce](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-getace), [IsWellKnownSid](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-iswellknownsid), [GetVolumeInformationByHandleW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getvolumeinformationbyhandlew).

GetSecurityInfo foi preferida à consulta por nome para utilizar o objeto já aberto e fixado. O retorno DWORD dessa API é tratado diretamente como código de erro; não se usa GetLastError para substituir esse retorno. Nas APIs BOOL/handle que documentam erro, GetLastError é capturado imediatamente após a falha. Os erros públicos contêm somente etapa técnica e código numérico.

### Caminho, objeto e fronteira de consulta

A função deve ser chamada pelo ensaio autorizado com um arquivo sintético em diretório descartável. O teste integrado existente fornece exatamente esse contexto via tmp_path. O coletor não autentica a finalidade humana de uma pasta nem autoriza uso com arquivos reais.

São recusados relativos, UNC, prefixos de dispositivo, ADS, NUL, componentes ponto/ponto-ponto, nomes reservados, terminações ambíguas e volumes não locais/fixos. A raiz DOS deve corresponder ao handle da raiz, recusando redirecionamentos como SUBST. Todos os componentes são abertos com OPEN_EXISTING, OPEN_REPARSE_POINT e BACKUP_SEMANTICS, sem solicitar privilégio de backup, escrita ou exclusão. Ancestrais usam READ_ATTRIBUTES; somente arquivo/pasta acrescentam READ_CONTROL.

O compartilhamento 0x3 permite leitura/escrita compatível e impede rename/delete enquanto os handles ficam abertos. Metadados confirmam disco, tipo, identidade, ausência de reparse e arquivo com um único link. Todos os componentes precisam permanecer no mesmo volume. Somente arquivo e pasta têm descritores de segurança consultados; ancestrais têm apenas metadados de identificação. Nenhum conteúdo é lido pela sonda.

No final, identidades/tipos são reconferidos e os metadados de integridade do arquivo devem permanecer estáveis. Não se exige mtime global de diretórios, que podem receber entradas alheias. O coletor não certifica ausência de escrita concorrente ou atomicidade entre duas DACLs: são snapshots diagnósticos; o teste integrado conserva a comparação independente dos bytes antes/depois.

### Estruturas e liberação

Descritores ausentes, nulos, inválidos, fora da revisão esperada ou maiores que 128 KiB bloqueiam a coleta. DACL, ACE, SID, contagem, bytes usados/livres, ponteiros e comprimentos são conferidos antes de acessar seus conteúdos. O limite intrínseco do cabeçalho ACL também limita o número de regras. Não há percurso de ponteiro não comprovado, leitura de arquivo XML/JSON privado ou extração para disco nessa etapa.

Todo descritor alocado é encaminhado a LocalFree em finally, inclusive quando GetSecurityInfo devolve erro após preencher a saída. Todos os handles adquiridos são encaminhados a CloseHandle, em ordem inversa, mesmo quando outra liberação falha. Falha de liberação bloqueia o retorno de evidência; o relatório não afirma liberação comprovada quando uma API de fechamento falhou. Não se repetem fechamentos incertos ou remoções indefinidas.

## 5. Preservação do contrato e limites semânticos

O contrato continua `EXP04_WIN_NTFS@1`, sem campos novos/removidos ou mudanças de tipo. `codigo` continua `DACL_WINDOWS_NAO_VALIDADA`; `acesso_outro_usuario_testado`, `dacl_efetiva_homologada` e `politica_integrada_ao_escritor` continuam obrigatoriamente falsos. A lista de tipos de filesystem aceitos pelo validador também não mudou; o teste integrado exige especificamente NTFS.

A contagem ampla usa os cinco grupos originais (Everyone, Authenticated Users, Users, Guests, Anonymous), por seus tipos oficiais de SID conhecido. Conta somente Allow com o bit ReadData. Não promove GENERIC_READ, uma ACE Allow isolada, a ausência de Allow ou uma DACL vazia a uma conclusão sobre acesso efetivo. O indicador de herança continua sendo o inverso de SE_DACL_PROTECTED.

**Subconjunto interpretável:** são aceitas ACEs Allow/Deny simples, com layout/SID completos e flags interpretáveis. Regras object/callback/condicionais e repetições do par SID/qualificador são recusadas. A restrição evita anunciar uma quantidade bruta onde a projeção .NET original possa compactar/omitir regras. Não foi implementada uma projeção .NET genérica nem alterado o significado do contador para aceitar esses casos. A comparação nativa do inventário novo com a sonda anterior continua pendente.

A resolução necessária ao contrato é da identidade para SID, não para nome de conta. Um SID binário válido já fornece essa identidade; inexistência de um nome associado não apaga a regra. Zero em `regras_nao_resolvidas` só é retornado após validar todos os SIDs. Se qualquer identidade estiver ilegível/incompleta, não se devolve um resultado parcial com zero: lança EvidenciaInsuficiente. O validador do DTO também foi testado para não reduzir a zero um contador positivo fornecido por um coletor. Esses mocks não demonstram resolução nativa.

DACL ausente/nula e estruturas fora do subconjunto seguro passam a ser recusadas conservadoramente, conforme os requisitos desta tarefa, sem afirmar zero permissões. Não se atribui uma política nova ou uma autorização de acesso aos resultados. A especificação de campos e recusas está em `COMPARACAO_CONTRATO_NTFS.json`.

A dependência do processo e de sua decodificação/timeout foi removida. Chamadas locais síncronas ao kernel não têm um novo deadline interrompível implementado. Foram evitadas consultas remotas e resolução de nomes de conta; um bloqueio no SO/driver ainda pode atrasar a chamada. Essa é uma limitação, não uma alegação de equivalência ao timeout antigo de 30 segundos.

## 6. Testes Linux reais

Ambiente: Linux/Python 3.12.14, pytest 8.4.2, dependências existentes; nenhuma instalação/atualização.

| Execução final | Coletados | Aprovados | Falhas | Erros | Skips |
|---|---:|---:|---:|---:|---:|
| Ferramentas exp04_win + testes ACL | 233 | 213 | 0 | 0 | 20 |
| Suíte completa do projeto (`tests`) | 3.058 | 3.058 | 0 | 0 | 0 |

Os 107 casos novos do modelo nativo estão no primeiro grupo e passaram. A suíte integral mantém 3.058 porque `testpaths=tests` não coleta automaticamente o novo módulo em `tools`; ele foi executado explicitamente com todas as ferramentas de segurança. Há sobreposição entre grupos; não somar como testes únicos. Um aviso preexistente de Starlette/AnyIO ocorreu em cada grupo. Tempos JUnit: 3,348 s focados e 202,248 s integrais.

Os 20 skips correspondem a 13 casos de cleanup Windows e sete testes nativos indisponíveis no Linux. Seus motivos individuais constam da matriz/JUnit. São NÃO_VALIDADO, não aprovações. As simulações de DLL e buffers em memória testam interpretação, tipos, bounds e liberação; não comprovam execução Win32, leitura real de DACL ou eficácia de isolamento. Nenhum documento real foi utilizado.

```bash
# A partir da worktree, com Python 3.12 já disponível e PYTHONPATH=src:.
python -B -m pytest tools/exp04_win tests/test_acl_evidence.py -q -p no:cacheprovider --tb=short --junitxml=<evidencias>/FOCADOS_FINAL.xml
python -B -m pytest tests -q -p no:cacheprovider --tb=short --junitxml=<evidencias>/SUITE_COMPLETA.xml
```

As rodadas intermediárias foram preservadas localmente. Uma suíte integral intermediária também passou; a integral foi repetida após a revisão final dos guardas de localidade/volume e assinaturas, para fechar a evidência da versão entregue. Não houve alteração de código após as execuções finais. Parsing sintático dos arquivos alterados/novos, pip check e git diff --check integram a conferência final.

A matriz individualizada está em `MATRIZ_TESTES_NTFS.csv`; o registro dos controles não executados está em `REGISTRO_BLOQUEIOS_NATIVOS.json`. Logs/JUnit públicos são cópias sanitizadas e os brutos foram preservados com hashes distintos em `CUSTODIA_COPIAS_PUBLICAS.json`. Nada nos resultados antigos Windows do usuário foi reclassificado como aprovação da sonda nova.

## 7. Integridade, roteiro e encerramento

Todos os arquivos preexistentes fora de `ntfs.py` e `test_compatibilidade.py` permaneceram byte a byte iguais à base. Isso inclui integralmente `src/conversor/`, regras financeiras/CPF, Itajubá, hashes homologados, A/B, reconhecimento, endereço, autenticação, sessões, dependencies, script histórico, Share3, links e motor de temporários. Os hashes dos mecanismos preservados estão em `evidencias/INTEGRIDADE_ESCOPO_PRESERVADO.json`.

`ROTEIRO_WINDOWS.md` fornece comandos interativos para um checkout Git isolado no commit publicado, verificação de manifesto/HEAD, Python 3.12 já instalado, evidências exclusivas e temporários curtos por rodada. Executa primeiro o teste NTFS isolado e, só após aprovação integral dele, o grupo nativo pertinente. Produz stdout/stderr/JUnit/resumos e reconfere a integridade inclusive após erro. Não executa o runner legado com HEAD incompatível, `.ps1`, política Bypass, stdin ou elevação. O procedimento foi revisado por leitura; sua execução PowerShell 5.1 ainda está pendente.

Os logs locais Windows devem permanecer privados até sanitização; o roteiro não publica resultados automaticamente. Arquivos residuais sintéticos não são apagados por limpeza recursiva genérica ou por acesso a custódias antigas. A política Restricted permanece inalterada.

O risco conhecido de filelock 3.20.0 permanece documentado, sem atualização implícita. Não houve conversão operacional, alteração de política DACL, merge, PR ou integração na main. A publicação autorizada é exclusivamente desta nova branch, para auditoria e validação nativa posterior. Encerrar após disponibilizar commit, ZIP/hash, evidências e roteiro. **AUD-CPF-03 e DACL efetiva não estão integralmente aprovadas.**
