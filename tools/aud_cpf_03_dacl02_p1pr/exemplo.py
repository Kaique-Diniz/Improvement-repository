from dataclasses import replace
from hashlib import sha256
from .amostras import CONTEUDO, SENTINELA
from .identidade import GrupoModelo, PrivilegioModelo, TokenModelo
from .custodia import (AtestadoModelo, AutoridadeModelo, ContextoModelo, EventoModelo,
                       VERSAO, digest_modelo)


def atestar_somente_modelo(eventos):
    # Registra expectativas simuladas novas. Não é assinatura ou operação de chave real.
    rebuilt = tuple(replace(e, hash_declarado=digest_modelo(e)) for e in eventos)
    authority = AutoridadeModelo(tuple(AtestadoModelo(e.atestado_modelo_id, e.evento_id,
                    e.run, e.agente, e.hash_declarado) for e in rebuilt))
    return rebuilt, authority


def exemplo(run):
    def token(role):
        n = 1 if role == 'A' else 2
        return TokenModelo(('SID_SOMENTE_MODELO_'+role).encode(), (n, 0), (n+10, 0), (1, 0), n,
            True, True, False, False, True, False, False,
            (GrupoModelo(b'GRUPO_SOMENTE_MODELO', 7, False),),
            (PrivilegioModelo((1, 0), 2, False), PrivilegioModelo((2, 0), 4, False)), 1)
    a, b = token('A'), token('B')
    ctx = ContextoModelo(run, 'e'*32, 1, 100, a, b, '1'*64, '2'*64, True, 10,
                         b'P1PR_FILE_ID_001', sha256(CONTEUDO).hexdigest(), sha256(SENTINELA).hexdigest())
    events = []
    for seq in range(1, 5):
        role = 'A' if seq in (1, 3) else 'B';t = a if role == 'A' else b;tick = seq*10
        events.append(EventoModelo('MODELO', VERSAO, run, ctx.nonce_execucao,
            f'{100+seq:032x}', f'{200+seq:032x}', role, 'AGENTE_MODELO@1',
            ctx.codigo_sha, ctx.politica_sha, seq, tick,
            replace(t, adquirido=tick-1), replace(t, adquirido=tick+1),
            ctx.volume, ctx.file_id, ctx.artefato_sha, ctx.sentinela_sha,
            'PERMITIDO' if role == 'A' else 'NEGADO', 0 if role == 'A' else 5, True,
            f'{300+seq:032x}', '0'*64))
    events, authority = atestar_somente_modelo(tuple(events))
    return ctx, events, authority
