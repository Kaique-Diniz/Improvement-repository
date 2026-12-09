"""Reaproveitamento de extração por conversão: mesmo resultado, menos passadas."""
import pytest
from pypdf import PageObject

from conversor.adapters.document_probe import LimitesSondagem, SondadorLocal
from conversor.adapters.pdf_texto import escopo_extracao, memorizar, texto_layout
from conversor.web.demo import pdf


def documento(paginas=3):
    return pdf([[(31, 800, f'PAGINA FICTICIA {i}'), (31, 780, 'TEXTO SINTETICO')] for i in range(paginas)])


@pytest.fixture
def contador(monkeypatch):
    chamadas = {'plain': 0, 'layout': 0}
    original = PageObject.extract_text

    def contar(self, *args, **kwargs):
        chamadas['layout' if kwargs.get('extraction_mode') == 'layout' else 'plain'] += 1
        return original(self, *args, **kwargs)
    monkeypatch.setattr(PageObject, 'extract_text', contar)
    return chamadas


def test_sem_escopo_nada_e_guardado():
    calculos = []
    for _ in range(2):
        memorizar('chave', lambda: calculos.append(1))
    assert len(calculos) == 2


def test_escopo_calcula_uma_vez_reutiliza_aninhado_e_descarta_ao_sair():
    calculos = []
    with escopo_extracao():
        assert memorizar('k', lambda: calculos.append(1) or 'v') == 'v'
        with escopo_extracao():
            assert memorizar('k', lambda: calculos.append(1) or 'outro') == 'v'
    assert len(calculos) == 1
    with escopo_extracao():
        assert memorizar('k', lambda: 'novo') == 'novo'


def test_excecao_nao_e_memorizada():
    tentativas = []

    def falhar():
        tentativas.append(1)
        raise ValueError
    with escopo_extracao():
        for _ in range(2):
            with pytest.raises(ValueError):
                memorizar('k', falhar)
    assert len(tentativas) == 2


def test_sondagem_repetida_no_escopo_extrai_uma_vez_e_preserva_papel(contador):
    conteudo = documento(3)
    sem_escopo = SondadorLocal().sondar(conteudo, arquivo_id='inadimplencia')
    assert contador['plain'] == 3
    contador['plain'] = 0
    with escopo_extracao():
        a = SondadorLocal().sondar(conteudo, arquivo_id='upload')
        b = SondadorLocal().sondar(conteudo, arquivo_id='inadimplencia')
    assert contador['plain'] == 3
    assert (a.arquivo_id, b.arquivo_id) == ('upload', 'inadimplencia')
    assert b == sem_escopo and b.fragmentos == sem_escopo.fragmentos


def test_limites_diferentes_nao_compartilham_sondagem(contador):
    conteudo = documento(2)
    with escopo_extracao():
        assert SondadorLocal().sondar(conteudo, arquivo_id='a').completo
        limitada = SondadorLocal(LimitesSondagem(paginas=1)).sondar(conteudo, arquivo_id='a')
    assert not limitada.completo and limitada.bloqueios


def test_texto_layout_identico_e_extraido_uma_vez(contador):
    from io import BytesIO
    from pypdf import PdfReader
    conteudo = documento(2)
    paginas = PdfReader(BytesIO(conteudo)).pages
    esperado = [p.extract_text(extraction_mode='layout') or '' for p in paginas]
    contador['layout'] = 0
    with escopo_extracao():
        for _ in range(3):
            obtido = [texto_layout(p, digest='d', indice=i) for i, p in enumerate(paginas, 1)]
            assert obtido == esperado
    assert contador['layout'] == 2
