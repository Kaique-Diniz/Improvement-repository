# Mapa do ciclo de arquivos privados

Inspeção da base 53944be. Não foram usados dados de clientes nem feitas alterações nos escritores. As linhas e chamadas estão registradas em `evidencias/MAPA_CODIGO_INSPECIONADO.json`. Os estados DACL abaixo são **não verificados nativamente entre contas**.

## 1. Fluxos observados

- `private_json.escrever_json`, linhas 8–20: serializa JSON em memória; cria `.json-*` por NamedTemporaryFile **na pasta do destino**, escreve, flush/fsync, fecha, executa `os.replace` e tenta unlink do temporário no finally. O docstring menciona 0600, mas o corpo não chama chmod ou API DACL. A criação segura POSIX da biblioteca não atesta uma DACL Windows.
- `json_repository._gravar`, linhas 47–52: abre exclusivamente com `xb`, chama chmod(0600), escreve, flush/fsync. O arquivo já existe entre open e chmod; no momento inicial ainda não há conteúdo da aplicação escrito. A garantia de DACL Windows não decorre desse chmod.
- `RepositorioJSON.salvar`, linhas 131–184: cria raiz/gerações com mode 0700, trava `.write.lock`, monta `generations/.tmp-<id>`, grava coleções e manifest, renomeia a geração e substitui `current.json` a partir de `.current-<id>.tmp`. `_sincronizar_diretorio` só faz fsync de diretório em POSIX. Em falha, rmtree(ignore_errors=True) pode ocultar resíduo; o ponteiro temporário é removido separadamente. Não é prova de exclusão física ou confidencialidade do resíduo.
- `RepositorioSimulacoesJSON._guardar`, linhas 110–139: trava na área de âncoras, grava artefato temporário na raiz e recibo temporário na área de autoridade, faz duas substituições. O recibo assinado é o ponto de commit lógico; um órfão sem recibo não deve ser aceito pela leitura. `_ler`, linhas 141 em diante, valida recibo, assinatura, identidade e hash. Esses controles de integridade não impedem leitura direta por outra conta se a DACL permitir.
- `document_links_json`: raiz `vinculos_documentais`, `registro.json`, `chave.bin`, `escrita.lock`, `evidencias/` e `cabecas/` (linhas 40–53). `_caminho` confere symlink/reparse/hardlink/escopo; `_travar` usa FileLock; `_chave` cria 32 bytes via `_gravar` e lê via `ler_protegido`. `_persistir`, linhas 142–151, grava cabeça imutável antes de substituir o registro com escrever_json. Divergência após falha retém o acesso por integridade, sem assegurar apagamento ou sigilo do arquivo existente.
- `billing_authority`: chave e concessões externas à árvore dos planos, políticas históricas arquivadas por temporário/replace. `conferir_isolamento` trata separação de árvores; os gates de modo são POSIX. A classe documenta que a conta do serviço precisa proteger a raiz por ACL; não implementa IAM de produção.

## 2. Objetos e etapas que DACL-02 precisa observar

| Etapa/objeto | Criação e local relativo | DACL/herança nesta inspeção | Integridade e confidencialidade futuras |
|---|---|---|---|
| Diretório privado antes da gravação | mkdir(mode=0700), conforme fluxo | Nenhum setter DACL explícito nos caminhos citados; dependência do SO/pai/token | A/B, proprietário, herança, travessia e listagem antes de criar dados |
| Temporário JSON | `.json-*` no pai final | Medir descritor inicial; não presumir ACL equivalente à 0600 POSIX | File ID, hash e tentativa B enquanto existe, com pausa controlada autorizada |
| Temporário exclusivo | `.uuid.tmp`, `.current-*`, geração `.tmp-*` | `xb`/chmod, sem política DACL explícita | Capturar criação antes do conteúdo e depois do conteúdo; nenhuma promoção por nome imprevisível |
| Conteúdo antes do replace | arquivo temporário já preenchido e sincronizado | Proteção depende do objeto temporário, não só do caminho final | B deve falhar por permissão; o ensaio não pode usar compartilhamento como barreira artificial |
| Replace/rename | `os.replace` em diretórios do mesmo fluxo | Não existe cópia explícita da DACL antiga do destino para a origem nova | Comparar identidade/descritor da origem e do destino antes/depois; medir sem assumir preservação da ACL antiga |
| Arquivo final | JSON final ou geração imutável | A posição final e sua DACL precisam ser examinadas separadamente | Hash/JSON/contrato, tentativa B e controle positivo A |
| Recibo/cabeça/manifesto | âncoras externas, cabecas ou geração | Criado via `_gravar`/replace, mesma lacuna de comprovação Windows | Validar assinatura/vínculo e também leitura/escrita/remoção por B |
| Chave sintética | `chave.bin` por criação exclusiva | chmod não comprova DACL; chave é lida na autoridade/vínculos | Somente chave de teste; provar leitura do assinador e negação de B; nunca divulgar chave |
| Lock | `.write.lock` ou `escrita.lock` | FileLock/mode não é política ACL | Observar enquanto mantido; no Windows pode desaparecer ao liberar, o que não é falha por si só |
| Recuperação/limpeza | finally/unlink/rmtree e detecção de órfãos | Objetos residuais conservam permissões que precisam ser medidas | Injetar falhas somente após autorização; conservar evidências, não apagar resíduos anteriores |

## 3. Garantias e hipóteses separadas

`conferir_local_privado` rejeita certos Git dirs e links/tipos e executa `st_mode & 0o077` somente sob `os.name == 'posix'` (linhas 39–50). No Windows não consulta DACL nessa função. `ler_protegido` e a autoridade seguem condicionais POSIX semelhantes. Isso é fato estático; não comprova que B consegue ler um arquivo real.

A distribuição das permissões de um novo arquivo no Windows depende da DACL do pai, token, parâmetros e semântica do sistema de arquivos. O código citado não fornece descritor de segurança Windows explícito. `os.replace` não deve ser confundido com aplicação de política: o arquivo de origem novo pode levar um descritor diferente do destino anterior. Não há medição nativa desse lifecycle nesta entrega.

Um pai final restritivo não basta sem observar o temporário. O fato de os temporários citados estarem no mesmo pai reduz a variedade de locais, mas não certifica seus descritores nem elimina janelas. Locks, recibos, assinaturas, hashes e trocas atômicas tratam propriedades distintas de confidencialidade.

`FontesLocaisProtegidas` tem autorização por ID/hash e verificação de escopo/tipo; o comparador exato de ACEs está em módulo separado. A busca AST desta revisão não demonstrou chamada de `mesmas_regras` nesses leitores/escritores. A análise estática não captura toda chamada dinâmica; não se afirma integração só por comentário ou teste do comparador isolado.

## 4. Medição futura sem modificar escritores

Planejar observação por etapas em cópias sintéticas, com barreiras de sincronização do harness futuro, sem alterar a implementação de produção. Pausas/hooks do laboratório devem ser explicitamente aprovados, identificar o instante de criação e não mudar permissões/flags ou a operação real do escritor. Capturar os efeitos sem inventar que um teste de arquivo final cobriu o temporário.

Handles de diagnóstico que negam FILE_SHARE_DELETE, inclusive os pins 0x3, devem ser fechados antes de testar rename/delete por B. Para correlação, o coordenador futuro poderá manter somente um handle observador compatível com compartilhamento completo, se isso for aprovado e validado. Caso a observação altere o resultado, o cenário é INCONCLUSIVO.

Nenhum desses ensaios de escrita, falha ou acesso por B foi executado ou habilitado nesta etapa. Eventuais correções de DACL em escritores pertencem ao Portão C, não a este mapa.
