"""Reaproveitamento de extrações dentro de uma única conversão.

Um PDF grande era extraído por inteiro várias vezes no mesmo processamento
(sondagem do upload, reconhecimento, identificação e leitura). Dentro de
``escopo_extracao()`` cada resultado é calculado uma vez por conteúdo (hash) e
reutilizado. Fora do escopo nada é guardado e o comportamento é o anterior.

O cache vive apenas na variável de contexto da conversão: é descartado ao sair do
escopo, não é compartilhado entre conversões/threads e nunca vai para disco.
O texto reutilizado é idêntico ao que seria extraído novamente (mesmo conteúdo,
mesma biblioteca, mesmo modo), portanto o resultado continua determinístico.
"""
from contextlib import contextmanager
from contextvars import ContextVar

_ESCOPO: ContextVar[dict | None] = ContextVar('conversor_escopo_extracao', default=None)


@contextmanager
def escopo_extracao():
    """Abre um escopo de reaproveitamento; escopos aninhados usam o externo."""
    if _ESCOPO.get() is not None:
        yield
        return
    token = _ESCOPO.set({})
    try:
        yield
    finally:
        cache = _ESCOPO.get()
        _ESCOPO.reset(token)
        if cache is not None:
            cache.clear()


def memorizar(chave, calcular):
    """Calcula ``calcular()`` uma vez por chave no escopo atual; sem escopo, sempre calcula.

    Exceções não são guardadas: uma falha é refeita (e falha igual) na próxima chamada.
    """
    cache = _ESCOPO.get()
    if cache is None:
        return calcular()
    if chave not in cache:
        cache[chave] = calcular()
    return cache[chave]


def texto_layout(pagina, *, digest, indice):
    """Texto ``layout`` da página ``indice`` do PDF ``digest``."""
    return memorizar(('pdf_layout', digest, indice),
                     lambda: pagina.extract_text(extraction_mode='layout') or '')
