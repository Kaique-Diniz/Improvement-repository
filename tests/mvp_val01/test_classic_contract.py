from pathlib import Path


def test_painel_textContent_sem_historico_ou_sink_HTML():
    static = Path(__file__).resolve().parents[2] / 'src/conversor/web/static'
    js = (static / 'classico.js').read_text(encoding='utf-8')
    html = (static / 'classico.html').read_text(encoding='utf-8')
    for state in ('conforme', 'conforme_com_ressalvas', 'erro_critico', 'sem_arquivo'):
        assert state in js
    for forbidden in ('innerHTML', 'insertAdjacentHTML', 'localStorage', 'sessionStorage', 'indexedDB', 'console.log'):
        assert forbidden not in js
    assert 'renderValidation();' in js and "'validacao-estado'" in js
    assert 'Central de validação' in html and 'aria-live="polite"' in html
    assert 'Não autoriza cobrança' in html and 'Exportação operacional indisponível' in html
