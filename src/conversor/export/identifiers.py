"""Codificação de integração explícita; não muda a identidade ou a elegibilidade."""
import re
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from conversor.domain.base import Hash, Id, Modelo, Texto
from conversor.domain.canonical import Endereco, Unidade
from conversor.domain.forest_hill import complemento_unidade
from conversor.domain.oma import complemento_unidade as complemento_oma
from conversor.domain.vero_encanto import complemento_unidade as complemento_vero
from conversor.domain.itajuba import complemento_unidade as complemento_itajuba, TORRES as TORRES_ITAJUBA
from conversor.readers.text_support import ErroLeitura

POLITICA_ENDERECO_CONDOMINIO = 'endereco_condominio_prioritario@2'


def complemento_do_it(bloco: str, unidade: str) -> str:
    """Padrão do template Do It (outubro/2026): bloco 1 -> BL01-UNInnnn; loja do
    bloco 2 (LOJAnn) -> BLLJ-UNInnnn. Qualquer outro bloco/forma não é codificado."""
    if bloco == '1' and unidade.isascii() and unidade.isdigit():
        numero = unidade.lstrip('0') or '0'
        if len(numero) > 4:
            raise ValueError('UNIDADE_FORA_DA_LARGURA_DOCUMENTADA')
        return f'BL01-UNI{numero.zfill(4)}'
    if bloco == '2' and (m := re.fullmatch(r'LOJA([0-9]{1,4})', unidade)):
        return f'BLLJ-UNI{m[1].zfill(4)}'
    raise ValueError('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')


class EvidenciaCodificacao(Modelo):
    arquivo: Texto
    sha256: Hash
    aba: Texto
    celulas: dict[str, Texto]


class OrigemEnderecoUsuario(Modelo):
    tipo: Literal['configuracao_fornecida_pelo_usuario'] = 'configuracao_fornecida_pelo_usuario'
    registro_id: Id
    versao: Annotated[int, Field(strict=True, ge=1)]
    registrado_em: AwareDatetime
    sessao_sha256: Hash


class EnderecoPadrao(Modelo):
    endereco: Endereco
    evidencia: EvidenciaCodificacao | OrigemEnderecoUsuario

    @model_validator(mode='after')
    def endereco_explicito(self):
        if not self.endereco.logradouro.strip() or self.endereco.complemento:
            raise ValueError('ENDERECO_PADRAO_EXIGE_LOGRADOURO_SEM_COMPLEMENTO_DE_UNIDADE')
        return self


class FormatoTipoUnidade(Modelo):
    # Vazio só para unidade sem bloco impresso (ex.: Superlógica "numero_sem_bloco"); código vem do template.
    bloco_original: Annotated[str, Field(max_length=500)]
    tipo: Literal['numerica', 'literal']
    bloco_cedente: Texto
    bloco_complemento: Texto
    prefixo_cedente: str = ''
    prefixo_complemento: str = ''
    largura_cedente: Annotated[int, Field(strict=True, ge=1, le=12)] = 1
    largura_complemento: Annotated[int, Field(strict=True, ge=1, le=12)] = 1
    padrao_literal: Texto | None = None
    # Numérica com prefixo textual explícito na fonte (ex.: loja "LJ0001" -> 0001).
    # Só remove exatamente este prefixo; qualquer outra forma não é codificada.
    prefixo_original: str | None = None
    # Numérica com UMA letra final explícita na fonte (ex.: "00705B" -> 0705B); só as letras listadas.
    letras_sufixo: str | None = None
    # Com letras_sufixo: a letra final da fonte vai ANTES do número na saída ("00031A" -> A031, template do
    # Colors Alto da Lapa II - Liverpool); só a letra listada, nunca inferida.
    letra_antes_do_numero: bool = False
    # Com letras_sufixo: a letra final da fonte é o bloco da saída ("00007B" -> BLB-UNI0007, template do DALLAS, cujo
    # relatório imprime "Bloco 0"); exige bloco_cedente e bloco_complemento "LETRA" (marcador explícito). Só as
    # letras listadas; o bloco e a unidade originais continuam textuais no canônico.
    letra_como_bloco: bool = False
    # Saída sem "BL{bloco}-" (ex.: vaga "VG0068" no template); exige padrão literal.
    sem_prefixo_bloco: bool = False
    # Numérica com unidades textuais exatas no mesmo bloco (ex.: "ESTAC" no template), copiadas
    # sem largura; somente os textos listados, com a mesma grafia da fonte.
    literais_adicionais: tuple[str, ...] = ()
    # Bloco com nome próprio na fonte (ex.: "POÇOS DE CALDAS"): a saída repete exatamente o nome
    # original, em maiúsculas e com espaços simples; nenhuma abreviação ou equivalência é presumida.
    bloco_nominal: bool = False
    # Saída "BL-UNI####" (template sem código de bloco depois de "BL"): bloco de saída vazio declarado
    # explicitamente; exige bloco_cedente e bloco_complemento vazios e só vale para formato numérico.
    bloco_saida_vazio: bool = False

    @model_validator(mode='before')
    @classmethod
    def bloco_vazio_declarado(cls, dados):
        # Texto exige ao menos um caractere; o vazio só é aceito quando declarado (marcador interno trocado abaixo).
        if isinstance(dados, dict) and dados.get('bloco_saida_vazio') is True:
            dados = dict(dados)
            for campo in ('bloco_cedente', 'bloco_complemento'):
                if dados.get(campo) != '':
                    raise ValueError('BLOCO_DE_SAIDA_VAZIO_EXIGE_CAMPOS_VAZIOS')
                dados[campo] = '\x00'
        return dados

    @model_validator(mode='after')
    def formato_explicito(self):
        if self.bloco_saida_vazio:
            if self.tipo != 'numerica' or self.bloco_nominal:
                raise ValueError('BLOCO_DE_SAIDA_VAZIO_INCOMPATIVEL')
            object.__setattr__(self, 'bloco_cedente', '')
            object.__setattr__(self, 'bloco_complemento', '')
        elif '\x00' in (self.bloco_cedente, self.bloco_complemento):
            raise ValueError('BLOCO_DE_SAIDA_INVALIDO')
        if self.literais_adicionais and (self.tipo != 'numerica' or len(set(self.literais_adicionais)) != len(self.literais_adicionais)
                                         or any(not re.fullmatch(r'[A-Z][A-Z0-9]{0,11}', v) for v in self.literais_adicionais)):
            raise ValueError('LITERAIS_ADICIONAIS_INVALIDOS')
        if self.letras_sufixo is not None and (self.tipo != 'numerica' or not re.fullmatch(r'[A-Z]{1,26}', self.letras_sufixo)
                                               or len(set(self.letras_sufixo)) != len(self.letras_sufixo)):
            raise ValueError('LETRAS_SUFIXO_INVALIDAS')
        if self.letra_antes_do_numero and not self.letras_sufixo:
            raise ValueError('LETRA_ANTES_EXIGE_LETRAS_SUFIXO')
        if self.letra_como_bloco and (not self.letras_sufixo or self.letra_antes_do_numero or self.bloco_saida_vazio
                                      or self.sem_prefixo_bloco or self.bloco_nominal or self.literais_adicionais
                                      or (self.bloco_cedente, self.bloco_complemento) != ('LETRA', 'LETRA')):
            raise ValueError('LETRA_COMO_BLOCO_INCOMPATIVEL')
        if not self.letra_como_bloco and 'LETRA' in (self.bloco_cedente, self.bloco_complemento):
            raise ValueError('BLOCO_DE_SAIDA_INVALIDO')
        # Numérica sem "BL" só com prefixos de saída explícitos: com prefixo textual na fonte (ex.: "Casa 02" -> CASA02)
        # ou, para unidade só de dígitos, prefixo de saída em letras e nenhum outro modificador (ex.: "000002" -> UNI0002,
        # template do START JARDIM SUL). A exclusividade entre blocos sem "BL" é conferida no perfil.
        if self.sem_prefixo_bloco and self.tipo != 'literal' and not (
                self.tipo == 'numerica' and self.prefixo_cedente and self.prefixo_complemento and (
                    self.prefixo_original or (
                        re.fullmatch(r'[A-Z]{1,6}', self.prefixo_cedente) and re.fullmatch(r'[A-Z]{1,6}', self.prefixo_complemento)
                        and not (self.letras_sufixo or self.literais_adicionais or self.bloco_nominal
                                 or self.bloco_saida_vazio)))):
            raise ValueError('SEM_PREFIXO_DE_BLOCO_EXIGE_PADRAO_LITERAL')
        # Prefixo em maiúsculas ("LJ"), palavra em maiúsculas seguida de um espaço ("LOTE ") ou palavra capitalizada
        # seguida de um espaço ("Casa ").
        if self.prefixo_original is not None and (
                self.tipo != 'numerica' or not re.fullmatch(r'[A-Z]{1,6} ?|[A-Z][a-z]{1,5} ', self.prefixo_original)):
            raise ValueError('PREFIXO_ORIGINAL_INVALIDO')
        if self.tipo == 'literal':
            # Gramática finita: literais, larguras numéricas e classes de letras.
            # Hífen literal permitido (ex.: vaga "VE-[0-9]{2}"); fora de classe ele não tem significado especial.
            if not self.padrao_literal or not re.fullmatch(r'(?:[A-Z0-9-]+|\[0-9\]\{[1-9]\}|\[[A-Z]+\])+', self.padrao_literal):
                raise ValueError('PADRAO_LITERAL_DE_UNIDADE_INVALIDO')
        elif self.padrao_literal is not None:
            raise ValueError('PADRAO_LITERAL_INCOMPATIVEL')
        if self.bloco_nominal:
            if (self.tipo != 'numerica' or not re.fullmatch(r'[A-ZÀ-Ý]+(?: [A-ZÀ-Ý]+){0,4}', self.bloco_original)
                    or len(self.bloco_original) > 30
                    or self.bloco_cedente != self.bloco_original or self.bloco_complemento != self.bloco_original):
                raise ValueError('BLOCO_NOMINAL_DIFERENTE_DO_ORIGINAL')
        elif not self.bloco_saida_vazio and any(not re.fullmatch(r'[A-Z0-9]{1,6}', v) for v in (self.bloco_cedente, self.bloco_complemento)):
            raise ValueError('BLOCO_DE_SAIDA_INVALIDO')
        if any(not re.fullmatch(r'[A-Z]*', v) for v in (self.prefixo_cedente, self.prefixo_complemento)):
            raise ValueError('PREFIXO_DE_UNIDADE_INVALIDO')
        return self


class EquivalenciaUnidade(Modelo):
    """Grafia alternativa de UMA unidade na fonte financeira (ex.: "GO022X") declarada pelo responsável como a
    mesma unidade de grafia regular (ex.: "GO0022"); só lista explícita, nunca regra geral."""
    bloco_original: Annotated[str, Field(min_length=1, max_length=32)]
    unidade_fonte: Annotated[str, Field(min_length=1, max_length=32)]
    unidade_equivalente: Annotated[str, Field(min_length=1, max_length=32)]


class CodigoTabelado(Modelo):
    """Código de integração de UMA unidade copiado do template (easyCollector); chave literal da fonte."""
    bloco_original: Annotated[str, Field(max_length=32)]
    unidade_original: Annotated[str, Field(min_length=1, max_length=32)]
    # CEDENTE aceita minúsculas só por causa do sufixo copiado do template (ex.: "...-Splendore Valqueire II").
    cedente: Annotated[str, Field(pattern=r'^[A-Z0-9][A-Za-z0-9 -]{0,79}$')]
    complemento: Annotated[str, Field(pattern=r'^[A-Z0-9][A-Z0-9 -]{0,79}$')]


class PerfilIdentificadores(Modelo):
    id: Id
    versao: Texto
    uso: Literal['diagnostico_nao_operacional']
    administradora_id: Id
    condominio_id: Id
    nome_cedente: Texto
    produto: Texto
    largura_unidade: Annotated[int, Field(strict=True, ge=1, le=12)]
    torres: dict[str, str]
    evidencia: EvidenciaCodificacao
    codificador: Literal['torre_unidade', 'bloco_unidade_sufixo', 'unidade_sufixo', 'bloco_unidade_textual', 'bloco_tipo_unidade', 'forest_hill_documental', 'oma_documental', 'vero_documental', 'itajuba_documental', 'beach_parque_documental', 'do_it_documental', 'otac_wish_documental', 'solar_dunas_documental', 'nova_klabin_documental', 'eliza_miranda_documental', 'parque_dos_rios_documental', 'vila_nova_leopoldina_documental', 'george_v_documental', 'juliana_iii_documental', 'pablo_picasso_documental', 'mediterraneo_documental', 'soho_documental', 'via_alto_mapendi_documental', 'vila_borghese_documental', 'flamboyant_documental', 'square_ii_documental', 'tabela_documental'] = 'torre_unidade'
    formatos_unidade: tuple[FormatoTipoUnidade, ...] = ()
    # Só "tabela_documental": códigos sem regra derivável, um por unidade, como no template; unidade fora
    # da tabela não é codificada. Sem chaves nem códigos repetidos (colisão bloqueia o perfil).
    tabela_unidades: tuple[CodigoTabelado, ...] = ()
    # Só "bloco_tipo_unidade": unidades cujo template mais recente usa código legado (digitado fora do padrão),
    # preservado literalmente para não criar contrato novo na integração (decisão do responsável por condomínio).
    # A exceção vence o padrão só para a própria unidade; código legado igual ao de outra unidade bloqueia.
    excecoes_legadas: tuple[CodigoTabelado, ...] = ()
    sufixo_cedente: Texto | None = None
    # Só "bloco_tipo_unidade": CEDENTE igual ao complemento, sem "-{sufixo}" (ex.: "I000101" no template).
    cedente_sem_sufixo: bool = False
    # Só "unidade_sufixo" sem torres: código literal de bloco do template quando a fonte não tem bloco
    # (ex.: "BL00-UNI0032" do template LELLO para a unidade "000032"); nunca vem da fonte nem de outro bloco.
    bloco_literal_sem_bloco: Texto | None = None
    # 'natureza_bbz_ou_vencimento': cota comprovada pelo histórico BBZ prevalece;
    # recibo com descrição neutra usa mês/ano do vencimento só como apresentação
    # (competência continua ausente; identificador e alertas ficam na auditoria).
    # 'competencia_cond_ou_vencimento': competência única explícita em "COND. MÊS/AAAA"
    # do próprio recibo; sem ela, mês/ano do vencimento só como apresentação.
    # 'natureza_c21_competencia': boleto Condomínio21 com uma única "COTA CONDOMÍNIAL" ou um único
    # componente "ACORDO (nn/nn)" -> natureza impressa sem acentos + "(MM/AAAA)" do Mês Ref; outra
    # composição usa "COTA MM/AAAA" da competência comprovada.
    # 'natureza_c21_logo_competencia': carta da LOGO -> "COTA MM/AAAA" com "TAXA CONDOMINIAL", natureza única
    # impressa + "(MM/AAAA)" do Mês Ref; outra composição "COTA MM/AAAA" (condominio21_rotulo.rotulo_logo).
    # 'natureza_c21_impressa': boleto Condomínio21 de natureza única -> natureza impressa literal, sem sufixo
    # (ex.: "Taxa de Condomínio (13/16)", template do Parque Monte Olimpo); outra composição "COTA MM/AAAA".
    # 'natureza_multa_vencimento': recibo só de multas -> "MULTA MM/AAAA - N"; demais -> "COTA MM/AAAA - N";
    # mês do vencimento só como apresentação (domain/natureza_multa.py).
    rotulo_divida: Literal['competencia_ou_identificador', 'vencimento_apresentacao',
                           'natureza_bbz_ou_vencimento', 'competencia_cond_ou_vencimento',
                           'natureza_george_v_vencimento', 'natureza_c21_competencia',
                           'natureza_c21_logo_competencia', 'natureza_multa_vencimento',
                           'natureza_c21_impressa'] = 'competencia_ou_identificador'
    endereco_padrao: EnderecoPadrao | None = None
    tratamento_unidade_numerica: Literal['preservar', 'largura_comprovada'] = 'preservar'
    # Só "natureza_bbz_ou_vencimento": acrescenta " - N" (número da dívida incluída na unidade) ao rótulo BBZ,
    # como no template do condomínio (decisão do responsável por condomínio).
    sufixo_parcela_bbz: bool = False
    # Só "vencimento_apresentacao", "natureza_multa_vencimento" e "competencia_ou_identificador" (competência
    # comprovada, ex.: Edifício Bougainville): False omite " - N" do rótulo quando o template do condomínio não numera
    # (decisão do responsável por condomínio; NU_PARCELA continua numerada).
    sufixo_parcela_vencimento: bool = True
    # Só "bloco_tipo_unidade": grafias alternativas declaradas da mesma unidade (sem colisão nem cadeia).
    unidades_equivalentes: tuple[EquivalenciaUnidade, ...] = ()

    @model_validator(mode='after')
    def mapa_explicito(self):
        if self.bloco_literal_sem_bloco is not None and (
                self.codificador != 'unidade_sufixo' or self.torres
                or not re.fullmatch(r'[A-Z0-9]{1,6}', self.bloco_literal_sem_bloco)):
            raise ValueError('BLOCO_LITERAL_SEM_BLOCO_INVALIDO')
        if self.sufixo_parcela_bbz and self.rotulo_divida != 'natureza_bbz_ou_vencimento':
            raise ValueError('SUFIXO_PARCELA_BBZ_INCOMPATIVEL')
        if not self.sufixo_parcela_vencimento and self.rotulo_divida not in (
                'vencimento_apresentacao', 'natureza_multa_vencimento', 'competencia_ou_identificador'):
            raise ValueError('SUFIXO_PARCELA_VENCIMENTO_INCOMPATIVEL')
        if self.unidades_equivalentes:
            fontes = [(e.bloco_original, e.unidade_fonte) for e in self.unidades_equivalentes]
            destinos = {(e.bloco_original, e.unidade_equivalente) for e in self.unidades_equivalentes}
            if (self.codificador != 'bloco_tipo_unidade' or len(set(fontes)) != len(fontes)
                    or len(destinos) != len(fontes) or set(fontes) & destinos
                    or any(e.unidade_fonte == e.unidade_equivalente for e in self.unidades_equivalentes)):
                raise ValueError('EQUIVALENCIA_DE_UNIDADE_AMBIGUA')
        if self.excecoes_legadas:
            chaves = [(c.bloco_original, c.unidade_original) for c in self.excecoes_legadas]
            if (self.codificador != 'bloco_tipo_unidade' or len(set(chaves)) != len(chaves)
                    or len({c.cedente for c in self.excecoes_legadas}) != len(chaves)
                    or len({c.complemento for c in self.excecoes_legadas}) != len(chaves)):
                raise ValueError('EXCECOES_LEGADAS_AMBIGUAS_OU_COM_COLISAO')
        if (self.codificador == 'tabela_documental') != bool(self.tabela_unidades):
            raise ValueError('TABELA_DOCUMENTAL_INCOMPATIVEL')
        if self.codificador == 'tabela_documental':
            chaves = [(c.bloco_original, c.unidade_original) for c in self.tabela_unidades]
            if (self.torres or self.formatos_unidade or self.sufixo_cedente is not None or self.cedente_sem_sufixo
                    or len(set(chaves)) != len(chaves)
                    or len({c.cedente for c in self.tabela_unidades}) != len(chaves)
                    or len({c.complemento for c in self.tabela_unidades}) != len(chaves)):
                raise ValueError('TABELA_DOCUMENTAL_AMBIGUA_OU_COM_COLISAO')
            return self
        if (self.rotulo_divida == 'natureza_george_v_vencimento') != (self.codificador == 'george_v_documental'):
            raise ValueError('ROTULO_GEORGE_V_EXCLUSIVO_DO_PERFIL_DOCUMENTAL')
        if self.codificador == 'vero_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'DI 31 I – VERO ENCANTO'
                    or self.condominio_id != 'condominio_vero_encanto' or self.administradora_id != 'lello_2'
                    or self.largura_unidade != 4):
                raise ValueError('VERO_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'itajuba_documental':
            if (self.torres!=TORRES_ITAJUBA or self.formatos_unidade or self.sufixo_cedente!='CONDOMINIO ITAJUBA'
                    or self.administradora_id!='bn_planner' or self.condominio_id!='condominio_itajuba' or self.largura_unidade!=4):
                raise ValueError('ITAJUBA_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'beach_parque_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'TERRAÇO BEACH PARQUE'
                    or self.condominio_id != 'condominio_terraco_beach_parque' or self.administradora_id != 'habitacional'):
                raise ValueError('BPQ_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'oma_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'PARQUE SANTA MONICA'
                    or self.condominio_id != 'condominio_parque_santa_monica' or self.administradora_id != 'oma'):
                raise ValueError('OMA_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'vila_nova_leopoldina_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != '156'
                    or self.condominio_id != 'cond_exp04_vila_nova_leopoldina_i' or self.administradora_id != 'adm_adcip'
                    or self.largura_unidade != 4):
                raise ValueError('VILA_NOVA_LEOPOLDINA_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'george_v_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'GEORGE V RESIDENCE - ITAIM'
                    or self.condominio_id != 'cond_zangari_george_v_itaim' or self.administradora_id != 'adm_zangari'
                    or self.largura_unidade != 4):
                raise ValueError('GEORGE_V_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'pablo_picasso_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != '1358'
                    or self.condominio_id != 'condominio_residencial_pablo_picasso' or self.administradora_id != 'adm_conac'
                    or self.largura_unidade != 4):
                raise ValueError('PABLO_PICASSO_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'mediterraneo_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'MEDITERRÂNEO'
                    or self.condominio_id != 'cond_propstarter_mediterraneo' or self.administradora_id != 'adm_propstarter'
                    or self.largura_unidade != 4):
                raise ValueError('MEDITERRANEO_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'via_alto_mapendi_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'VIA ALTO MAPENDI 2'
                    or self.condominio_id != 'cond_bcf_via_alto_mapendi_2' or self.administradora_id != 'adm_bcf'
                    or self.largura_unidade != 4):
                raise ValueError('VIA_ALTO_MAPENDI_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'vila_borghese_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'CONDOMINIO EDIFICIO VILA BORGHESE'
                    or self.condominio_id != 'cond_concisa_vila_borghese' or self.administradora_id != 'adm_concisa'
                    or self.largura_unidade != 4):
                raise ValueError('VILA_BORGHESE_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'square_ii_documental':
            # CEDENTE numérico do template LELLO: unidade (6 dígitos) + unidade com 7 dígitos + sufixo "460".
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != '460' or self.tabela_unidades
                    or self.excecoes_legadas or self.condominio_id != 'cond_lello_square_ii'
                    or self.administradora_id != 'lello' or self.largura_unidade != 4):
                raise ValueError('SQUARE_II_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'flamboyant_documental':
            # CEDENTE igual ao COMPLEMENTO, sem sufixo, como nos templates BBZ2 do condomínio.
            if (self.torres or self.formatos_unidade or self.sufixo_cedente is not None or self.tabela_unidades
                    or self.condominio_id != 'cond_exp04_residencial_flamboyant' or self.administradora_id != 'adm_bbz'
                    or self.largura_unidade != 4):
                raise ValueError('FLAMBOYANT_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'soho_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'CONDOMINIO SOHO RESIDENCE'
                    or self.condominio_id != 'cond_cipa_soho_residence' or self.administradora_id != 'adm_cipa'
                    or self.largura_unidade != 4):
                raise ValueError('SOHO_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'juliana_iii_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'RESIDENCIAL JULIANA III'
                    or self.condominio_id != 'condominio_juliana_iii_2_etapa' or self.administradora_id != 'adm_adicon'
                    or self.largura_unidade != 4):
                raise ValueError('JULIANA_III_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'parque_dos_rios_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != '1073'
                    or self.condominio_id != 'condominio_parque_dos_rios_i' or self.administradora_id != 'solaris'
                    or self.largura_unidade != 4):
                raise ValueError('PARQUE_DOS_RIOS_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'eliza_miranda_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'PERNAMBUCO RESIDENCIAL ELIZAMIRANDA'
                    or self.condominio_id != 'condominio_eliza_miranda_pernambuco' or self.administradora_id != 'solaris'
                    or self.largura_unidade != 4):
                raise ValueError('ELIZA_MIRANDA_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'nova_klabin_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'NATTUR NOVA KLABIN'
                    or self.condominio_id != 'condominio_nattur_nova_klabin' or self.administradora_id != 'oma'
                    or self.largura_unidade != 4):
                raise ValueError('NOVA_KLABIN_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'solar_dunas_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != '1060'
                    or self.condominio_id != 'condominio_solar_das_dunas' or self.administradora_id != 'grupo_solucao_2'
                    or self.largura_unidade != 4):
                raise ValueError('SOLAR_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'otac_wish_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'CONDOMINIO WISH PASSEIO CASTANHEIRAS'
                    or self.condominio_id != 'condominio_wish_passeio_castanheiras' or self.administradora_id != 'otac'
                    or self.largura_unidade != 4):
                raise ValueError('WISH_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'do_it_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'CONDOMINIO DO IT PINHEIROS'
                    or self.condominio_id != 'cond_exp04_do_it_pinheiros' or self.administradora_id != 'adm_graiche'
                    or self.largura_unidade != 4):
                raise ValueError('DOIT_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.codificador == 'forest_hill_documental':
            if (self.torres or self.formatos_unidade or self.sufixo_cedente != 'CONDOMINIO RESIDENCIAL FOREST HILL'
                    or self.condominio_id != 'condominio_forest_hill' or self.administradora_id != 'auto_gestao'):
                raise ValueError('FOREST_HILL_PERFIL_DOCUMENTAL_INCOMPATIVEL')
            return self
        if self.cedente_sem_sufixo and (self.codificador != 'bloco_tipo_unidade' or self.sufixo_cedente is not None):
            raise ValueError('CEDENTE_SEM_SUFIXO_INCOMPATIVEL')
        if self.codificador == 'bloco_tipo_unidade':
            if self.torres or not (self.sufixo_cedente or self.cedente_sem_sufixo) or not self.formatos_unidade:
                raise ValueError('FORMATOS_DE_UNIDADE_AMBIGUOS_OU_INCOMPLETOS')
            # Sem "BL", o bloco some da saída: numéricos sem "BL" de blocos distintos precisam de prefixos de saída
            # exclusivos (dois blocos "UNI0002" colidiriam).
            sem_bl = [f for f in self.formatos_unidade if f.sem_prefixo_bloco and f.tipo == 'numerica']
            if (len({f.prefixo_cedente for f in sem_bl}) != len(sem_bl)
                    or len({f.prefixo_complemento for f in sem_bl}) != len(sem_bl)):
                raise ValueError('SEM_PREFIXO_DE_BLOCO_AMBIGUO')
            for bloco in {f.bloco_original for f in self.formatos_unidade}:
                mesmos = [f for f in self.formatos_unidade if f.bloco_original == bloco]
                # Vários formatos no mesmo bloco só quando exclusivos: no máximo um numérico e literais distintos
                # que exigem letra fixa (ex.: apartamento "0101" e vaga "VE-01" sem bloco impresso).
                literais = [f.padrao_literal for f in mesmos if f.tipo == 'literal']
                numericos = [f for f in mesmos if f.tipo == 'numerica']
                # Vários numéricos só com prefixos textuais explícitos e exclusivos na fonte e na saída
                # (ex.: "Loja 3" -> UNILJ03 e "Sala 2" -> UNISL02). Admite-se também UM numérico sem prefixo
                # (unidade só com dígitos, ex.: "000210") ao lado de prefixados por letras (ex.: vaga "VG051M"):
                # a unidade só de dígitos nunca começa por letra, e a saída do prefixado tem prefixo próprio.
                com_prefixo = [f for f in numericos if f.prefixo_original]
                sem_prefixo = [f for f in numericos if not f.prefixo_original]
                prefixados = (len(sem_prefixo) <= 1
                              and (not sem_prefixo or (not sem_prefixo[0].letras_sufixo and not sem_prefixo[0].literais_adicionais
                                                       and all(re.fullmatch(r'[A-Z]+', f.prefixo_original) for f in com_prefixo)))
                              and not any(a is not b and a.prefixo_original.startswith(b.prefixo_original)
                                          for a in com_prefixo for b in com_prefixo)
                              and len({f.prefixo_cedente for f in numericos}) == len(numericos)
                              and len({f.prefixo_complemento for f in numericos}) == len(numericos))
                # Blocos de saída distintos evitam colisão entre o numérico e os literais do mesmo bloco.
                if len(mesmos) > 1 and ((len(numericos) > 1 and not prefixados) or len(set(literais)) != len(literais)
                        or len({f.bloco_cedente for f in mesmos if f.tipo == 'numerica'}
                               & {f.bloco_cedente for f in mesmos if f.tipo == 'literal'})
                        or any(not re.search(r'[A-Z]', re.sub(r'\[[^\]]*\](?:\{[0-9]\})?', '', p)) for p in literais)):
                    raise ValueError('FORMATOS_DE_UNIDADE_AMBIGUOS_OU_INCOMPLETOS')
            if self.cedente_sem_sufixo and any(f.bloco_cedente != f.bloco_complemento or
                                               f.prefixo_cedente != f.prefixo_complemento or
                                               f.largura_cedente != f.largura_complemento for f in self.formatos_unidade):
                # Sem sufixo, CEDENTE e COMPLEMENTO são o mesmo código.
                raise ValueError('CEDENTE_SEM_SUFIXO_INCOMPATIVEL')
            return self
        if self.formatos_unidade:
            raise ValueError('FORMATOS_DE_UNIDADE_INCOMPATIVEIS')
        if self.codificador == 'bloco_unidade_textual':
            if self.torres or self.sufixo_cedente is not None:
                raise ValueError('CODIFICACAO_TEXTUAL_NAO_PRESUME_EQUIVALENCIA_DE_BLOCOS')
            return self
        if self.codificador == 'unidade_sufixo' and not self.torres:
            if self.sufixo_cedente is None:
                raise ValueError('SUFIXO_INCOMPATIVEL_COM_CODIFICADOR')
            return self
        codigo = r'[0-9]{1,6}' if self.codificador == 'torre_unidade' else r'[A-Z0-9]{1,6}'
        if not self.torres or any(not k or k != k.strip().upper() or
                                 not re.fullmatch(codigo, v) for k, v in self.torres.items()):
            raise ValueError('MAPEAMENTO_DE_TORRES_INVALIDO')
        if len(set(self.torres.values())) != len(self.torres):
            raise ValueError('CODIGOS_DE_TORRES_CONFLITANTES')
        if (self.codificador in ('bloco_unidade_sufixo','unidade_sufixo')) != (self.sufixo_cedente is not None):
            raise ValueError('SUFIXO_INCOMPATIVEL_COM_CODIFICADOR')
        return self

    def codificar(self, unidade: Unidade, *, administradora_id: str) -> tuple[str, str]:
        if (administradora_id, unidade.administradora_id, unidade.condominio_id) != (
                self.administradora_id, self.administradora_id, self.condominio_id):
            raise ErroLeitura('PERFIL_IDENTIFICADORES_DE_OUTRO_CONDOMINIO')
        if self.codificador == 'vero_documental':
            try:
                complemento = complemento_vero(unidade.bloco_original,unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'itajuba_documental':
            try:complemento=complemento_itajuba(unidade.bloco_original,unidade.unidade_original)
            except ValueError:raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')from None
            return f'{complemento}-{self.sufixo_cedente}',complemento
        if self.codificador == 'beach_parque_documental':
            from conversor.domain.beach_parque import complemento_unidade as complemento_bpq
            try:
                complemento = complemento_bpq(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'oma_documental':
            try:
                complemento = complemento_oma(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'vila_nova_leopoldina_documental':
            from conversor.domain.vila_nova_leopoldina import codigos as codigos_vnl
            try:
                return codigos_vnl(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
        if self.codificador == 'george_v_documental':
            from conversor.domain.george_v import complemento_unidade as complemento_gv
            try:
                complemento = complemento_gv(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'pablo_picasso_documental':
            from conversor.domain.pablo_picasso import complemento_unidade as complemento_pp
            try:
                complemento = complemento_pp(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'mediterraneo_documental':
            from conversor.domain.mediterraneo import complemento_unidade as complemento_md
            try:
                complemento = complemento_md(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'vila_borghese_documental':
            from conversor.domain.vila_borghese import complemento_unidade as complemento_vila_borghese
            try:
                complemento = complemento_vila_borghese(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'via_alto_mapendi_documental':
            from conversor.domain.via_alto_mapendi import complemento_unidade as complemento_via_alto
            try:
                complemento = complemento_via_alto(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'square_ii_documental':
            codigo = unidade.unidade_original
            if unidade.bloco_original != '' or not re.fullmatch(r'[0-9]{6}', codigo):
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
            numero = codigo.lstrip('0') or '0'
            if len(numero) > self.largura_unidade:
                raise ErroLeitura('UNIDADE_FORA_DA_LARGURA_DOCUMENTADA')
            return f'{codigo}{codigo.zfill(7)}{self.sufixo_cedente}', f'BL00-UNI{numero.zfill(self.largura_unidade)}'
        if self.codificador == 'flamboyant_documental':
            from conversor.domain.flamboyant import complemento_unidade as complemento_flamboyant
            try:
                complemento = complemento_flamboyant(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return complemento, complemento
        if self.codificador == 'soho_documental':
            from conversor.domain.soho import complemento_unidade as complemento_soho
            try:
                complemento = complemento_soho(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'juliana_iii_documental':
            from conversor.domain.juliana_iii import complemento_unidade as complemento_jl
            try:
                complemento = complemento_jl(unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'parque_dos_rios_documental':
            from conversor.domain.parque_dos_rios import complemento_unidade as complemento_pr
            try:
                complemento = complemento_pr(unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'eliza_miranda_documental':
            from conversor.domain.eliza_miranda import complemento_unidade as complemento_em
            try:
                complemento = complemento_em(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'nova_klabin_documental':
            from conversor.domain.nova_klabin import complemento_unidade as complemento_nk
            try:
                complemento = complemento_nk(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'solar_dunas_documental':
            from conversor.domain.solar_dunas import complemento_unidade as complemento_solar
            try:
                complemento = complemento_solar(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'otac_wish_documental':
            from conversor.domain.otac_wish import complemento_unidade as complemento_wish
            try:
                complemento = complemento_wish(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'do_it_documental':
            try:
                complemento = complemento_do_it(unidade.bloco_original, unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'tabela_documental':
            codigo = next((c for c in self.tabela_unidades if (c.bloco_original, c.unidade_original) ==
                           (unidade.bloco_original, unidade.unidade_original)), None)
            if codigo is None:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
            return codigo.cedente, codigo.complemento
        if self.codificador == 'forest_hill_documental':
            if unidade.bloco_original != '':
                raise ErroLeitura('FOREST_HILL_BLOCO_NAO_DOCUMENTADO')
            try:
                complemento = complemento_unidade(unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'bloco_tipo_unidade' and self.excecoes_legadas:
            legado = next((c for c in self.excecoes_legadas if (c.bloco_original, c.unidade_original) ==
                           (unidade.bloco_original, unidade.unidade_original)), None)
            if legado is not None:
                return legado.cedente, legado.complemento
            codigos = self.model_copy(update={'excecoes_legadas': ()}).codificar(unidade, administradora_id=administradora_id)
            if any(c.cedente == codigos[0] or c.complemento == codigos[1] for c in self.excecoes_legadas):
                raise ErroLeitura('COLISAO_COM_CODIGO_LEGADO')
            return codigos
        if self.codificador == 'bloco_tipo_unidade':
            mesmos = [f for f in self.formatos_unidade if f.bloco_original == unidade.bloco_original]
            if not mesmos:
                raise ErroLeitura('TORRE_SEM_MAPEAMENTO_DOCUMENTAL')
            numero = unidade.unidade_original
            numero = next((e.unidade_equivalente for e in self.unidades_equivalentes
                           if (e.bloco_original, e.unidade_fonte) == (unidade.bloco_original, numero)), numero)
            formato = mesmos[0]
            if len(mesmos) > 1:
                # Literal que casa exatamente vence; senão, o numérico do bloco (se houver); nunca dois literais.
                casados = [f for f in mesmos if f.tipo == 'literal' and re.fullmatch(f.padrao_literal, numero)]
                numericos = [f for f in mesmos if f.tipo == 'numerica']
                # Vários numéricos no bloco: o prefixo textual explícito da fonte decide ("Loja 3" x "Sala 2").
                com_prefixo = [f for f in numericos if f.prefixo_original and numero.startswith(f.prefixo_original)]
                if len(com_prefixo) > 1:
                    raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
                # Sem prefixo casado, só o numérico sem prefixo (se houver) pode codificar.
                numericos = com_prefixo or [f for f in numericos if not f.prefixo_original]
                if len(casados) > 1 or (not casados and not numericos):
                    raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
                formato = casados[0] if casados else numericos[0]
            if formato.tipo == 'numerica' and numero in formato.literais_adicionais:
                if self.cedente_sem_sufixo:
                    raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
                return (f'BL{formato.bloco_cedente}-{formato.prefixo_cedente}{numero}-{self.sufixo_cedente}',
                        f'BL{formato.bloco_complemento}-{formato.prefixo_complemento}{numero}')
            if formato.tipo == 'numerica' and formato.prefixo_original:
                if not numero.startswith(formato.prefixo_original):
                    raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
                numero = numero[len(formato.prefixo_original):]
            letra = ''
            if formato.tipo == 'numerica' and formato.letras_sufixo:
                if not numero or numero[-1] not in formato.letras_sufixo:
                    raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
                numero, letra = numero[:-1], numero[-1]
            if formato.tipo == 'numerica':
                if not numero.isascii() or not numero.isdigit():
                    raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
                cedente = (numero.lstrip('0') or '0').zfill(formato.largura_cedente)
                complemento = (numero.lstrip('0') or '0').zfill(formato.largura_complemento)
                if len(cedente) > formato.largura_cedente:
                    raise ErroLeitura('UNIDADE_FORA_DA_LARGURA_DOCUMENTADA')
                if formato.letra_como_bloco:
                    sufixo = '' if self.cedente_sem_sufixo else f'-{self.sufixo_cedente}'
                    return (f'BL{letra}-{formato.prefixo_cedente}{cedente}{sufixo}',
                            f'BL{letra}-{formato.prefixo_complemento}{complemento}')
                if formato.letra_antes_do_numero:
                    cedente, complemento = letra + cedente, letra + complemento
                else:
                    cedente, complemento = cedente + letra, complemento + letra
            else:
                if not re.fullmatch(formato.padrao_literal, numero):
                    raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
                cedente = complemento = numero
            sufixo = '' if self.cedente_sem_sufixo else f'-{self.sufixo_cedente}'
            if formato.sem_prefixo_bloco:
                return (f'{formato.prefixo_cedente}{cedente}{sufixo}',
                        f'{formato.prefixo_complemento}{complemento}')
            return (f'BL{formato.bloco_cedente}-{formato.prefixo_cedente}{cedente}{sufixo}',
                    f'BL{formato.bloco_complemento}-{formato.prefixo_complemento}{complemento}')
        if self.codificador == 'bloco_unidade_textual':
            bloco,numero=unidade.bloco_original,unidade.unidade_original
            if any(not v or v!=v.strip()or any(c.isspace()or not c.isprintable()for c in v)for v in (bloco,numero)):
                raise ErroLeitura('IDENTIFICADOR_TEXTUAL_AMBIGUO')
            if self.tratamento_unidade_numerica=='largura_comprovada'and numero.isascii()and numero.isdigit():
                numero=(numero.lstrip('0')or'0').zfill(self.largura_unidade)
                if len(numero)>self.largura_unidade:
                    raise ErroLeitura('UNIDADE_FORA_DA_LARGURA_DOCUMENTADA')
            # Não usa a chave normalizada nem converte códigos originais para int.
            identificador=f'Bloc{bloco}-Uni{numero}'
            return identificador,identificador
        sem_bloco = self.codificador == 'unidade_sufixo' and not self.torres and unidade.bloco_original == ''
        if not sem_bloco and unidade.bloco_original not in self.torres:
            raise ErroLeitura('TORRE_SEM_MAPEAMENTO_DOCUMENTAL')
        numero = unidade.unidade_original
        if not numero.isascii() or not numero.isdigit():
            raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
        numero = (numero.lstrip('0') or '0').zfill(self.largura_unidade)
        if len(numero) > self.largura_unidade:
            raise ErroLeitura('UNIDADE_FORA_DA_LARGURA_DOCUMENTADA')
        if self.codificador == 'unidade_sufixo':
            complemento=f'BL{self.bloco_literal_sem_bloco or ""}-UNI{numero}'
            return f'{complemento}-{self.sufixo_cedente}',complemento
        torre = self.torres[unidade.bloco_original]
        if self.codificador == 'bloco_unidade_sufixo':
            complemento = f'BL{torre}-UNI{numero}'
            return f'{complemento}-{self.sufixo_cedente}', complemento
        return torre + numero, f'UNI{numero}-BL{torre}'

    def preencher_endereco(self, atual: Endereco) -> tuple[Endereco, str]:
        return preencher_endereco(atual, self.endereco_padrao)


def preencher_endereco(atual: Endereco, padrao: EnderecoPadrao | None) -> tuple[Endereco, str]:
    if padrao is None:
        return atual, 'sem_endereco_configurado'
    # Decisão explícita: endereço do edifício prevalece no XLSX inteiro.
    # Não completar campos vazios com outro endereço; a fonte fica no canônico.
    return padrao.endereco.model_copy(update={'complemento': atual.complemento}), 'endereco_explicito_configurado'


def selecionar_perfil(dados, *, administradora_id, condominio_id):
    perfis = [PerfilIdentificadores.model_validate(p) for p in dados]
    chaves = [(p.administradora_id, p.condominio_id) for p in perfis]
    if len(set(chaves)) != len(chaves):
        raise ErroLeitura('PERFIL_IDENTIFICADORES_AMBIGUO')
    return next((p for p in perfis if (p.administradora_id, p.condominio_id) ==
                 (administradora_id, condominio_id)), None)


def registrar_codigo_integracao(vistos, codigo, unidade_id, origem=None):
    """Uma representação não pode fundir unidades distintas após codificação."""
    if codigo in vistos and vistos[codigo]!=unidade_id:
        raise ErroLeitura('CEDENTE_AMBIGUO_APOS_CODIFICACAO',
            pagina=origem.pagina if origem else None,linha=origem.linha if origem else None)
    vistos[codigo]=unidade_id
