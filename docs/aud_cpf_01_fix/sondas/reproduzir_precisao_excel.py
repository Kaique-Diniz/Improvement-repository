"""Sonda sintética de precisão; não altera a candidata nem arquivos privados."""
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile,ZIP_DEFLATED
import json,sys
from openpyxl import load_workbook
from conversor.domain.documents import resolver_documento
from conversor.readers.itajuba_cadastro import LeitorCadastroItajuba
from conversor.readers.text_support import ContextoLeitura
from tests.itajuba.fixtures import cadastro,ficha

q='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
results=[]
for literal in ['191','191.25','191.00000000000001','191.0000000000000000001']:
    def mask(book,sheet):sheet['D3'].number_format='00000000000'
    raw=cadastro([ficha(documento=191)],mutar=mask)
    dest=BytesIO()
    with ZipFile(BytesIO(raw))as src,ZipFile(dest,'w',ZIP_DEFLATED)as out:
        for entry in src.infolist():
            content=src.read(entry.filename)
            if entry.filename=='xl/worksheets/sheet1.xml':
                xml=ET.fromstring(content)
                cell=next(c for c in xml.iter(q+'c')if c.get('r')=='D3')
                assert cell.get('t')=='n';cell.find(q+'v').text=literal
                content=ET.tostring(xml,encoding='utf-8')
            out.writestr(entry,content)
    contents=dest.getvalue()
    book=load_workbook(BytesIO(contents),data_only=False)
    try:loaded=book['Sheet1']['D3'].value
    finally:book.close()
    parser=LeitorCadastroItajuba();ctx=ContextoLeitura('condominio_itajuba','bn_planner',parser.formato_id,'cadastro','itajuba')
    lote=parser.ler(contents,contexto=ctx)
    accepted=bool(resolver_documento(lote.pessoas[0]).valor)
    r={'literal_numerico_OOXML_sintetico':literal,'origem_inteira_exata':Decimal(literal)==Decimal(literal).to_integral_value(),'valor_carregado_tipo':type(loaded).__name__,'valor_carregado_repr':repr(loaded),'documento_aceito':accepted,'violacao_fracionario':Decimal(literal)!=Decimal(literal).to_integral_value()and accepted}
    results.append(r)
path=Path(sys.argv[1]);path.write_text(json.dumps(results,indent=2)+'\n')
print(json.dumps(results,indent=2))
