# Portões independentes — todos FECHADOS nesta entrega

A autorização P1-B0 cobre documentação, integridade e publicação desta branch. Não cobre execução nativa, contas, permissões, ensaio ou provisionamento. Nenhum portão pode ser aberto por inferência, modelo, teste de cleanup, êxito ABI ou por esta tabela. Não há deliberação em nome do custodiante.

| Portão | Decisão futura e responsável | Material obrigatório para revisão | Aceite mínimo | Estado atual |
|---|---|---|---|---|
| G1 — Ambiente | Responsável autorizado pelo laboratório, com custodiante | Identificação privada de máquina/fronteira/período, NTFS, Windows/CPython suportados, duas contas padrão/sessões já provisionadas, isolamento e recuperação | Todos os requisitos verificáveis do laboratório cumpridos, supervisão/recursos viáveis e consentimento explícito | FECHADO |
| G2 — Política | Custodiante/responsável de segurança | Proprietário, SIDs/grupos privados A/B/manutenção, máscaras/ACEs/herança, ancestrais, observador/sentinelas e limites do proprietário | Política exata versionada aprovada; autorização de futura aplicação/provisionamento explicitamente separada | FECHADO |
| G3 — Executor | Revisão técnica independente e custodiante | Autorização de implementação isolada; diff/manifesto de código nativo, assinaturas/direitos/erros/handles, identidade/token, estabilidade do objeto, testes autorizados e limites | Sem ampliação do direito de prova; correlação revisada mesmo sem handle B; gestão de recursos e ausência de backend ativo fora do escopo | FECHADO |
| G4 — Custódia | Custodiante e revisor de evidências | Origem do desafio, canal/assinaturas/chaves/raiz de confiança, supervisão, diário atômico/durável, antirreplay/antirrollback e recuperação | Mecanismo real aprovado e posteriormente demonstrado no escopo autorizado; não tabela em memória ou booleano autodeclarado | FECHADO |
| G5 — Ensaio | Usuário/custodiante explicitamente autorizado a deliberar sobre aquele laboratório | G1–G4 com recibos/referências válidos, código/política/objeto/desafios autenticados, janela, ordem, limites e parada | Autorização expressa da sequência A1/B1/A2/B2, naquele laboratório e versão, após revisar todas as precondições | FECHADO |

## Registro de autorização futura

Cada aceite deve ter: identificador, portão, versão/hash dos documentos/código/política, laboratório e janela, responsável verificável e autoridade, data, escopo exato, condições/limites, evidência consultada e decisão autenticada. O registro público é sanitizado e não substitui recibo privado. Um documento contendo assinatura textual, nome ou `aprovado=true` não autentica autoridade sozinho.

G1 não autoriza criar conta, VM, instalar software ou mudar políticas. G2 aprova proposta; aplicar DACL a objeto descartável requer autorização específica e não autoriza ensaio. G3 precisa de autorização de desenvolvimento antes de código; não deriva permissão para chamadas operacionais de ABI-02. G4 exige autorização própria para provisionar chaves/canais/diário e testar sua recuperação. Nenhuma dessas permissões está concedida pela etapa documental.

Validações funcionais isoladas do backend/infraestrutura futura também precisam de autorização de escopo; G3/G4 não pressupõem autorização G5 para testar acesso A/B. Se for impossível evidenciar um requisito sem novo ensaio, apresentar plano/pendência e pedir sua revisão, sem simular aprovação do portão.

## Validade e revogação

Novo commit, política, identidade, laboratório, configuração, canal ou método de estabilidade relevantes exigem reavaliação dos portões afetados. Gate aprovado não é permanente nem transferível para outra candidata. Falha de integridade, ausência de evidência ou indício de interferência revoga a elegibilidade da janela; suspender G5 sem alterar ACL/privilégio para recuperar sucesso. Códigos/observações de violações já coletadas permanecem preservados.

Ao encerrar uma futura execução, aplicar a matriz multidimensional e obter revisão humana. CANDIDATA_A_APROVACAO ainda não é homologação. Aprovação limitada do ensaio não autoriza integração aos escritores, P2/P3, reabertura AUD-CPF-02 ou conversão operacional. Essas frentes continuam BLOQUEADAS.

## Ponto de parada atual

P1-B não autorizado; interoperabilidade API não comprovada; DACL efetiva não homologada; nenhum ensaio real A/B executado. Publicar apenas a branch documental isolada e aguardar revisão. Não iniciar implementação ou provisionamento automaticamente.
