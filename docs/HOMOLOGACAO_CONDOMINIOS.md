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
| PISCINE HOME RESORT | `piscine_home_resort` | **Homologado pelo responsável em 09/12/2026** (fonte composta: residencial + lojas) | Não executada |
| WISH PASSEIO CASTANHEIRAS | `wish_passeio_castanheiras` | Implementado em 11/12/2026; conferido com o template de novembro; homologação pelo responsável pendente | Não executada |
| SOLAR DAS DUNAS | `solar_das_dunas` | Implementado em 11/12/2026; conferido com o template de outubro; homologação pelo responsável pendente | Não executada |
| JARDIM DO BRASIL SUBCONDOMÍNIO AMAZÔNIA | `jardins_do_brasil_amazonia` | Implementado em 11/12/2026; conferido com o template de outubro; homologação pelo responsável pendente | Não executada |
| VILA NOVA LEOPOLDINA I (Adcip) | `vila_nova_leopoldina_i` | Implementado em 11/12/2026; conferido com o template de novembro; homologação pelo responsável pendente | Não executada |
| CONDOMINIO SPAZIO DELL'ACQUA (MANAGER) | `spazio_dell_acqua` | Implementado em 11/12/2026; conferido com o template de setembro-outubro; política CONFIRMADA e integração APROVADA pelo responsável | Não executada |
| CONDOMÍNIO MARIANA TOWER (GRAICHE) | `mariana_tower` | Implementado em 11/12/2026; conferido com o template de outubro; política CONFIRMADA e integração APROVADA pelo responsável | Não executada |
| CONDOMÍNIO RESIDENCIAL JULIANA III - 2ª ETAPA (ADICON) | `juliana_iii_2_etapa` | Implementado em 11/12/2026; conferido com o template de outubro (somente diagnóstico) | Não executada |
| JARDINS DO BRASIL SUBCONDOMÍNIO RESIDENCIAL 06 - RESERVA JB | `jardins_do_brasil_reserva` | Implementado em 11/12/2026; conferido com o template de novembro; política CONFIRMADA e integração APROVADA pelo responsável | Não executada |
| CONDOMÍNIO IBIRAPUERA PARK - STUDIOS (VERTI) | `ibirapuera_park_studios` | Implementado em 11/12/2026; conferido com o template de novembro; homologação pelo responsável pendente | Não executada |
| CONDOMÍNIO EDIFÍCIO GEORGE V RESIDENCE – ITAIM (ZANGARI) | `george_v_residence_itaim` | Implementado em 11/12/2026; conferido com o template de 09/11/2026; homologação pelo responsável pendente | Não executada |
| RESIDENCIAL PARQUE DOS RIOS I | `parque_dos_rios_i` | Implementado em 11/12/2026; conferido com o template de outubro; homologação pelo responsável pendente | Não executada |
| RESIDENCIAL ELIZA MIRANDA – CONDOMÍNIO PERNAMBUCO | `eliza_miranda_pernambuco` | Implementado em 11/12/2026; conferido com o template de novembro; homologação pelo responsável pendente | Não executada |
| CONDOMINIO ON MELO ALVES | `on_melo_alves` | Implementado em 11/12/2026; conferido com o template de outubro; homologação pelo responsável pendente | Não executada |
| NATTUR NOVA KLABIN | `nattur_nova_klabin` | Implementado em 11/12/2026; conferido com o template de novembro; homologação pelo responsável pendente | Não executada |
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

## PISCINE HOME RESORT — homologado em 09/12/2026

A BBZ publica o condomínio em dois códigos: **residencial (489)** e **lojas (4891)**,
cada um com relatório de inadimplência e cadastro próprios. A régua (linha 6) manda
"IMPORTAR RESIDENCIAL E LOJAS", e o template de outubro/2026 traz os dois num arquivo só.
Por decisão do responsável, o conversor passou a aceitar **fonte composta**: na tela,
"Condomínio em mais de um relatório?" recebe o relatório e o cadastro adicionais.

- **Leitura:** cada relatório é reconhecido pelo seu código e nome e fechado isoladamente
  (recibos, unidades e total do condomínio). A união recusa unidades ou recibos
  repetidos, código repetido e arquivos de outro condomínio. Cada cadastro só é cruzado
  com as unidades do seu próprio código.
- **Cadastro em PDF reimpresso:** o cadastro residencial (379 páginas) usa hífen U+00AD
  e espaço U+00A0 no lugar de "-" e " ". O leitor normaliza esses dois caracteres e
  registra a contagem na identidade do documento. As 987 unidades batem com o total
  impresso.
- **Régua:** COBRANÇA EXTRAJUDICIAL 31, ou seja, atraso estritamente superior a 31 dias
  (régua `RÉGUA_.xlsx`, sha256 `27b500ac…ccccaf8e`, linha 6).
- **Identificação (template, sha256 `6bba282e…c6ef43`):** cedente `BBZ2`, produto
  `CONDOMINIO PISCINE HOME RESORT`, `BLA/BLB/BLC-UNInnnn`, vagas `VGnnnn` como
  `BLVG-UNInnnn` e lojas `LJnnnn` como `BLLJ-UNInnnn`, com sufixo `-PISCINE HOME RESORT`.
- **Descrições:** `COTA MM/AAAA` pela competência da cota (regra BBZ, sem sufixo de
  parcela); recibo sem cota comprovada usa o mês do vencimento.

Comparação com o template de outubro usando as fontes de outubro (relatórios emitidos
em 23/10/2026) e data de referência 23/10/2026; o template equivale a qualquer data entre
12/10 e 10/11/2026:

- **Dívidas:** 671 contra 675 do template. São 669 iguais em unidade, vencimento e valor.
  Só no template: 4 dívidas que não constam do relatório de outubro e 2 com valor maior
  que o do relatório (recibos com menos itens na fonte). Os totais de todos os recibos
  conferem com os impressos.
- **Identificadores:** iguais em 667 das 669. As 2 diferentes são vagas que o template
  codifica como `BLVG-VG0118` e `BLVG-VG0314`, enquanto as outras 5 vagas aparecem como
  `BLVG-UNInnnn`. O responsável decidiu em 09/12/2026 codificar todas as vagas como
  `BLVG-UNInnnn`; as 2 do template são divergência do template.
- **CPF** igual nas 669; cadastro vinculado em 126 de 126 unidades, sem retenção.
- **E-mail:** em 2 unidades o template usa o e-mail da unidade, que a regra BBZ (contatos
  só do titular) não aproveita.
- **Endereço:** a configurar pelo responsável no conversor.

**Homologação:** o responsável gerou os diagnósticos A e B no conversor com as quatro
fontes e data de referência 23/10/2026 (A sha256 `4b815283…7bd946ef`, 671 linhas; B sha256
`e070b94d…7fa7069ac8e5`, 769 linhas). Os arquivos são idênticos à geração local. O cadastro
residencial chega protegido (abre sem senha e permite extração); o conversor aceita essa
condição só para perfis que a declaram, com código do próprio condomínio.

- **Endereço:** sem endereço cadastrado, cada linha usa o do seu cadastro. O residencial
  traz "AV Franz Voegeli, 900 · Continental" e as lojas "AV Franz Voegelli, 900 · Parque
  Continental". O responsável vai cadastrar o endereço do condomínio, que passa a valer para
  todas as linhas.

**Pendente:** o teste de importação controlada no easyCollector não foi executado.

## WISH PASSEIO CASTANHEIRAS — implementado em 11/12/2026

Administradora OTAC; relatórios do Condomínio21 Corporate (Group Software) em PDF. Família
`condominio21`, leitores `condominio21_inadimplentes_pdf_v1` e `condominio21_proprietarios_pdf_v1`.
Identidade pela administradora e pelo nome do condomínio impressos em todas as páginas.

- **Inadimplência (Unidades Inadimplentes):** um boleto = unidade + sacado + Mês Ref +
  vencimento. Valor = soma de Valor; juros, multa e correção ficam separados. Total por
  unidade, subtotal por sacado, total geral, resumo por natureza e número de unidades são
  conferidos. Fonte de outubro: 108 unidades, 420 boletos, 1210 lançamentos, R$ 98.929,13
  (igual ao total impresso).
- **Unidades:** apartamentos `NNNN A/B` → `BLA-UNInnnn`; vagas, escaninhos e armários
  (`VS`, `VD`, `ARM`, `ESC`, `V nnPCD`) → `BL00-…`. Vinculadas impressas no cabeçalho da
  unidade principal ficam na auditoria.
- **Descrição:** `COTA MM/AAAA - N` com mês/ano do **vencimento** (decisão do responsável,
  11/12/2026); o Mês Ref permanece como competência na auditoria.
- **Prazo:** atraso estritamente superior a 31 dias (régua: cobrança extrajudicial 31).
- **Cadastro de proprietários (sem unidade):** associação ao sacado somente por nome
  idêntico e único (decisão do responsável, 11/12/2026). Leva CPF/CNPJ, telefones e e-mails.
  Homônimo com documentos distintos e nome com conectivo "E" sem indicador empresarial
  (regra de responsáveis múltiplos já usada no projeto) retêm a associação, com alerta.
- **Comparação com o template de novembro** (ref. 11/11/2026): as 375 dívidas do template
  estão na saída com mesmo identificador, vencimento e valor; a saída tem 45 a mais
  (vencimentos de 06 a 10/2026, 26 unidades). Descrição igual em 338 (36 do template usam
  o Mês Ref) e parcela igual em 373. CPF: 381 lançamentos com documento; 35 que o template
  preenche ficam sem documento por política (sacado ausente do cadastro, homônimo ou
  responsável múltiplo) e 9 diferem porque o template usa o documento de outro nome.
- **Endereço:** R. PASSEIO DAS CASTANHEIRAS, 215 · Parque Faber Castel I · São Carlos/SP ·
  13561353 (do template), salvo no cadastro local de endereços.

## SOLAR DAS DUNAS — implementado em 11/12/2026

Administradora GRUPO SOLUÇÃO & CIA_2; relatórios Superlógica exportados em XLSX (003A
Inadimplentes e 045A Contatos das unidades). Família `superlogica_xlsx`. Identidade por
relatório, nome e código impressos em A1 (`003A Solar das Dunas (1062)`).

- **Inadimplência:** um lançamento por código de boleto. Valor = Principal; juros, multa e
  atualização separados; honorários e total atualizado conferidos e mantidos na auditoria.
  Totais por unidade e fechamento geral reconciliados. Fonte de outubro: 91 unidades,
  628 boletos, principal R$ 212.191,30.
- **Unidades:** `NNN BLOCO BB` → `BLb-UNI0NNN`; `NNN-R BLOCO 01` → `BL1-UNINNNR`; sufixo do
  cedente `1060` (template).
- **Descrição:** `COTA MM/AAAA - N` pela competência comprovada (decisão do responsável,
  11/12/2026); o template usa `<código> (MM/AAAA) - N`.
- **Prazo:** atraso estritamente superior a 30 dias (régua: cobrança extrajudicial 30).
- **Contatos 045A:** vínculo estrutural por bloco + unidade; um contato por unidade (400).
- **Comparação com o template de outubro** (ref. 22/10/2026): 540 dívidas, as mesmas do
  template; nome, cedente, complemento, endereço e e-mails iguais em todas. Parcela igual
  em 538 (2 com o mesmo vencimento ficam em ordem de código). CPF preenchido em 70 linhas
  que o template deixou vazias; 1 telefone válido a mais.
- **Endereço:** RUA WALDIR PIRES, 240 · CENTRO · LAURO DE FREITAS/BA · 42702270 (do
  template), salvo no cadastro local de endereços.

**Pendente (ambos):** homologação dos diagnósticos A/B pelo responsável e teste de
importação controlada no easyCollector.

## JARDINS DO BRASIL ABROLHOS — regra por bloco aprovada em 11/12/2026

O destino do Abrolhos (easyCollector 788) é escolhido dentro do relatório BBZ 575 pela nova
**regra por bloco** (`escopo_por_bloco` no perfil; escopo de destino versão 1.2.0).

- **Como funciona:** a unidade cujo bloco, como texto literal da fonte, está na lista aprovada
  entra no destino sem precisar de linha em template. Não há equivalência: `d`, `D1` ou `DE`
  não valem como `D`. Bloco fora da lista continua dependendo da prova individual por unidade
  (template de referência ou vínculo persistente aprovado).
- **O que prevalece sobre a regra:** template de referência que aponte a unidade para outro
  produto e vínculo persistente recusado, revogado, pendente ou conflitante. A prova
  individual continua registrada como tal; a regra só cobre o que faltava.
- **Rastreabilidade:** a regra traz responsável, data, fundamento e o SHA-256 das evidências;
  cada unidade incluída cita o hash da regra no `escopo_destino.json`, e o manifesto informa a
  regra e quantas unidades ela incluiu. Na tela, o motivo aparece como "regra por bloco".
- **Validação dos blocos (pedida pelo responsável):** relatório 575 de 07/10/2026 (90
  unidades) só contém os blocos 0, D e E; o template de novembro (94 linhas, todas com produto
  JARDINS DO BRASIL ABROLHOS) traz unidades dos três blocos, todas presentes no relatório;
  nenhuma unidade aparece com outro destino. Blocos aprovados: **0, D e E**.
- **Efeito no relatório real (referência 07/10/2026, sem template):** as 90 unidades entram
  pela regra; 103 dívidas acima de 60 dias, 77 iguais ao template. As diferenças não são de
  bloco: o template inclui 15 cotas recentes (32 dias) de unidades já cobradas e omite 26
  dívidas antigas de 12 unidades (7 delas presentes no template com outras dívidas).

## JARDIM DO BRASIL SUBCONDOMÍNIO AMAZÔNIA — implementado em 11/12/2026

Família `bbz` (como o Abrolhos), identidade de integração própria: código BBZ 1146
("COND JARDINS DO BRASIL - RESID AMAZONIA") → easyCollector 1190.

- **Relatório próprio:** diferente do Abrolhos (relatório 575 do empreendimento, com vínculo
  por unidade), a inadimplência e o cadastro 1146 trazem só o Amazônia (blocos A, B, C e VG,
  iguais aos do template). Por isso o perfil não exige escopo de destino por torre.
- **Códigos (template de outubro):** `BLA-UNI0101-1190` (unidade de 6 dígitos com zeros à
  esquerda reduzida a 4) e `BLVG-UNI0001-1190` (prefixo VG explícito). Bloco fora de A, B, C,
  VG fica com código provisório, sem código de integração.
- **Prazo:** atraso estritamente superior a 30 dias (régua, linha 172: extrajudicial 30).
- **Descrições:** política BBZ 1.5.0 (nova, só deste perfil): `COTA MM/AAAA` pela competência de
  "COTA CONDOMINIAL Mmm/AAAA", sem o sufixo `- N` do template; área comum, água/gás do
  apartamento e rateios parcelados listados só descrevem a composição.
- **Comparação com o template de outubro** (referência 11/12/2026): 114 títulos em 44
  unidades, 76 acima de 30 dias (R$ 141.534,01). 60 dívidas iguais ao template em unidade,
  vencimento e valor, com código, nome, CPF, e-mail, produto e mês iguais em todas. 13 dívidas
  do template (vencimentos 08 e 09/2026) não estão mais na fonte.
- **Endereço:** AVENIDA HILÁRIO PEREIRA DE SOUZA, 492 · CENTRO · OSASCO/SP · 06010170 (template),
  salvo no cadastro local.

**Pendente:** confirmação do código easyCollector 1190 (tirado do template), homologação dos
diagnósticos A/B e teste de importação controlada.

## VILA NOVA LEOPOLDINA I (Adcip) — implementado em 11/12/2026

Relatórios no formato BBZ emitidos para a Adcip (inadimplência XLSX e relatório de unidades
em PDF), família `bbz_exp04`, administradora `adm_adcip`.

- **Identidade:** código 948 e nome "COND. VILA NOVA LEOPOLDINA I" impressos nos dois
  relatórios.
- **Prazo:** a régua (linha 101) não informa prazo extrajudicial; atraso estritamente superior
  a 30 dias por decisão do responsável (11/12/2026). Política de cobrança e integração
  marcadas como confirmadas/aprovadas pelo responsável para diagnóstico.
- **Códigos (template de novembro):** COMPLEMENTO `Blo01-UniA0011`; CEDENTE e contrato
  `A00111A0011156` (unidade + último dígito do bloco + unidade + 156). Somente blocos 01 e 02;
  164 das 168 linhas do template seguem a regra, as demais são digitação manual.
- **Descrições:** política BBZ 1.4.0 (nova, só deste perfil): "Tx. Condomínio Mmm/AAAA" comprova
  a competência (`COTA MM/AAAA`); fundo de reserva, consumos medidos de água/gás,
  espreguiçadeiras e pintura da fachada descrevem a composição. Históricos raros (multa
  regimental, ajustes, obra emergencial etc.) continuam com alerta.
- **Cadastro:** o leitor de cadastro BBZ passou a aceitar o campo "Locatário:" explicitamente
  vazio (sem locatário), como o leitor OMA; texto de locatário fora do padrão continua
  bloqueando.
- **Comparação com o template de novembro** (fonte mais recente, referência 11/12/2026):
  66 títulos em 32 unidades, 41 acima de 30 dias (R$ 72.056,05). 31 dívidas iguais ao template
  em unidade, vencimento e valor, com nome, produto, cedente e mês iguais; 1 código diverge por
  digitação do template. 3 CPFs não saem por divergência de titular entre as fontes (regra
  BBZ). 14 dívidas do template não estão mais na fonte (11 ausentes, 3 com outro valor).
- **Endereço:** RUA NAGEL, 150 · VILA NOVA LEOPOLDINA · SÃO PAULO/SP · 05315030 (template),
  salvo no cadastro local.

**Pendente:** homologação dos diagnósticos A/B pelo responsável e teste de importação
controlada no easyCollector.

## CONDOMINIO SPAZIO DELL'ACQUA (MANAGER) — implementado em 11/12/2026

Inadimplência XLSX e Relatório de Cadastro BBZ (código 2304, "CONDOMÍNIO SPAZIO DELL'ACQUA"),
caminho EXP04. O cadastro BBZ traz CPF/CNPJ, associados por nome e unidade como nos demais BBZ.

- **Unidades (template):** bloco original + `UNI` + 4 dígitos para COM, GARD, LUG, MAG, ORTA,
  SAUR e VIC (`LUG/000011` → `BLLUG-UNI0011`); bloco 9 → `BL09-UNI0001`. Sufixo
  `CONDOMINIO SPAZIO DELL'ACQUA`. As linhas de dívida do template usam `BLORTA`; algumas linhas
  cadastrais do template usam `BLORT` e `BL08-V0029G`, sem correspondência na fonte, e não
  foram reproduzidas (nenhuma equivalência de bloco presumida).
- **Descrição:** nova política BBZ 1.6.0: "TX CONDOMINIO MÊS/AAAA" (sem ponto) comprova a
  competência (`COTA MM/AAAA`, sem sufixo, como o template); "TAXA CONDOMINIAL MENSAL" não traz
  mês e usa a representação neutra pelo vencimento, com alerta. Acessórios recorrentes
  (consumos medidos, gás da piscina, área comum, lavagem da fachada, Enel) só descrevem a
  composição. 180 dos 290 recibos têm competência comprovada.
- **Prazo:** atraso estritamente superior a 60 dias (régua de 11/12/2026, linha 147, Manager).
  Política CONFIRMADA e integração APROVADA pelo responsável em 11/12/2026.
- **Comparação com o template de setembro-outubro** (relatório até 08/12/2026): 35 unidades,
  290 recibos; 249 dívidas acima de 60 dias (R$ 639.993,39). 231 das 248 dívidas do template
  saem iguais em CEDENTE, nome, CPF (230), produto, cedente e mês (230; 1 recibo de 2014 com
  mês diferente no template). As outras 17 não estão mais no relatório (14 de 2021–2022 da
  BLLUG-UNI0063) ou mudaram de valor. 18 dívidas novas (17 de setembro e outubro/2026, que agora
  passam de 60 dias). Modo B: 249 dívidas + 32 linhas cadastrais.
- **Endereço:** Rua Passo da Pátria, 1678 · BELA ALIANÇA · SÃO PAULO/SP · 05085000, do template,
  salvo no cadastro local.

**Pendente:** teste de importação controlada no easyCollector.

## CONDOMÍNIO MARIANA TOWER (GRAICHE) — implementado em 11/12/2026

Inadimplência BBZ em XLSX (código 1718, "MARIANA TOWER") e cadastro complementar impresso do
portal Webmínio, o mesmo caminho EXP04 do Panorama Diadema. O cadastro do portal não tem
CPF/CNPJ nem papel: nome do relatório financeiro, e-mail e telefone do portal quando a
unidade e o nome conferem.

- **Unidades (template):** bloco 0 numérico `000011` → `BLO00-UNI0011`; estacionamento
  `ESTAC` → `BLO00-UNIESTAC`; vagas `VG/1SS34G` → `BLOVG-UNI1SS34G` (`[0-9]SS[0-9]{2}[G|M|P]`).
  Sufixo `CONDOMÍNIO MARIANA TOWER`. O codificador `bloco_tipo_unidade` ganhou
  `literais_adicionais` (textos exatos aceitos num bloco numérico). As unidades `HEAVEN` e
  `99LOJA` do portal não aparecem no template e não são codificadas.
- **Descrição:** política BBZ 1.5.0, `COTA MM/AAAA` sem sufixo de parcela, como o template.
- **Prazo:** atraso estritamente superior a 30 dias (régua de 11/12/2026, linha 136).
  Política CONFIRMADA e integração APROVADA pelo responsável em 11/12/2026.
- **Comparação com o template de outubro** (relatório até 08/12/2026): 26 unidades, 151
  recibos; 130 dívidas acima de 30 dias (R$ 249.750,60). 98 das 110 dívidas do template saem
  iguais em CEDENTE, produto e cedente; 97 também no mês (1 recibo de 02/2020 tem competência
  explícita diferente do template). As outras 12 mudaram na fonte desde outubro: 5 já não estão
  no relatório e 7 hoje só têm saldo parcial (ex.: só sprinklers e torre de resfriamento).
  5 unidades com nome diferente do template (o nome vem do relatório BBZ atual). 32 dívidas
  novas (25 de outubro e novembro/2026). Modo B: 130 dívidas + 21 linhas cadastrais.
- **CPF:** a saída vai sem documento (o template tem CPF em 85 das dívidas iguais); decisão do
  responsável em 11/12/2026 de seguir assim.
- **Endereço:** Rua Cubatão, 929 · VILA MARIANA · SÃO PAULO/SP · 04013043, do template, salvo
  no cadastro local.

**Pendente:** teste de importação controlada no easyCollector.

## CONDOMÍNIO RESIDENCIAL JULIANA III - 2ª ETAPA (ADICON) — implementado em 11/12/2026

Relatórios BRCondomínio em PDF, como o Parque dos Rios I: Lista de Débitos (inadimplência) e
Lista de Unidades Expandidas (cadastro). Identidade pelo nome impresso no topo
("CONDOMINIO RESIDENCIAL JULIANA III").

- **Leitor:** a unidade vem impressa como "101 BL D" e é preservada como texto. O cadastro
  pode trazer uma linha "Endereço:" de correspondência por pessoa, que fica só na auditoria.
- **Títulos com pagamento:** 4 títulos trazem "Dt. Pagto." e as duas cifras de "V. Pago/Dev.
  no Pgto.", com devido residual de R$ 1,18–1,19 (devido no pagamento − pago + encargos). O
  valor original não está em aberto. O leitor confere o resíduo e os totais (agora com pago e
  devido no pagamento) e retém cada um com alerta crítico `BRC_TITULO_PAGO_COM_SALDO_RESIDUAL`.
  Retenção confirmada pelo responsável em 11/12/2026; o resíduo não é cobrado automaticamente.
- **Responsável:** o cadastro imprime "Proprietário(a)". O rótulo aceito vem do perfil
  (`brcondominio_tipos_proprietario`); moradores, cônjuges e inquilinos nunca substituem o
  proprietário. Parque dos Rios continua com "Proprietário".
- **Unidades:** blocos D a L, apartamentos 101–104/201–204/301–304: "101 BL D" → `BLD-UNI0101`,
  CEDENTE `BLD-UNI0101-RESIDENCIAL JULIANA III`. A unidade administrativa do cadastro não é
  codificada.
- **Descrição:** `COTA MM/AAAA - N` pelo mês do vencimento, como no template e no Parque dos
  Rios I; a descrição original fica na auditoria.
- **Prazo:** atraso estritamente superior a 30 dias, informado pelo responsável (a régua não
  estava acessível na implantação).
- **Comparação com o template de outubro** (relatório gerado em 08/12/2026): 37 unidades, 261
  títulos (R$ 117.582,93), todos os totais reconciliados; 37 proprietários únicos, 37 CPFs
  válidos. Modo A: 218 dívidas (R$ 96.744,65); 4 retidas por pagamento com resíduo.
  211 das 220 dívidas do template saem iguais em CEDENTE, nome, CPF, e-mail, produto, cedente e
  mês. As outras 9 (BLF-UNI0202 e BLH-UNI0201) não estão mais no relatório. 7 dívidas novas
  (outubro e novembro/2026). Telefone 1: 31 iguais, 85 vazios no template; das 95 diferenças,
  49 têm o telefone do template em outra posição. Modo B: 218 dívidas + 27 linhas cadastrais.
- **Endereço:** Rua Dom João VI, 1073 · PQ.DAS LARANJEIRAS · MANAUS/AM · 69054000, do template,
  salvo no cadastro local.

- **Template de 08/12/2026** (gerado do mesmo relatório): as 218 dívidas da saída estão todas
  nele, iguais em CEDENTE, nome, CPF, e-mail, produto e mês. A única diferença é o título 15557
  (BLK-UNI0203, venc. 05/08/2026), que o template cobra por R$ 740,00. O relatório mostra que
  ele foi pago em 06/08/2026 (R$ 755,04 de R$ 756,18 devidos), com resíduo de R$ 1,18.
  O responsável confirmou em 11/12/2026 que ele continua retido.

**Prazo conferido** na régua de 11/12/2026 (linha 145, "Adcon": extrajudicial 30).

## JARDINS DO BRASIL SUBCONDOMÍNIO RESIDENCIAL 06 - RESERVA JB — implementado em 11/12/2026

BBZ, relatórios próprios do subcondomínio (código 1116, "COND JARDINS DO BRASIL- SUB 6
RESERVA"): inadimplência XLSX e Relatório de Unidades em PDF. Caminho EXP04 (como Vila Nova
Leopoldina), porque o template não traz código easyCollector numérico: o CEDENTE termina em
"SUBCONDOMINIO RESIDENCIAL 06". Diferente do Abrolhos, não há vínculo por torre: todas as
unidades do relatório pertencem ao destino.

- **Identidade:** código 1116 + alias impresso, nas duas fontes.
- **Cadastro:** o PDF imprime o rótulo "CNPJ" partido em dois fragmentos ("C" + "NPJ:"); o
  leitor BBZ agora aceita o rótulo quando o texto a partir do fragmento começa com CNPJ, ainda
  na faixa do campo fiscal. Cadastro emitido em 18/06/2026.
- **Unidades (template):** A/B com letra final, `A/00705B` → `BLA-UNI0705B`; bloco 0
  `1116` → `BL00-UNI1116`; loja `LJ0003` → `BLLJ-UNILJ0003`; vaga `VG0068` → `VG0068` (sem
  prefixo de bloco). Sufixo `SUBCONDOMINIO RESIDENCIAL 06`. O codificador `bloco_tipo_unidade`
  ganhou dois campos explícitos: `letras_sufixo` (letras finais aceitas) e
  `sem_prefixo_bloco` (só para padrão literal).
- **Descrição:** política BBZ 1.5.0; `COTA MM/AAAA` da competência comprovada, sem o sufixo
  `- N` do template; 9 recibos sem cota usam a representação neutra pelo vencimento.
- **Prazo:** atraso estritamente superior a 31 dias, informado pelo responsável (a régua não
  estava acessível na implantação). Política CONFIRMADA e integração APROVADA (responsável,
  11/12/2026).
- **Comparação com o template de novembro** (data de referência 11/12/2026; o relatório não
  imprime data): 131 unidades, 351 recibos; 239 dívidas acima de 31 dias (R$ 264.138,47).
  195 das 278 dívidas do template saem iguais em CEDENTE, nome, CPF, produto, cedente e mês.
  As outras 83 não estão mais na fonte (72, entre elas 25 das vagas VG0068/VG0073, que hoje
  só têm outubro) ou têm hoje valor menor (11). 44 dívidas novas (32 de novembro).
  Telefones: em 106 das 109 diferenças o telefone do template está na saída em outra posição.
  Modo B: 239 dívidas + 112 linhas cadastrais.
- **Endereço:** Avenida Hilário Pereira de Souza, 492 · CENTRO · OSASCO/SP · 06010170, do
  template, salvo no cadastro local.

**Prazo conferido** na régua de 11/12/2026 (linha 198: extrajudicial 31).

**Pendente:** teste de importação controlada no easyCollector.

## CONDOMÍNIO IBIRAPUERA PARK - STUDIOS (VERTI) — implementado em 11/12/2026

Layout OMA (o mesmo do Parque Santa Mônica): inadimplência em XLSX e Relatório de Unidades
em PDF. Administradora VERTI (régua, linha 197, e template); família `oma`.

- **Subcondomínios do Ibirapuera Park:** os relatórios só diferem pelo nome em "Condomínio:"
  (`IBIRAPUERA PARK - STUDIOS`, `- RESIDENCIAL`, `- LOJAS`...). Cada um é um perfil próprio
  em `perfis.json` com o bloco `oma_subcondominio`:
  `nome_impresso` (texto exato da 2ª linha), `blocos_inadimplencia` (blocos aceitos) e
  `cadastro` (código e nome impressos no Relatório de Unidades), mais o perfil de saída
  (`bloco_tipo_unidade`) em `perfis_saida.json`. Incluir um novo subcondomínio não exige
  código: só esses dois perfis, a linha da régua e o endereço. Um nome sem perfil é recusado
  (`OMA_CONDOMINIO_NAO_CONFIGURADO`), nunca lido como outro subcondomínio. Atenção: na régua
  o RESIDENCIAL está como OMA (linha 132), não VERTI.
- **Identidade:** "Condomínio: IBIRAPUERA PARK - STUDIOS" na inadimplência; código 854 e
  "IBIRAPUERA PARK - STUDIO" no cadastro.
- **Unidades:** blocos `R` e `NR` textuais; `NR/000103` → `BLNR-UNI0103`, CEDENTE
  `BLNR-UNI0103-IBIRAPUERA PARK - STUDIOS` (template). Bloco fora do perfil bloqueia a leitura.
- **Devedor:** política OMA (nome idêntico ao do cadastro na mesma unidade e documento
  válido); nome com mais de um responsável e documento único retém o documento.
- **Descrição:** `COTA MM/AAAA - N` pelo mês do vencimento, como o template e o Parque Santa
  Mônica. Marcas J/A no número do recibo ficam no identificador, sem alterar elegibilidade.
- **Prazo:** atraso estritamente superior a 30 dias (régua, linha 197: extrajudicial 30).
- **Comparação com o template de novembro** (inadimplência de 08/12/2026): 31 unidades, 94
  recibos; 71 dívidas acima de 30 dias (R$ 70.477,32). As 65 dívidas do template saem iguais
  em CEDENTE, nome, produto, cedente e mês; 62 também em CPF e telefone. As 3 restantes
  (uma unidade) ficam sem CPF/contatos: o nome tem mais de um responsável para um só
  documento (retenção da política). 6 dívidas novas, todas com vencimento em 05/11/2026.
  Modo B: 71 dívidas + 23 linhas cadastrais.
- **Endereço:** Alameda Jauaperi, 163 · MOEMA · SÃO PAULO/SP · 04523030, do template, salvo
  no cadastro local. Divergência registrada: a inadimplência imprime "Avenida Agami 164" e o
  cadastro "AV AGAMI 174".

**Pendente:** homologação dos diagnósticos A/B pelo responsável e teste de importação
controlada no easyCollector.

## CONDOMÍNIO EDIFÍCIO GEORGE V RESIDENCE – ITAIM (ZANGARI) — implementado em 11/12/2026

ZANGARI, "Relação Analítica de Pendentes" em PDF (rodapé "Recibo do Inadimplência Zero"),
família `zangari_pdf`, leitor `zangari_pendentes_pdf_v1`.

- **Identidade:** código e nome impressos em todas as páginas ("Condomínio: 0634 - CONDOMÍNIO
  EDIFÍCIO GEORGE V - ITAIM"), conferidos com o perfil (código 634 da régua). Um arquivo
  desse relatório no campo de cadastro é recusado.
- **Leitura:** texto com colunas preservadas. Por unidade: cabeçalho do devedor (nome, A/C,
  CPF/CNPJ, locatário), endereço de correspondência, recibos com componentes e contatos.
  Somente valores originais (o relatório não traz multa nem juros). Cada recibo fecha pela
  soma dos componentes, cada unidade pelo total impresso; o rodapé confere a quantidade de
  unidades, o total geral e o total por tipo de pendência. Cabeçalho repetido na página
  seguinte continua a mesma unidade; recibo partido pela quebra de página é unido pelo número.
- **Marcas da legenda:** J (Jurídico) e AE (Acordo Extrajudicial) entram pelo prazo como os
  demais recibos (decisão do responsável, 11/12/2026); a marca fica em ressalva informativa
  por recibo.
- **Devedor:** nome, CPF/CNPJ e contatos do próprio relatório (sem cadastro complementar).
  A/C diferente do nome, locatário e endereço de correspondência ficam só como ressalvas
  informativas. Telefone: só a grafia do DDD explícito é normalizada (`11)`, `11 -`); número
  sem DDD fica com DDD vazio, sem completar dígitos.
- **Unidades:** Bloco `0`, unidade `00` + andar (3 dígitos) + apartamento (1 dígito):
  `000036` → `BL00-UNI0306`, CEDENTE `BL00-UNI0306-GEORGE V RESIDENCE - ITAIM`; `ATLANT` →
  `BL00-UNIATLANT` (template). Outras formas (ex.: `POWER2`) ficam com código provisório.
- **Descrição:** `COTA MM/AAAA - N` para recibo com "COTA ORD"; `EXTRA MM/AAAA - N` para o
  rateio do ar-condicionado sem cota; demais `COTA`. Mês do vencimento, numeração única por
  unidade (decisão do responsável, 11/12/2026).
- **Prazo:** atraso estritamente superior a 30 dias (régua, linha 204: extrajudicial 30).
- **Comparação com o template de 09/11/2026** (fonte emitida em 08/12/2026): 58 unidades, 121
  recibos, R$ 370.624,86, tudo reconciliado. 66 dívidas acima de 30 dias em 120 linhas. Das
  58 dívidas do template, 54 continuam na fonte e saem iguais em CEDENTE, nome, CPF, produto,
  cedente e mês; 53 das 54 seguem a regra COTA/EXTRA (1 rateio de ar-condicionado aparece
  como COTA no template). 4 dívidas do template (2 unidades) não estão mais na fonte; 12
  dívidas novas (10 com vencimento em novembro). Telefones: 30 iguais, 4 com 9º dígito só no
  template, 9 diferentes (relatório atual).
- **Endereço:** Rua Pedroso Alvarenga, 610 · ITAIM BIBI · SÃO PAULO/SP · 04531001, do
  template, salvo no cadastro local.

**Pendente:** homologação dos diagnósticos A/B pelo responsável; código da unidade `POWER2`
(ausente do template); teste de importação controlada no easyCollector.

## RESIDENCIAL PARQUE DOS RIOS I — implementado em 11/12/2026

Administração Solaris, relatórios do BRCondomínio em PDF ("Lista de Débitos" e "Lista de
Unidades Expandidas"), família `brcondominio_pdf`.

- **Identidade:** nome impresso no topo de todas as páginas, "CONDOMINIO RESIDENCIAL PARQUE DOS
  RIOS 1", mais subtítulo do relatório e rodapé do BRCondomínio (data de geração e páginas).
- **Lista de Débitos:** lida por posição (o texto corrido cola as colunas); descrição que
  continua nas linhas seguintes, inclusive na página seguinte, é unida ao título. Valor
  original, multa e juros separados; devido conferido (1 centavo de arredondamento da fonte
  fica informativo). Totais por unidade e geral: quantidade e valor exatos; encargos com
  tolerância de meio centavo por título. Título com data de pagamento bloqueia a leitura.
- **Devedor:** a lista não traz o nome. Nome, CPF, telefones (inclusive o campo Contato) e
  e-mails vêm da pessoa com tipo exatamente "Proprietário", quando única na unidade (decisão do
  responsável). Sem proprietário único, a unidade fica sem titular e as dívidas ficam retidas
  para revisão (regra geral de titular ausente), com alerta.
- **Unidades:** `T1302` → `BLT1-0302`, CEDENTE `BLT1-0302-1073` (template).
- **Descrição:** `COTA MM/AAAA - N` pelo mês do vencimento em todas as dívidas (decisão do
  responsável); o template mistura COTA/EXTRA sem seguir a natureza.
- **Prazo:** atraso estritamente superior a 60 dias (régua, linha 200: extrajudicial 60).
- **Comparação com o template de outubro** (fonte gerada em 09/12/2026, mesma data de
  referência): 636 títulos em 9 unidades, 634 acima de 60 dias (R$ 226.771,90). 577 iguais ao
  template em unidade, vencimento e valor, com código, nome, CPF, produto e cedente iguais em
  todos; 3 diferenças de mês são erros de digitação do template. As 24 dívidas restantes do
  template existem na fonte com a mesma unidade e vencimento, mas outro valor. Telefones e
  e-mails preenchidos onde o template os deixou vazios.
- **Endereço:** Avenida Ephigênio Salles, 750 · ALEIXO · MANAUS/AM · 69060020, do template (os
  relatórios não o imprimem), salvo no cadastro local.

**Pendente:** homologação dos diagnósticos A/B pelo responsável e teste de importação
controlada no easyCollector.

## RESIDENCIAL ELIZA MIRANDA – CONDOMÍNIO PERNAMBUCO — implementado em 11/12/2026

Administração Solaris. Inadimplência (`RELATORIO_INADIMPLENCIA`) e unidades
(`CMNY_REL_001_UNIDADES`) em XLSX, família `solaris_xlsx`.

- **Identidade:** nenhum dos relatórios traz o nome do condomínio. A fonte é aceita por hash
  homologado ou com o condomínio confirmado pelo usuário na tela; o nome do arquivo não é
  usado. Rodapé "N Item(ns)" e "Gerado em" conferidos.
- **Inadimplência:** uma linha por cobrança, sem número de recibo; identificador estável pelo
  conteúdo (unidade, vencimento, descrição, valor). VALOR é o original; juros, multa, correção
  e honorários ficam separados; ATUAL é conferido como soma.
- **Unidades:** `BB AP201` → `BLB-UNIAP201`; o bloco térreo `B` (AP001–AP007) também vira BLB,
  como no template. Colisão de códigos bloqueia a leitura.
- **Descrição:** `COTA MM/AAAA - N` pelo mês do vencimento (decisão do responsável).
- **Prazo:** atraso estritamente superior a 30 dias (régua, linha 193: extrajudicial 30).
- **Cadastro:** uma linha por unidade; nome, CPF/CNPJ, telefones e e-mails do cadastro, com a
  divergência de nome da inadimplência registrada como informativa. CPF no formato
  `999999999-99` é aceito com dígito verificador conferido. Telefone sem DDD explícito fica
  com DDD vazio.
- **Comparação com o template de novembro** (fontes geradas em 09/12/2026, ref. 09/12): 831
  cobranças, 768 acima de 30 dias (R$ 244.874,64 de valor original). 735 iguais ao template em unidade,
  vencimento e valor, com código, nome, CPF, e-mails, produto e mês iguais; 33 são de
  novembro (posteriores ao template) e 3 do template não constam mais da fonte. Em 108 a
  parcela `- N` difere só na ordem entre cobranças do mesmo vencimento (desempate por
  identificador estável). Telefones diferem do template, que juntou números e acrescentou
  DDD/nono dígito não presentes na fonte.
- **Produto:** `RESIDENCIAL ELIZA MIRANDA - CONDOMINIO PERNANBUCO`, grafado como no template.
- **Endereço:** AVENIDA BURITI, s/n · DISTRITO INDUSTRIAL I · MANAUS/AM · 69075000, como no
  template (decisão do responsável; o cadastro diz bairro Japiim), salvo no cadastro local.

**Pendente:** homologação dos diagnósticos A/B pelo responsável e teste de importação
controlada no easyCollector.

## ON MELO ALVES — implementado em 11/12/2026

Mesmo esquema do On Brooklin (família `bbz_exp04`): inadimplência XLSX BBZ e relatório de
unidades em PDF, ambos com código **1145** e nome "CONDOMINIO ON MELO ALVES" impressos.

- **Prazo:** atraso estritamente superior a 30 dias, campo Cobrança Extrajudicial da régua
  de 10/12/2026 (linha 139). Política marcada como confirmada para diagnóstico a pedido do
  responsável em 11/12/2026.
- **Identificação:** `BBZ`, `CONDOMINIO ON MELO ALVES`, `BL00-UNInnnn-ON MELO ALVES` (template).
- **Descrições:** política BBZ 1.3.0, `COTA MM/AAAA` sem o sufixo `- N` do template.
- **Comparação com o template de outubro/2026** (ref. 09/10/2026; o resultado é o mesmo em
  10/10): 57 dívidas geradas, R$ 46.162,19, todas presentes no template com código, nome,
  produto e mês iguais. As 17 dívidas restantes do template (12 unidades, vencimentos de
  06 a 09/2026) não constam do relatório financeiro recebido. CPF igual em 53 linhas; 4
  linhas (2 unidades) ficam sem CPF por conflito de titulares no cadastro (regra BBZ).
  E-mail igual em todas; em 4 linhas o telefone do template aparece em outra posição.
- **Endereço:** RUA MELO ALVES, 262 · CERQUEIRA CÉSAR · 01417010, igual no cadastro e no
  template, salvo no cadastro local de endereços.

**Pendente:** homologação dos diagnósticos A/B pelo responsável e teste de importação
controlada no easyCollector.

## NATTUR NOVA KLABIN — implementado em 11/12/2026

Administradora OMA. Inadimplência em XLSX no mesmo layout do Parque Santa Mônica (o leitor
OMA passou a aceitar os dois condomínios, cada um com seu formato de unidade); cadastro em
XLSX de 21 colunas, várias pessoas por unidade. Família `oma_nova_klabin`.

- **Identidade:** nome impresso em "Condomínio:" na inadimplência. O cadastro não tem título
  interno e só é aceito com a inadimplência do mesmo condomínio (ou por hash homologado).
- **Inadimplência:** recibos, totais por recibo, unidade e acumulado reconciliados. Posição
  de 09/12/2026: 29 unidades, 57 recibos.
- **Unidades:** `Bloco A - Unidade B00011` → `BLA-UNIB011` (template). Equivalência de blocos
  com o cadastro confirmada pelo responsável em 11/12/2026: **A = PRAÇA, B = AQUÁRIO**.
- **Descrição:** `COTA MM/AAAA - N` com mês/ano do vencimento, como no Parque Santa Mônica.
- **Prazo:** atraso estritamente superior a 30 dias (régua, linha 90: extrajudicial 30).
- **Contatos:** somente de Proprietário com nome idêntico ao responsável, na mesma unidade
  (decisão do responsável, 11/12/2026); inquilino nunca é usado; documentos distintos para o
  mesmo nome ou lista de responsáveis retêm a associação.
- **Comparação com o template de novembro** (fonte de dezembro, ref. 09/12/2026): 31 dívidas;
  22 das 30 do template continuam na fonte e conferem em código, nome e descrição (exceto
  um erro de digitação do template); 9 são novas. CPF igual em 12, preenchido em 8 que o
  template deixou vazias e retido em 2 (responsável sem proprietário de nome idêntico).
- **Endereço:** PCA PINHEIRO DA CUNHA, 207 · IPIRANGA · São Paulo/SP · 04275050, como na
  inadimplência e no cadastro (decisão do responsável; o template usava outro endereço),
  salvo no cadastro local de endereços.

**Pendente:** homologação dos diagnósticos A/B pelo responsável e teste de importação
controlada no easyCollector.
