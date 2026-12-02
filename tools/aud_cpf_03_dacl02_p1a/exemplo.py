from dataclasses import replace
from tools.aud_cpf_03_dacl02.exemplo import exemplo as contexto_p0
from ._contratos import ExtensaoTokenModelo, PlanoModelo
from ._modelo import BibliotecaModelo


def exemplo(run, papel='A'):
    ctx, backend = contexto_p0(run)
    ctx = replace(ctx, fim=10000)
    identity = ctx.identidades[0 if papel == 'A' else 1]
    ext = ExtensaoTokenModelo(identity.sessao, identity.authentication_id,
                             ((1, 0, 2), (2, 0, 0)), 2, True)
    plano = PlanoModelo(ctx, backend.observacoes, papel, ext)
    dll = BibliotecaModelo(plano)
    if papel == 'B':dll.erro_open_alvo = 5
    return plano, dll
