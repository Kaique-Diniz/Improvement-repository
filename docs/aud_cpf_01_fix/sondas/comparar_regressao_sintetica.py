"""Mesmo corpus em base/candidata; saídas agregadas e hashes, sem dados pessoais."""
from pathlib import Path
from dataclasses import replace
from datetime import date,datetime
from decimal import Decimal
from hashlib import sha256
import json,sys,tempfile
import pytest
from tests.int02.fixtures import PERFIS,caso,homologar,NOME,CPF
from tests.int02.test_integracao import executar,ler_saida
from tests.itajuba import fixtures as itj

records=[]
def digest(rows):
    return sha256(json.dumps(rows,default=lambda x:x.isoformat()if isinstance(x,(date,datetime))else str(x),ensure_ascii=False,sort_keys=True).encode()).hexdigest()
with tempfile.TemporaryDirectory(prefix='aud-cpf-diferencial-')as temp,pytest.MonkeyPatch.context()as monkey:
    for profile in PERFIS:
        for scenario in ['valido','invalido','ausente','divergente','multiplo']+(['mascara_numerica']if profile=='itajuba'else[]):
            nome='Pessoa Ficticia Alfa E Pessoa Ficticia Beta'if scenario=='multiplo'else NOME
            c=caso(profile,nome=nome,nome_cad='Pessoa Ficticia Divergente'if scenario=='divergente'else nome,documento=''if scenario=='ausente'else'00000000000'if scenario=='invalido'else CPF)
            if scenario=='mascara_numerica':
                def mask(book,s):s['D3'].number_format='00000000000'
                c=replace(c,cadastro=itj.cadastro([itj.ficha(nome=NOME,documento=int(CPF))],mutar=mask))
            homologar(monkey,[c])
            for ref in [date(2026,10,7),c.ref]:
                for mode in ['A','B']:
                    target=Path(temp)/(profile+scenario+str(ref)+mode)
                    r=executar(target,c,modo=mode,ref=ref)
                    content=ler_saida(target)if r['arquivo_teste_disponivel']else[]
                    rows=content[1:];financial=[row for row in rows if row[29]is not None]
                    records.append({'perfil':profile,'cenario':scenario,'referencia':str(ref),'modo':mode,
                     'dividas':r['resumo']['dividas_efetivamente_geradas'],'cadastrais':r['resumo']['cadastros_adicionais'],
                     'valor':format(sum((Decimal(str(row[29]))for row in financial),Decimal(0)),'.2f'),
                     'colunas':len(content[0])if content else None,'cabecalho_sha256':digest(content[0])if content else None,
                     'linhas_sha256':digest(rows),'financeiro_valores_sha256':digest([row[24:30]for row in financial]),
                     'financeiro_completo_sha256':digest(financial),'documentos_preenchidos':sum(bool(row[2])for row in rows),
                     'autoriza_cobranca':r['autoriza_cobranca'],'exportacao_operacional':r['permite_exportacao_operacional']})
Path(sys.argv[1]).write_text(json.dumps(records,indent=2)+'\n');print(len(records),'observacoes sinteticas agregadas')
