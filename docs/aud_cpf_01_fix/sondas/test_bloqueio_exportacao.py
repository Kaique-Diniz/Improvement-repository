"""Barreira de exportação B: injeção exclusivamente sintética."""
from datetime import date
import pytest
from conversor.domain.canonical import RessalvaLeitura
from conversor.web import service
from tests.int02.fixtures import caso,homologar

@pytest.mark.parametrize('perfil',['parque_santa_monica','vero_encanto','itajuba'])
def test_linha_em_revisao_nao_e_exportada_apesar_de_associacao_valida(tmp_path,monkeypatch,perfil):
    c=caso(perfil);homologar(monkeypatch,[c]);original=service.ler
    def com_bloqueio(*args,**kwargs):
        lote,ctx=original(*args,**kwargs)
        if args[-1]=='inadimplencia':
            bill=lote.boletos[0]
            note=RessalvaLeitura(codigo='AUD_CPF_BLOQUEIO_SINTETICO',gravidade='critico',registro_id=bill.id,origens=bill.origens)
            lote=lote.model_copy(update={'ressalvas':lote.ressalvas+(note,)})
        return lote,ctx
    monkeypatch.setattr(service,'ler',com_bloqueio)
    result=service.analisar(c.financeiro,service.PedidoDiagnostico(data_ref=date(2026,10,7),modo='B',condominio=perfil),
        processamento_id='auditoria_sintetica',destino=tmp_path,cadastro=c.cadastro,historico=(),estado_historico='nao_disponivel')
    assert result['resumo']['dividas_efetivamente_geradas']==0
    assert result['resumo']['cadastros_adicionais']==0
    assert not result['arquivo_teste_disponivel']
    assert not (tmp_path/'TESTE_LOCAL_NAO_IMPORTAR.xlsx').exists()
    assert result['associacoes_cadastrais_modo_b'][0]['comprovada']
    assert all(x['bloqueada']for x in result['previa_template']['linhas'])
