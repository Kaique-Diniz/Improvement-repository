# Homologação por condomínio — conversão diagnóstica

Registro das homologações humanas da **conversão diagnóstica** (modos A/B, XLSX de
30 colunas). Homologar o diagnóstico não equivale a homologar a importação no
easyCollector, a produção ou a cobrança. Arquivos privados não entram no Git;
aqui ficam apenas hashes e contagens agregadas.

## Situação em 09/12/2026

| Condomínio | Perfil | Diagnóstico | Importação easyCollector |
|---|---|---|---|
| PANORAMA DIADEMA CONDOMINIO CLUBE | `panorama_diadema_club` | **Homologado pelo responsável em 09/12/2026** | Não executada |
| JARDINS DO BRASIL ABROLHOS | `abrolhos` | Conferência humana local em 28/10/2026 ([registro](CENTRAL_VALIDACAO_CONVERSOES.md)); homologação integral pendente | Não executada |
| ON BROOKLIN | `on_brooklin` | **Homologado pelo responsável em 09/12/2026** | Não executada |
| CITZY PAULISTA | `citzy_paulista` | **Homologado pelo responsável em 09/12/2026** (fonte: PDF de novembro) | Não executada |
| DO IT PINHEIROS | `do_it_pinheiros` | **Homologado pelo responsável em 09/12/2026** | Não executada |
| TREE MORUMBI, PLAZA MAYOR, NOVA YORK, INNOVA BLUE, NOVA REBOUÇAS, EDIFÍCIO WIN, PASSAREDO, FOREST HILL, PARQUE SANTA MÔNICA, VERO ENCANTO, ITAJUBÁ, TERRAÇO BEACH PARQUE | diversos | Perfis e saídas configurados; sem homologação humana registrada | Não executada |

## PANORAMA DIADEMA CONDOMINIO CLUBE — 09/12/2026

O responsável conferiu os diagnósticos A e B, gerados pelo conversor com data de
referência 08/12/2026, e decidiu marcar o condomínio como homologado. Os hashes de
novembro passam a ser a fonte oficial no perfil (`fontes_homologacao_sha256`) e o
registro fica em `homologacao_diagnostico`.

- **Fontes:**
  - PDF financeiro BBZ de novembro/2026, 296 páginas, sha256 `9e1fb3d5…acbf87`;
  - cadastro do portal Webmínio, sha256 `c955dd04…bc4071`.
- **Saída:** A e B idênticos, sha256 `6b2f3916…95b510`.
  - 733 dívidas em 113 unidades, total R$ 571.348,88;
  - todas com atraso maior que 30 dias, pela régua de 08/12/2026, linha 239, campo extrajudicial.
- **Identificação:** `GRAICHE_2`, `COND. PANORAMA DIADEMA CLUB`, `BLxx-UNIDnnnn-653`.
  - Descrições `COTA MM/AAAA` em 733 de 733.
  - As 560 dívidas em comum com o template de outubro têm descrição e complemento idênticos.
- **Endereço:** cadastrado pelo responsável no conversor, igual ao do template.

**Resultados aceitos como esperados:**
- **CPF vazio:** nenhum dos relatórios de origem traz documento. Se o relatório de
  cadastro passar a trazer o CPF dos proprietários, o leitor o aproveitará pelas
  regras vigentes.
- **Telefones sem DDD:** 20 unidades têm telefone, todos sem DDD.
- **E-mail:** presente em 108 unidades.
- **Nomes divergentes:** 3 unidades estão em revisão cadastral, com os contatos retidos.
- **Template de outubro:** as diferenças em relação a ele vêm da mudança de mês
  (dívidas pagas e valores atualizados).

**Pendente:** o teste de importação controlada no easyCollector (critério 10 de
aceite) não foi executado. O sistema não importa nem cobra automaticamente.

## DO IT PINHEIROS — homologado em 09/12/2026

Comparação com o template de outubro/2026 (`CONDOMÍNIO_DO_IT_PINHEIROS_outubro_2026.xlsx`,
sha256 `3fe85d9b…9ddb86c`), usando as fontes de outubro já registradas no perfil
(inadimplência `ca4d7695…`, cadastro `ca142e16…`) e data de referência 11/10/2026:

- **Financeiro:** 730 dívidas em 123 unidades, R$ 306.786,94 — iguais ao template
  em unidade + vencimento + valor (730/730). Modo B: 808 linhas (730 + 78 cadastrais),
  como o template.
- **Identificação:** `GRAICHE`, `CONDOMINIO DO IT PINHEIROS`,
  `BL01-UNInnnn-CONDOMINIO DO IT PINHEIROS`; a loja `LOJA01` do bloco 2 vira
  `BLLJ-UNI0001`. CEDENTE, COMPLEMENTO, contrato e produto iguais em 730/730.
- **Descrições:** `COTA MM/AAAA - N` pela competência do histórico "COND. MÊS/AAAA"
  (807 de 808 recibos; o mês coincide com o do vencimento); sem ela, o mês do
  vencimento como apresentação. Iguais ao template em 704/730. As 26 diferenças são do
  template: 17 linhas sem sufixo, numeração que não conta essas linhas (8) e um ano
  digitado com 5 dígitos (1).
- **Régua:** 08/12/2026, linha 399, campo extrajudicial, 30 dias.
- **Cadastro:** mapa de divisões confirmado pelo responsável — `SETOR RESIDENCIAL` =
  bloco 1, `LOJAS` = bloco 2. A mesma pessoa cadastrada mais de uma vez com o mesmo
  documento conta como um titular. Resultado: 87 unidades associadas, 44 com nome do
  titular financeiro diferente do proprietário cadastrado e 3 sem documento válido
  (retidas para revisão).
- **CPF frente ao template:** 394 linhas iguais. Em 79 linhas (9 unidades) o template
  traz CPF e nome que não pertencem à unidade no cadastro atual. Em 172 linhas o
  template usa o CPF do proprietário cadastrado mesmo com nome diferente do financeiro;
  o conversor retém esses casos por regra.
- **Contatos:** o conversor preenche e-mail em 473 linhas e telefone em 292; o template
  quase não traz contatos.

**Homologação:** o responsável gerou os diagnósticos A e B no conversor com data de
referência 11/10/2026 (A sha256 `4ac52069…6949dc`, 730 linhas; B sha256
`0ecddd47…124491`, 808 linhas). Eles são iguais à geração local em todas as colunas,
exceto o endereço, que vem do cadastro do condomínio no conversor e é igual ao do
template. O responsável aceitou como resultado esperado o CPF retido por nome
divergente (44 unidades) ou sem documento válido (3) e as diferenças do template, e
marcou o condomínio como homologado (`homologacao_diagnostico` no perfil).

**Pendente:** o teste de importação controlada no easyCollector não foi executado.

## ON BROOKLIN — homologado em 09/12/2026

Comparação com o template de outubro/2026 (`CONDOMINIO_ON_BROOKLIN_outubro_2026.xlsx`,
sha256 `a4d53d4d…4c979c`), usando as fontes de outubro já registradas no perfil
(inadimplência `b5ff3104…`, cadastro em PDF `5d462d8a…`) e data de referência 09/10/2026:

- **Financeiro:** 275 dívidas, R$ 186.206,87 — iguais ao template em unidade +
  vencimento + valor (275/275). O template inclui os vencimentos de 07/09, que só
  passam de 31 dias de atraso a partir de 09/10.
- **Identificação:** `BBZ`, `CONDOMINIO ON BROOKLIN`, `BL00-UNInnnn-CONDOMINIO ON BROOKLIN`;
  iguais ao template em 275/275. As 5 lojas `LJnnnn` (bloco LJ) não constam do template
  e viram `BLLJ-UNInnnn` por decisão do responsável.
- **Descrições:** nova política `descricao_obrigacao_bbz_condominio@1.3.0` reconhece
  "COTA CONDOMINIAL - MÊS/AAAA" (559 de 576 recibos, mês igual ao do vencimento em
  todos); os 17 recibos sem cota usam o mês do vencimento. Pela regra BBZ, a saída não
  tem o sufixo `- N` que o template usa; o mês confere em 275/275.
- **Cadastro:** 285 unidades vinculadas; 25 retidas por nome divergente entre o
  financeiro e o cadastro (59 linhas em que o template traz CPF). CPF igual nas 212
  linhas em que ambos têm documento; telefone e e-mail nas mesmas linhas do template.
- **Endereço:** a fonte traz "AV Santo Amaro"; o template, "Avenida Santo Amaro". O
  responsável cadastra o endereço do condomínio no conversor.
- **Régua:** 03/12/2026, linha 138, campo extrajudicial, mais de 31 dias.

**Homologação:** o responsável gerou os diagnósticos A e B no conversor com data de
referência 09/10/2026 (A sha256 `f2e2b6fe…48f5de37`, 275 linhas; B sha256
`8791a29a…8032ba2`, 576 linhas). Eles são iguais à geração local em todas as colunas,
exceto o endereço, que vem do cadastro do condomínio no conversor ("Avenida Santo
Amaro, 5176") e é igual ao do template. O responsável aceitou como resultado esperado
o CPF retido por nome divergente (25 unidades) e a ausência do sufixo `- N`, e marcou o
condomínio como homologado (`homologacao_diagnostico` no perfil).

**Pendente:** o teste de importação controlada no easyCollector não foi executado.

## CITZY PAULISTA — homologado em 09/12/2026

Comparação com o template de outubro/2026 (`CITZY PAULISTA_OUTUBRO2026.xlsx`, sha256
`d43960e0…bab1b3`), usando as fontes de outubro já registradas no perfil (inadimplência
`e340751e…`, cadastro em PDF `39dfd124…`) e data de referência 11/10/2026:

- **Financeiro:** 387 dívidas, R$ 210.262,31 — iguais ao template em unidade +
  vencimento + valor (387/387).
- **Identificação:** `BBZ`, `CONDOMINIO CITZY PAULISTA`; `BLR-UNInnnn`, `BLNR-UNInnnn` e a
  loja `BLLJ-LJ0001`, todos com evidência no template. Iguais em 387/387.
- **Descrições:** a fonte traz "COTA CONDOMINIAL" sem mês; nenhuma competência é
  comprovada e todas as dívidas usam o mês do vencimento (`COTA MM/AAAA`, sem sufixo).
  Iguais ao template em 386/387; a exceção é um recibo só de IPTU que o template rotula
  `EXTRA 05/2026`, enquanto os demais 42 recibos só de IPTU são `COTA`.
- **Cadastro:** 130 de 130 unidades vinculadas. CPF igual em 386 linhas; na outra o
  template traz o CPF de outra pessoa do cadastro. O conversor preenche mais contatos
  (e-mail em 150 linhas e telefone em 66 a mais).
- **Endereço:** a fonte traz "RUA Carlos Sampaio 158 e 176", separado como rua "…158 e"
  e número "176". O responsável cadastra "Rua Carlos Sampaio, 158" no conversor. O CEP
  sai sem hífen, no formato padrão.
- **Régua:** 03/12/2026, linha 598, campo extrajudicial, mais de 30 dias.

**Homologação com o PDF de novembro:** o responsável gerou os diagnósticos A e B com o
PDF financeiro de novembro (`CITZY PAULISTA.pdf`, sha256 `34983694…16f1b7e4`), que passa a
ser a fonte oficial no perfil no lugar do XLSX de outubro, e o mesmo cadastro, com data
de referência 11/10/2026 (A sha256 `f980fdc3…5d331cc`, 304 linhas; B sha256
`b876376e…8462b0b3`, 392 linhas). Os arquivos são idênticos à geração local.

- **Valores:** os 457 recibos e as 105 unidades do PDF fecham com os totais impressos.
  Com mais de 30 dias de atraso em 11/10 ficam 304 recibos, R$ 167.169,92.
- **Diferenças do template de outubro, recibo a recibo:** 85 dívidas vencidas em
  outubro não constam mais em novembro; 2 recibos tiveram o valor reduzido (de 4 para 2
  itens); 2 recibos com vencimento em 06/10 e 07/10 aparecem só em novembro. As outras
  300 dívidas são iguais em unidade, vencimento e valor, com identificadores iguais.
- **Cadastro:** 104 de 105 unidades vinculadas; 1 retida por nome divergente.
- **Endereço:** o responsável vai cadastrar o número do endereço do condomínio; fora
  da conferência.

**Pendente:** o teste de importação controlada no easyCollector não foi executado.
