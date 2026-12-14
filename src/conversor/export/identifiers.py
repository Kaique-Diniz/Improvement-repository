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
    bloco_original: Texto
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
    # Saída sem "BL{bloco}-" (ex.: vaga "VG0068" no template); exige padrão literal.
    sem_prefixo_bloco: bool = False
    # Numérica com unidades textuais exatas no mesmo bloco (ex.: "ESTAC" no template), copiadas
    # sem largura; somente os textos listados, com a mesma grafia da fonte.
    literais_adicionais: tuple[str, ...] = ()

    @model_validator(mode='after')
    def formato_explicito(self):
        if self.literais_adicionais and (self.tipo != 'numerica' or len(set(self.literais_adicionais)) != len(self.literais_adicionais)
                                         or any(not re.fullmatch(r'[A-Z][A-Z0-9]{0,11}', v) for v in self.literais_adicionais)):
            raise ValueError('LITERAIS_ADICIONAIS_INVALIDOS')
        if self.letras_sufixo is not None and (self.tipo != 'numerica' or not re.fullmatch(r'[A-Z]{1,26}', self.letras_sufixo)
                                               or len(set(self.letras_sufixo)) != len(self.letras_sufixo)):
            raise ValueError('LETRAS_SUFIXO_INVALIDAS')
        if self.sem_prefixo_bloco and self.tipo != 'literal':
            raise ValueError('SEM_PREFIXO_DE_BLOCO_EXIGE_PADRAO_LITERAL')
        if self.prefixo_original is not None and (
                self.tipo != 'numerica' or not re.fullmatch(r'[A-Z]{1,6}', self.prefixo_original)):
            raise ValueError('PREFIXO_ORIGINAL_INVALIDO')
        if self.tipo == 'literal':
            # Gramática finita: literais, larguras numéricas e classes de letras.
            if not self.padrao_literal or not re.fullmatch(r'(?:[A-Z0-9]+|\[0-9\]\{[1-9]\}|\[[A-Z]+\])+', self.padrao_literal):
                raise ValueError('PADRAO_LITERAL_DE_UNIDADE_INVALIDO')
        elif self.padrao_literal is not None:
            raise ValueError('PADRAO_LITERAL_INCOMPATIVEL')
        if any(not re.fullmatch(r'[A-Z0-9]{1,6}', v) for v in (self.bloco_cedente, self.bloco_complemento)):
            raise ValueError('BLOCO_DE_SAIDA_INVALIDO')
        if any(not re.fullmatch(r'[A-Z]*', v) for v in (self.prefixo_cedente, self.prefixo_complemento)):
            raise ValueError('PREFIXO_DE_UNIDADE_INVALIDO')
        return self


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
    codificador: Literal['torre_unidade', 'bloco_unidade_sufixo', 'unidade_sufixo', 'bloco_unidade_textual', 'bloco_tipo_unidade', 'forest_hill_documental', 'oma_documental', 'vero_documental', 'itajuba_documental', 'beach_parque_documental', 'do_it_documental', 'otac_wish_documental', 'solar_dunas_documental', 'nova_klabin_documental', 'eliza_miranda_documental', 'parque_dos_rios_documental', 'vila_nova_leopoldina_documental', 'george_v_documental', 'juliana_iii_documental', 'pablo_picasso_documental', 'mediterraneo_documental', 'soho_documental', 'via_alto_mapendi_documental', 'vila_borghese_documental'] = 'torre_unidade'
    formatos_unidade: tuple[FormatoTipoUnidade, ...] = ()
    sufixo_cedente: Texto | None = None
    # 'natureza_bbz_ou_vencimento': cota comprovada pelo histórico BBZ prevalece;
    # recibo com descrição neutra usa mês/ano do vencimento só como apresentação
    # (competência continua ausente; identificador e alertas ficam na auditoria).
    # 'competencia_cond_ou_vencimento': competência única explícita em "COND. MÊS/AAAA"
    # do próprio recibo; sem ela, mês/ano do vencimento só como apresentação.
    rotulo_divida: Literal['competencia_ou_identificador', 'vencimento_apresentacao',
                           'natureza_bbz_ou_vencimento', 'competencia_cond_ou_vencimento',
                           'natureza_george_v_vencimento'] = 'competencia_ou_identificador'
    endereco_padrao: EnderecoPadrao | None = None
    tratamento_unidade_numerica: Literal['preservar', 'largura_comprovada'] = 'preservar'

    @model_validator(mode='after')
    def mapa_explicito(self):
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
        if self.codificador == 'bloco_tipo_unidade':
            if (self.torres or not self.sufixo_cedente or not self.formatos_unidade or
                len({f.bloco_original for f in self.formatos_unidade}) != len(self.formatos_unidade)):
                raise ValueError('FORMATOS_DE_UNIDADE_AMBIGUOS_OU_INCOMPLETOS')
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
        if self.codificador == 'forest_hill_documental':
            if unidade.bloco_original != '':
                raise ErroLeitura('FOREST_HILL_BLOCO_NAO_DOCUMENTADO')
            try:
                complemento = complemento_unidade(unidade.unidade_original)
            except ValueError:
                raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL') from None
            return f'{complemento}-{self.sufixo_cedente}', complemento
        if self.codificador == 'bloco_tipo_unidade':
            formato = next((f for f in self.formatos_unidade if f.bloco_original == unidade.bloco_original), None)
            if formato is None:
                raise ErroLeitura('TORRE_SEM_MAPEAMENTO_DOCUMENTAL')
            numero = unidade.unidade_original
            if formato.tipo == 'numerica' and numero in formato.literais_adicionais:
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
                cedente, complemento = cedente + letra, complemento + letra
            else:
                if not re.fullmatch(formato.padrao_literal, numero):
                    raise ErroLeitura('UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
                cedente = complemento = numero
            if formato.sem_prefixo_bloco:
                return (f'{formato.prefixo_cedente}{cedente}-{self.sufixo_cedente}',
                        f'{formato.prefixo_complemento}{complemento}')
            return (f'BL{formato.bloco_cedente}-{formato.prefixo_cedente}{cedente}-{self.sufixo_cedente}',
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
            complemento=f'BL-UNI{numero}'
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
