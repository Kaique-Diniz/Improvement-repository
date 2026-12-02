# AUD-CPF-03-DACL-02/P1-PR

Data: 02/12/2026 — America/Sao_Paulo.

**DACL-02/P1-PR PREPARADA — PRÉ-REQUISITOS MODELADOS; ENSAIO NATIVO BLOQUEADO.**

## Base, escopo e proveniência

Base `b0cfab3b2dc127f78022db4936d4080247af7266`, branch `feat/aud-cpf03-dacl02-p1a-agente-nativo`, inicialmente limpa. Foram autenticados os 659 hashes/tamanhos do manifesto P1-A, cujo SHA-256 é `33f2c744926736ae3fd4b145c99a15b738e648a9714e69bbab147c18e9f97b31`; com o próprio manifesto, a árvore contém 660 arquivos.

Nova branch/worktree: `audit/aud-cpf03-dacl02-p1pr-preparacao`. O escopo foi registrado antes da implementação: somente arquivos novos sob `tools/aud_cpf_03_dacl02_p1pr/` e `docs/aud_cpf_03_dacl02_p1pr/`. Nenhum módulo anterior foi modificado. Provas de comparação integral com os blobs Git e os hashes novos acompanham a entrega. O commit final e o ZIP são identificados externamente para evitar autorreferência.

A instrução relata P1-A passiva em Windows: padrão BLOQUEADO/2, modelo NAO_VALIDADO/2, A com 59 bytes, B com erro 5 simulado, 659 hashes e HEAD/worktree corretos. São evidências históricas fornecidas pelo usuário, não execução Win32 nativa de arquivo nem isolamento A/B. Nenhum XML Windows novo foi recuperado ou processado nesta etapa.

## Quatro frentes implementadas

**ABI:** `abi.py` contém definições independentes do SDK, perfil WIN64_AMD64, larguras/alinhamentos/offsets esperados, assinaturas declarativas e enumerações. Validadores recusam BOOLEAN/BOOL confundidos, File ID de tamanho errado, ponteiros de saída modelados inválidos e buffers incompletos sem dereferenciar endereço de teste. `sonda_estrutural.py` prepara medição local de sizeof/alignment/offsets; não oferece bindings a funções Win32 nem carrega DLL operacional deliberadamente. Não há certificado de interoperabilidade emitido por correspondência de layout.

**Direitos e identidade:** `direitos.py` separa prova FILE_READ_DATA de observador autorizado de metadata READ_ATTRIBUTES, ambos somente em modelo. Negar metadata no handle de prova não se transforma em negar conteúdo. `identidade.py` acrescenta os contratos privados de sessão, AuthenticationId, TokenId/ModifiedId, grupos, privilégios presentes/habilitados/removidos, thread e janela. Não consulta tokens.atual, não usa nome/PID como prova e não chama GetTokenInformation. A comparação de atributos estáveis detecta mudanças entre observações e entre agente esperado/evento.

**Custódia:** `custodia.py` implementa schema de evento de modelo, hash canônico privado, registro somente de expectativas sintéticas de origem e validador de execução/nonce/ordem/identidade/objeto/política/código. Hash correto sozinho não autentica origem. Atestados são objetos de modelo, não assinaturas. Registros antirreplay existem somente na instância em memória; outra instância pode aceitar o mesmo conjunto, conforme teste explícito. Não há serviço, canal, chave secreta, assinatura real ou persistência operacional.

**Laboratório:** `REQUISITOS_LABORATORIO_P1B.md` especifica opção dedicada/infraestrutura externa autorizada. A RAM histórica informada e a ausência de VM/B não foram medidas novamente. Nenhuma instalação, conta, configuração de virtualização, política ou ACL foi criada/modificada.

CLI padrão: BACKEND_REAL_BLOQUEADO_P1PR, retorno 2. `--modelo-sintetico` avalia dados artificiais em memória, retorno 2; nunca aprova DACL. Não há opção de paths/contas reais, ativação por variável ou fallback nativo. As amostras são bytes fixos independentes dos módulos anteriores, evitando importação incidental de coletores na demonstração.

## Achados técnicos e limites não resolvidos

- **ABI-01 — importação ctypes:** a fonte CPython 3.12.10, linha 479, inicializa `GetLastError` via `windll.kernel32` ao importar ctypes em Windows. A DLL pode já existir no processo; ainda assim há resolução/referência pelo loader. Ausência de chamada explícita no nosso script não prova ausência de inicialização indireta. A entrada estrutural e `abi.py` recusam iniciar ctypes em Windows quando ele não está previamente presente. Não há flag de contorno. Em host onde já exista, a sonda só mede estruturas e declara que não inventariou DLLs do processo. O roteiro permanece para revisão; não recomenda importar ctypes para vencer a guarda. Uma execução autônoma fresca pode e deve ficar BLOQUEADA. P1-A anterior não foi alterada; o relato de backend não ativado não equivale a ausência de DLLs padrão do Python.
- **DIR-01 — metadata com direito mínimo:** a documentação WDK exige READ_ATTRIBUTES para FileBasicInformation e não impõe direito específico para FileStandardInformation. A referência Win32 GetFileInformationByHandleEx não fornece uma garantia geral de acesso a todas as classes com FILE_READ_DATA. O modelo novo separa handles sem ampliar B. Isso resolve o contrato preparatório, não prova a camada Win32 real. FileIdInfo/caminho final/volume e observador ainda precisam de verificação nativa autorizada.
- **ID-01:** SID/AuthId e atributos declarados em modelo não são token Windows verificado. Reutilizar futuramente o coletor aprovado requer extensão nativa autenticada, limites e correlação do mesmo token na janela, não uma conversão de rótulo.
- **CUS-01:** registro de expectativas/hash e memória não implementam autoria criptográfica ou antirreplay durável. Gestão de chaves, confiança no agente, supervisão, transporte e diário transacional continuam propostas futuras.
- **CON-01:** duas observações de File ID/hash não excluem uma troca transitória entre elas. A estabilidade da janela deve ser comprovada no laboratório autorizado; share completo e metadata não bastam como isolamento.

Fontes primárias, versões e hashes estão em `FONTES_OFICIAIS.json`. Headers Microsoft e fonte CPython foram lidos como referência, não instalados/executados nem incluídos integralmente no repositório. Não foi demonstrado defeito de layout Win32 real nos módulos anteriores: Linux wchar de quatro bytes não autoriza corrigir silenciosamente o wchar nativo de Windows.

## Verificação, evidências e parada

Os comandos/resultados finais estão em `RESULTADOS_TESTES.json`; logs/JUnit públicos são cópias sanitizadas vinculadas por hashes aos brutos locais. Rodadas intermediárias relevantes ficam registradas separadamente. O diff integral é fornecido pela comparação base/final e patch externo; o patch das ferramentas/testes novos está incluído. Matriz distingue aprovação unitária Linux de controles Windows NAO_VALIDADO.

### Resultados finais reais em Linux

| Escopo | Aprovados | Falhas | Skips | Erros | Avisos |
|---|---:|---:|---:|---:|---:|
| Modelos e estruturas novos P1-PR | 111 | 0 | 0 | 0 | 0 |
| P1-PR + regressões P1-A/P0/DACL-01/NTFS/ACEs | 600 | 0 | 0 | 0 | 1 |
| Suíte completa `tests/` | 3.058 | 0 | 0 | 0 | 1 |

Os focados contêm as 489 regressões anteriores, incluindo 73 P1-A, 142 P0 e 64 de token, além de NTFS/ACL/ACEs. O aviso conhecido é a referência depreciada a anyio.abc.BlockingPortal em Starlette. Rodadas se sobrepõem; não somar. A suíte `tests/` não coleta automaticamente `tools/`, executado explicitamente nos focados. As rodadas intermediárias de 109 e 110 aprovações estão registradas, sem falhas omitidas. Nenhum código foi alterado após a suíte final. AST e pip check concluídos, sem instalação. A sonda executada foi apenas estrutural do host Linux; Windows e o roteiro PowerShell não foram executados.

Nenhuma API Win32 operacional de arquivo/token/DACL foi executada, nenhum backend real foi habilitado e nenhum arquivo de produção/dependência foi alterado. O agente novo não acessa arquivos reais; os comandos de desenvolvimento leram somente código/referências/evidências autorizadas e executaram testes sintéticos Linux. Não houve ensaio A/B, nova inspeção DACL, instalação ou modificação no computador do usuário.

Publicar somente a branch isolada. P1-B/P2/P3, homologação DACL efetiva, integração aos escritores, AUD-CPF-02 e conversões reais continuam bloqueados. Symlinks pendentes e filelock 3.20.0 não foram corrigidos. Parar para revisão técnica após a publicação.
