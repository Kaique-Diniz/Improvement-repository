"""Extensão SOMENTE de modelo; coletor DACL-01 e seus tokens reais não são chamados."""
from ._contratos import ExtensaoTokenModelo


def conferir_extensao(ext, identidade, inicio, fim):
    if type(ext) is not ExtensaoTokenModelo:
        raise ValueError('EXTENSAO_TOKEN_MODELO_NAO_VERIFICADA')
    if ext.verificada_somente_no_modelo is not True:
        raise ValueError('EXTENSAO_TOKEN_MODELO_NAO_VERIFICADA')
    if type(ext.sessao) is not int or ext.sessao != identidade.sessao:
        raise ValueError('EXTENSAO_TOKEN_MODELO_NAO_VERIFICADA')
    if (type(ext.authentication_id) is not tuple or len(ext.authentication_id) != 2
            or any(type(v) is not int or not 0 <= v <= 0xFFFFFFFF for v in ext.authentication_id)
            or ext.authentication_id != identidade.authentication_id):
        raise ValueError('EXTENSAO_TOKEN_MODELO_NAO_VERIFICADA')
    if type(ext.momento) is not int or not inicio <= identidade.momento <= ext.momento <= fim:
        raise ValueError('EXTENSAO_TOKEN_MODELO_NAO_VERIFICADA')
    if type(ext.privilegios) is not tuple or len(ext.privilegios) > 128:
        raise ValueError('EXTENSAO_TOKEN_MODELO_NAO_VERIFICADA')
    seen = set()
    for entry in ext.privilegios:
        if (type(entry) is not tuple or len(entry) != 3
                or any(type(v) is not int for v in entry)
                or not 0 <= entry[0] <= 0xFFFFFFFF or not -(2**31) <= entry[1] < 2**31
                or not 0 <= entry[2] <= 0xFFFFFFFF or entry[2] & ~0x80000007
                or entry[:2] in seen or (entry[2] & 4 and entry[2] & 3)):
            raise ValueError('EXTENSAO_TOKEN_MODELO_NAO_VERIFICADA')
        seen.add(entry[:2])
    return {'privilegios_presentes_modelo': sum(not v[2] & 4 for v in ext.privilegios),
            'privilegios_habilitados_modelo': sum(bool(v[2] & 2) for v in ext.privilegios)}
