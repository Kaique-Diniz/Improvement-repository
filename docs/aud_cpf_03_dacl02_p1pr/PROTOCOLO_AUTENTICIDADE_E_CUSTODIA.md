# Protocolo P1PR_EVENTO_MODELO@1 — preparação, sem canal operacional

## Três propriedades separadas

**Integridade:** bytes correspondem a um digest previamente autenticado. O próprio remetente recalcular um SHA-256 não autentica o novo conteúdo.

**Autenticidade:** a origem autorizada produziu o evento, com associação ao agente/código/contexto esperado. Posse de hash ou um campo assinatura_valida=true não prova essa origem.

**Frescor:** execução, desafio/nonce, sequência e janela são os esperados e o evento não foi reutilizado. Assinatura válida de um evento antigo não prova frescor atual.

A implementação atual modela essas verificações. Não implementa chave, assinatura, canal, listener, serviço, contas, banco ou persistência operacional. Nunca produz autenticidade real ou antirreplay durável como verdadeiros.

## Envelope versionado

Contexto privado: run hex32, nonce de execução, janela, identidades esperadas A/B, digest do código e política deliberada **no modelo**, volume/ID 128 e hashes de artefato/sentinela.

A fábrica usa marcadores/nonces determinísticos para reproduzir os testes; não é gerador de desafios de implantação, política real ou material de chave. No futuro, a autoridade da execução deverá gerar desafios novos/imprevisíveis por CSPRNG, distribuí-los por mecanismo autenticado e vinculá-los ao diário e à janela aprovada. Derivar um nonce apenas do run público ou reutilizar os marcadores do exemplo não atende esse protocolo futuro.

Evento privado: origem MODELO e schema fixos; run/nonce execução; evento_id/nonce evento; agente A/B e versão; código/política; sequência/momento; token antes/depois; volume/File ID; artefato/sentinela; observação executada; resultado/erro; identificador de atestado de modelo e hash declarado. Não há aceitação de campos adicionais por um importador: a API recebe DTOs tipados, não JSON externo autenticado.

O corpo canônico em memória contém lista positiva de campos, JSON ASCII determinístico, ordem de chaves, sem NaN/Infinity. Inclui os dados privados de identidade para vincular contexto; **não publicar o corpo nem seu hash**, que também poderia vincular identidades. O digest exclui somente seu próprio campo. O identificador do atestado participa do corpo.

## Ordem da validação em modelo

1. Tipos/contexto, run/nonce não consumidos na instância, janela válida e A/B com SID e contexto de autenticação distintos.
2. Política/código/objeto/sentinela conhecidos no contexto simulado. Quatro eventos completos na ordem A1/B1/A2/B2.
3. Cada evento deve ter origem MODELO, sem alegar autenticidade real, e pertencer à execução/desafio. ID/nonce únicos; sequência e momento coerentes.
4. Agente/versão/código/política, tokens estáveis na janela e compatíveis com identidade esperada. Volume/ID e hashes de artefato/sentinela devem concordar.
5. Evento executado, resultado e erro semanticamente compatíveis: PERMITIDO/0 ou NEGADO/5 nesta hipótese de leitura. 2/3/32/33/87 não são negados por DACL autenticados.
6. SHA-256 recalculado deve coincidir com o declarado, **e** o registro independente de expectativas de modelo precisa conter atestado com mesmo evento/run/agente/digest. Hash sem esse registro falha. Alegação de origem real falha mesmo com registro completo.
7. Repetições devem concordar; A precisa ter positivo. B permitido é contradição no modelo. Conjunto coerente permanece NAO_VALIDADO para segurança real.

`AutoridadeModelo` é uma tabela imutável de expectativas artificiais. Não é uma autoridade certificadora, verificador de assinatura, prova de execução ou confiança independente. A fábrica de exemplos cria esses registros apenas para testes. Um chamador que controle a tabela controla essa hipótese de modelo; isso não autentica fatos Windows.

## Memória e falhas

A instância consome o run/nonce de execução no início de uma tentativa válida quanto ao formato e os nonces de eventos após as respectivas verificações de origem modelada. Falha parcial preserva os consumos e o contador, sem rollback automático. Duplicações/contradições são recusadas. Outra instância não possui esse histórico: o teste de reinício demonstra que o mesmo conjunto pode voltar a ser aceito **somente em modelo**, com antirreplay_duravel_implementado=false.

Esse comportamento não resolve DoS, concorrência multiagente ou recuperação transacional. Uma implantação futura terá de autenticar contexto antes de comprometer recursos e manter diário durável/atômico com estados reservado/aceito/falhou, serialização, recuperação de queda, proteção contra rollback e política de expiração. Não basta persistir o set de Python ou considerar uma gravação parcial concluída.

## Desenho futuro de origem e chaves — NÃO IMPLEMENTADO

Após autorização, escolher assinatura/autenticação de bundles por agente com identidade/chave e política vinculadas ao run/código/desafio. Chaves devem ser geradas e provisionadas fora do repositório, não compartilhadas em argumento, variável/log ou fixture. Definir proteção, rotação, revogação, acesso e custódia independentes da área cuja DACL está sob teste; usar o próprio arquivo sob teste para proteger a chave criaria confiança circular.

Uma opção a revisar é chave não exportável em provedor aprovado ou assinatura sob custódia externa, sem provisionar nada nesta etapa. Assinar deve vincular agente, evento, identidade observada, código/política, nonce, sequência, objeto e tempo. A segurança da chave e a confiança no código/observação precisam de provas próprias: uma assinatura só prova controle da chave. Um agente B malicioso com sua chave pode assinar uma mentira; considerar supervisão independente/captura confiável e declarar limites, não prometer atestação do kernel por um autorrelato.

Transporte futuro pode usar bundles offline sob custódia humana aprovada ou mecanismo existente autenticado revisado. Nenhum serviço/canal foi criado. Armazenar brutos e mapeamentos reais (SID/AuthId/DACL) fora do Git, com recibos, versões e hashes; publicar apenas aliases, códigos e contadores revisados. Logs de recebimento e cortes de energia precisam preservar diagnósticos e não autorizar continuação silenciosa.

## Saída e decisão

A projeção pública contém MODELO, estado/código seguros, número de eventos validados e indicadores de identidade sanitizados. Nunca SID, AuthenticationId, nome, PID, senha, token, conteúdo ou hash do corpo privado. Falsa alegação de autenticidade, origem NATIVO, objeto divergente e qualquer incompletude bloqueiam. Mesmo um modelo coerente não autoriza P1-B nem homologa DACL.
