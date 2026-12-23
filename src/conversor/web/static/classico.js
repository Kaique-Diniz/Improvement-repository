'use strict';
const $=id=>document.getElementById(id);
const hojeLocal=new Date();
if($('data-ref')&&!$('data-ref').value)$('data-ref').value=[hojeLocal.getFullYear(),String(hojeLocal.getMonth()+1).padStart(2,'0'),String(hojeLocal.getDate()).padStart(2,'0')].join('-');
let csrf='',ctx=null,config=null,current=null,details=null,identifying=null,version=0,expiry=null;
let proposals=[],visibleBills=100,visiblePreview=50,visibleUnits=100;
let conferenceRows=[],conferenceById=new Map(),conferencePage=0,conferenceSelection=null,conferenceBillPage=0,previewFocus=null;
let identityState='aguardando',identifiedFile=null,sessionAvailable=false,converting=false,configBusy=false,reloading=false,downloading=false,uncertainConversion=false;
let loteTicket=0,loteOk=false,loteBusy=false;
let configDirty=false,configConflict=false,reviewRows=[],reviewPage=0,reviewCounts=new Map(),reviewKeys=new Set(),reviewUnitIndex=new Map();
const messages={LOTE_VAZIO_OU_EXCEDE_LIMITE:'Selecione de 1 a 40 arquivos no envio em lote.',LOTE_COM_MAIS_DE_UM_CONDOMINIO:'O lote mistura relatórios de mais de um condomínio. Envie somente as torres do mesmo condomínio.',LOTE_ARQUIVO_NAO_RECONHECIDO:'Há no lote um arquivo que não é relatório de inadimplência nem de contatos reconhecido. Retire-o e tente novamente.',LOTE_SEM_RELATORIO_DE_INADIMPLENCIA:'O lote não tem nenhum relatório de inadimplência reconhecido.',LOTE_E_CAMPOS_ADICIONAIS_SIMULTANEOS:'Use o envio em lote ou os campos de relatório adicional, não os dois.',SL_BLOCO_DIVERGENTE_DO_RELATORIO:'Um relatório traz unidade de outro bloco que não o da sua torre. Nada foi convertido.',FONTE_COMPOSTA_DUPLICADA_LOTE:'Arquivo repetido: a mesma torre e o mesmo tipo de relatório já estão no lote.',CADASTRO_NO_CAMPO_DE_INADIMPLENCIA:'Este arquivo é um cadastro (Relatório de Unidades), não um relatório de inadimplência. Coloque-o no campo Cadastro complementar e envie aqui o relatório de inadimplência.',FONTES_ADICIONAIS_NAO_HABILITADAS_PARA_O_PERFIL:'Este condomínio não está configurado com relatório ou cadastro adicional. Remova os arquivos adicionais.',FONTE_COMPOSTA_DE_OUTRO_CONDOMINIO:'O relatório adicional é de outro condomínio. Nada foi convertido.',FONTE_COMPOSTA_DUPLICADA:'O relatório adicional repete o código do relatório principal. Envie o relatório do outro segmento (ex.: lojas).',CADASTRO_COMPOSTO_DUPLICADO:'Os dois cadastros são do mesmo código. Envie o cadastro de cada segmento.',FONTES_COMPOSTAS_SOBREPOSTAS:'Os relatórios repetem unidades ou recibos entre si. Nada foi convertido.',CADASTRO_DE_OUTRO_CONDOMINIO:'Um dos cadastros não corresponde aos relatórios enviados.',CONFIGURACAO_LOCAL_INDISPONIVEL:'A configuração local está indisponível. Confira o diretório configurado antes de continuar.',ENDERECO_LOCAL_NAO_PODE_SER_APAGADO_IMPLICITAMENTE:'Preencha um endereço válido para substituir a configuração local.',EXP04_POLITICA_COBRANCA_NAO_APROVADA:'Este condomínio está em preparação. A política de cobrança ainda precisa ser aprovada antes de gerar a planilha. Nenhuma regra foi aplicada.',EXP04_INTEGRACAO_NAO_APROVADA:'A regra de cobrança foi confirmada para diagnóstico, mas o vínculo de integração ainda não foi aprovado. Nenhuma planilha foi gerada.',BBZ_PDF_FINANCEIRO_NAO_HOMOLOGADO:'Este formato PDF de relatório financeiro ainda não foi homologado para o condomínio identificado.',EXP04_CADASTRO_IDENTIDADE_NAO_COMPROVADA:'A procedência deste cadastro ainda não está comprovada. Utilize a fonte conferida ou prossiga sem cadastro; o nome do arquivo não comprova o condomínio.',CONTEXTO_INDISPONIVEL:'Identifique novamente o relatório para continuar.',CONFIGURACAO_ALTERADA_RECARREGUE:'A configuração mudou. Clique em Recarregar configuração antes de salvar.',CSRF_INVALIDO:'A sessão precisa ser renovada. Recarregue a página.',SESSAO_ENCERRADA:'Sessão encerrada. Recarregue a página.',DOCUMENTO_ALTERADO_IDENTIFIQUE_NOVAMENTE:'O arquivo mudou. Identifique novamente o relatório.',IDENTIDADE_CONFLITANTE:'A identidade do documento conflita com o condomínio escolhido.',DOCUMENTO_NAO_IDENTIFICADO_COM_SEGURANCA:'Não foi possível comprovar o formato e a identidade. Confira o relatório.',DOCUMENTO_NAO_CONVERTIDO_COM_SEGURANCA:'Documento não convertido. Confira formato, fechamento e evidências.',RESULTADO_INDISPONIVEL:'O resultado expirou, foi descartado ou pertence a outra sessão.',ITAJUBA_CADASTRO_IDENTIDADE_NAO_COMPROVADA:'O cadastro não tem identidade interna comprovada. Utilize a fonte homologada ou prossiga sem cadastro; nomes de arquivo não comprovam condomínio.',PARAMETROS_INVALIDOS:'Confira os campos e seus formatos antes de salvar.'};
Object.assign(messages,{REDE_INDISPONIVEL:'Não foi possível confirmar a comunicação. Não repetimos o envio automaticamente.',RESPOSTA_INESPERADA:'A resposta local não pôde ser conferida. Nenhum reenvio automático foi feito.',AUTENTICACAO_NECESSARIA:'Sessão indisponível. Encerre ou recarregue a página para iniciar uma nova sessão.',EXCEL_BLOQUEADO_PELA_CONFERENCIA:'O Excel está bloqueado pela conferência. Consulte os motivos na Central de validação.',SEM_LINHAS_APTAS_PARA_EXCEL_DIAGNOSTICO:'Não há linhas disponíveis para o Excel diagnóstico.',IDENTIFICACAO_NECESSARIA:'Identifique e, se necessário, confirme o condomínio antes de analisar.'});
Object.assign(messages,{LIMITE_DA_PREVIA_EXCEDIDO:'A prévia detalhada excede o limite temporário desta sessão. Confira os arquivos complementares enviados e tente novamente.',LIMITE_DE_RESULTADOS_APAGUE_OU_AGUARDE:'O limite de resultados temporários foi atingido. Descarte uma prévia anterior ou aguarde a expiração.'});
function node(tag,text,className){const n=document.createElement(tag);n.textContent=text??'';if(className)n.className=className;return n;}
function safeError(code,status=0){const e=new Error(Object.hasOwn(messages,code)?messages[code]:'Não foi possível concluir a operação local. Confira as orientações antes de tentar novamente.');e.uiSafe=true;e.code=code;e.status=status;return e;}
async function api(path,opts={}){
  const headers=new Headers(opts.headers||{});if(csrf)headers.set('X-CSRF-Token',csrf);
  let response;try{response=await fetch(path,{...opts,headers,credentials:'same-origin',cache:'no-store'});}catch{throw safeError('REDE_INDISPONIVEL');}
  if(!response.ok){let data={};try{data=await response.json();}catch{}
    const e=safeError(typeof data.detail==='string'?data.detail:'RESPOSTA_INESPERADA',response.status);
    e.data={confirmacao_necessaria:data.confirmacao_necessaria===true,candidatos:Array.isArray(data.candidatos)?data.candidatos.filter(c=>c&&typeof c.id==='string'&&typeof c.nome==='string').slice(0,30):[]};throw e;
  }return response;
}
function error(e){$('erro').textContent=e?.uiSafe?e.message:messages.RESPOSTA_INESPERADA;$('erro').hidden=false;}
function syncControls(){
  const busy=converting||configBusy||reloading||uncertainConversion;
  $('analisar').disabled=busy||!sessionAvailable||identityState!=='identificado'||!ctx||identifiedFile!==$('inadimplencia').files[0]||configConflict||(current&&!details)||($('lote').files.length>0&&(loteBusy||!loteOk));
  $('demo').disabled=busy||!sessionAvailable||(current&&!details)||['analisando','confirmacao'].includes(identityState);
  for(const id of ['salvar-endereco','salvar-mapeamento'])$(id).disabled=busy||!ctx||configConflict;
  $('recarregar-endereco').disabled=converting||configBusy||reloading||!ctx;
  $('identificar-novamente').disabled=converting||configBusy||uncertainConversion||!sessionAvailable||!$('inadimplencia').files.length||identityState==='analisando';
  for(const id of ['inadimplencia','cadastro','referencia','inadimplencia_adicional','inadimplencia_adicional_2','cadastro_adicional','cadastro_adicional_2','lote'])$(id).disabled=converting||configBusy||uncertainConversion||(id==='lote'&&loteBusy);
  for(const b of $('confirmacao-opcoes').children)b.disabled=identityState!=='confirmacao'||busy;
  if(current&&details&&!converting&&!downloading)renderValidation();else $('download').disabled=true;
  $('descartar').disabled=converting||downloading;
  $('recuperar-resultado').hidden=!current||converting||downloading;
}
function setIdentity(state,text){identityState=state;$('identidade').dataset.estado=state;$('identidade').textContent=text;$('identidade').setAttribute('aria-busy',String(state==='analisando'));syncControls();}
function resetConfig(){
  ctx=config=null;identifiedFile=null;proposals=[];configDirty=false;configConflict=false;
  $('endereco-campos').disabled=true;$('mapeamento-campos').disabled=true;$('endereco-condominio').value='';
  for(const n of ['logradouro','numero','cep','bairro','cidade','uf'])$(`endereco-${n}`).value='';
  for(const id of ['map-bloco','map-codigo'])$(id).value='';
  $('vinculos-lista').replaceChildren();$('unidades-lista').replaceChildren();$('endereco-cadastro-resumo').textContent='Identifique o relatório para configurar';
  $('endereco-cadastro-status').textContent='';$('vinculos-status').textContent='';$('recarregar-confirmacao').hidden=true;
}
function clearContext(){++version;resetConfig();$('confirmacao').hidden=true;$('confirmacao-opcoes').replaceChildren();setIdentity('aguardando','Contexto encerrado. Identifique novamente o documento para continuar.');}
function clearReview(){reviewRows=[];reviewCounts=new Map();reviewKeys=new Set();reviewUnitIndex=new Map();reviewPage=0;$('revisao-busca').value='';$('revisao-motivo').replaceChildren(node('option','Todos os motivos'));$('revisao-motivo').firstChild.value='';for(const id of ['revisao-cadastral-lista','revisao-por-motivo','revisao-total','revisao-contagem','revisao-independencia'])$(id).replaceChildren();}
function clearResult(message='Sua análise aparecerá aqui.'){
  clearTimeout(expiry);expiry=null;current=null;details=null;$('resultado').hidden=true;$('vazio').hidden=false;
  for(const id of ['linhas','previa-linhas','previa-cabecalho','resumo','avisos','detalhes-legiveis','json-detalhes','validacao-estado','validacao-mensagem','validacao-indicadores','validacao-pendencias'])$(id).replaceChildren();
  clearUnitConference();clearReview();$('busca').value='';$('filtro').value='todas';$('central-validacao').removeAttribute('data-estado');$('download').disabled=true;
  $('detalhes').close();$('contexto').textContent=message;syncControls();
}
function showConfig(data){
  if(!data||typeof data.contexto!=='string'||typeof data.perfil!=='string'||typeof data.nome!=='string'||typeof data.administradora!=='string'||!Array.isArray(data.mapeamentos)||!Array.isArray(data.unidades)||!Number.isInteger(data.revisao))throw safeError('RESPOSTA_INESPERADA');
  ctx=data.contexto;config=data;proposals=data.mapeamentos.map(({bloco,codigo})=>({bloco,codigo}));configDirty=false;configConflict=false;$('recarregar-confirmacao').hidden=true;
  $('endereco-campos').disabled=false;$('mapeamento-campos').disabled=false;$('endereco-condominio').value=`${data.administradora} · ${data.nome}`;
  $('endereco-cadastro-resumo').textContent=`${data.nome} · revisão ${data.revisao} · ${data.endereco_persistente?'configuração local':'nesta sessão'}`;
  for(const name of ['logradouro','numero','cep','bairro','cidade','uf'])$(`endereco-${name}`).value=data.endereco?.[name]||'';
  $('vinculos-lista').replaceChildren();for(const m of data.mapeamentos)$('vinculos-lista').append(node('div',`${m.bloco||'(sem bloco)'} → ${m.codigo}: ${m.estado}${m.aplicado?' · formato já documentado':' · não aplicado'}`,`config-item ${m.estado}`));
  $('vinculos-status').textContent=data.limite;visibleUnits=100;renderUnits();syncControls();
}
function renderUnits(){
  $('unidades-lista').replaceChildren();for(const u of (config?.unidades||[]).slice(0,visibleUnits))$('unidades-lista').append(node('div',`${u.bloco?u.bloco+' / ':''}${u.unidade} → ${u.cedente||'aguarda comprovação'} · ${u.estado}`,`config-item ${u.estado}`));
  $('mais-unidades').hidden=(config?.unidades.length||0)<=visibleUnits;
}
function contextError(e){
  if(['CONTEXTO_INDISPONIVEL','DOCUMENTO_ALTERADO_IDENTIFIQUE_NOVAMENTE','IDENTIDADE_CONFLITANTE'].includes(e.code)){clearContext();setIdentity('nao_identificado',e.message+' Identifique novamente; nenhum documento será reenviado automaticamente.');return true;}
  if(e.status===401||['SESSAO_ENCERRADA','CSRF_INVALIDO'].includes(e.code)){sessionAvailable=false;clearUnitConference();clearContext();setIdentity('erro_comunicacao','Sessão indisponível. Encerre ou recarregue a página antes de continuar.');return true;}
  return false;
}
async function identify(choice='auto',confirmation=null){
  if(converting||configBusy)return;
  const file=$('inadimplencia').files[0];
  if(choice!=='auto'&&(!confirmation||confirmation.ticket!==version||confirmation.file!==file||identityState!=='confirmacao'))return;
  const ticket=++version;resetConfig();$('confirmacao').hidden=true;$('confirmacao-opcoes').replaceChildren();
  if(!file){setIdentity('aguardando','Aguardando arquivo. O nome do arquivo não comprova o condomínio.');return;}
  setIdentity('analisando','Analisando documento: conferindo estrutura e identidade…');
  try{await sessionReady;if(!sessionAvailable)throw safeError('AUTENTICACAO_NECESSARIA',401);if(ticket!==version)return;
    const data=new FormData();data.append('inadimplencia',file);data.append('condominio',choice);
    const r=await(await api('/api/identificar',{method:'POST',body:data})).json();if(ticket!==version||file!==$('inadimplencia').files[0])return;
    if(choice!=='auto'&&r.perfil!==choice)throw safeError('IDENTIDADE_CONFLITANTE',422);
    showConfig(r);identifiedFile=file;setIdentity('identificado',`Condomínio identificado para diagnóstico: ${r.administradora} · ${r.nome}. Isso não homologa uso operacional.`);$('identidade').focus();
  }catch(e){if(ticket!==version||file!==$('inadimplencia').files[0])return;
    if(e.data?.confirmacao_necessaria&&e.data.candidatos.length&&e.code!=='IDENTIDADE_CONFLITANTE'){
      setIdentity('confirmacao','Confirmação humana necessária. Compatibilidade estrutural não comprova a identidade do condomínio.');$('confirmacao').hidden=false;$('confirmacao-texto').textContent='Confira o documento e escolha explicitamente apenas se corresponder. Nenhum candidato foi selecionado.';
      for(const c of e.data.candidatos){const b=node('button',`Confirmar ${c.nome}`,'secundario');b.type='button';b.onclick=()=>{identifying=identify(c.id,{ticket,file});};$('confirmacao-opcoes').append(b);}
      syncControls();$('confirmacao-opcoes').firstChild.focus();
    }else{const communication=!e.status||e.status>=500||e.status===401||e.code==='CSRF_INVALIDO';setIdentity(communication?'erro_comunicacao':'nao_identificado',communication?'Erro de comunicação ou sessão. Identifique novamente quando a comunicação estiver disponível.':e.uiSafe?e.message:'Documento não identificado com segurança.');contextError(e);error(e);}
  }
}
function configError(e){
  if(e.code==='CONFIGURACAO_ALTERADA_RECARREGUE'){configConflict=true;$('endereco-cadastro-status').textContent='Conflito de revisão: a configuração mais recente não foi sobrescrita. Suas edições continuam nos campos. Recarregue e escolha explicitamente antes de substituí-las.';}
  else if(!contextError(e)){if(!e.status||e.status>=500){configConflict=true;$('endereco-cadastro-status').textContent='Não foi possível confirmar o salvamento ou a leitura da configuração. Suas edições foram mantidas; recarregue explicitamente antes de salvar novamente.';}else $('endereco-cadastro-status').textContent=e.uiSafe?e.message:messages.RESPOSTA_INESPERADA;}
  syncControls();
}
async function saveConfig(address){
  if(!ctx||configBusy||reloading||configConflict||uncertainConversion)return null;
  configBusy=true;syncControls();const ticket=version,id=ctx;
  try{const data={revisao_esperada:config.revisao,endereco:address,mapeamentos:proposals.map(m=>({...m}))};
    const saved=await(await api(`/api/contextos/${id}/configuracao`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})).json();
    if(ticket!==version||ctx!==id)return null;if(saved.contexto!==id)throw safeError('RESPOSTA_INESPERADA');showConfig(saved);return saved;
  }catch(e){if(ticket===version&&ctx===id)configError(e);return null;}finally{configBusy=false;syncControls();}
}
$('cadastro-condominio-form').onsubmit=async e=>{e.preventDefault();const address={};for(const n of ['logradouro','numero','cep','bairro','cidade','uf'])address[n]=$(`endereco-${n}`).value.trim();address.cep=address.cep.replace('-','');const saved=await saveConfig(address);if(saved)$('endereco-cadastro-status').textContent=`${saved.endereco_persistente?'Endereço salvo localmente para próximas sessões.':'Endereço salvo nesta sessão.'} Será aplicado somente ao condomínio identificado; reanalise para atualizar um resultado existente.`;};
$('mapeamento-form').onsubmit=async e=>{e.preventDefault();if(configBusy||configConflict||!config)return;const old=[...proposals];const item={bloco:$('map-bloco').value.trim(),codigo:$('map-codigo').value.trim()};proposals=proposals.filter(m=>m.bloco!==item.bloco);proposals.push(item);const ticket=version;const saved=await saveConfig(config.endereco);if(saved)$('map-codigo').value='';else if(ticket===version)proposals=old;};
for(const form of ['cadastro-condominio-form','mapeamento-form'])$(form).addEventListener('input',()=>{configDirty=true;});
async function reloadConfig(replace=false){
  if(!ctx||configBusy||reloading)return;
  if(configDirty&&!replace){$('recarregar-confirmacao').hidden=false;$('recarregar-substituir').focus();return;}
  reloading=true;syncControls();const ticket=version,id=ctx;
  try{const data=await(await api(`/api/contextos/${id}/configuracao`)).json();if(ticket!==version||ctx!==id)return;if(data.contexto!==id)throw safeError('RESPOSTA_INESPERADA');showConfig(data);$('endereco-cadastro-status').textContent='Configuração atual recarregada por sua solicitação.';}
  catch(e){if(ticket===version&&ctx===id)configError(e);}finally{reloading=false;syncControls();}
}
$('recarregar-endereco').onclick=()=>reloadConfig();$('recarregar-substituir').onclick=()=>reloadConfig(true);$('recarregar-manter').onclick=()=>{$('recarregar-confirmacao').hidden=true;$('endereco-cadastro-status').textContent='Edições locais mantidas, sem sobrescrever o servidor. Recarregue quando decidir substituir os campos.';$('recarregar-endereco').focus();};
$('mais-unidades').onclick=()=>{visibleUnits+=100;renderUnits();};
$('inadimplencia').onchange=()=>{
  const previous=current?.id;
  clearResult('Documento alterado. A confirmação anterior foi invalidada.');
  if(previous)api(`/api/conversoes/${previous}`,{method:'DELETE'}).catch(e=>{if(e.status!==404){$('erro').textContent='A prévia anterior foi fechada localmente, mas o descarte no servidor não pôde ser confirmado. A expiração permanece ativa.';$('erro').hidden=false;}});
  if(configBusy||converting){clearContext();return;}identifying=identify();
};
$('identificar-novamente').onclick=()=>{identifying=identify();};
// Envio em lote: classificação pelo conteúdo antes da conversão; nada é convertido nesta etapa.
function renderBatch(files,r){
  const box=$('lote-status');box.replaceChildren();
  const comFin=r.segmentos.filter(s=>s.inadimplencia).length,comCad=r.segmentos.filter(s=>s.cadastro).length;
  const porUnidade=r.modo==='um_arquivo_por_unidade';
  box.append(node('p',!r.perfil?'Nenhum arquivo do lote foi reconhecido.':porUnidade?`${r.nome}: ${comFin} unidade(s) com cálculo de débitos (um arquivo por unidade).`:`${r.nome}: ${comFin} de ${r.segmentos.length} torres com relatório de inadimplência e ${comCad} com contatos.`));
  const ul=node('ul');
  for(const s of r.segmentos)ul.append(porUnidade?node('li',`${s.rotulo}: cálculo recebido`,'comprovado'):node('li',`${s.rotulo}${s.bloco?` (bloco ${s.bloco})`:''}: inadimplência ${s.inadimplencia?'recebida':'não enviada'} · contatos ${s.cadastro?'recebidos':'não enviados'}`,s.inadimplencia&&s.cadastro?'comprovado':'pendente'));
  if(r.segmentos.length)box.append(ul);
  const erros=r.itens.filter(i=>i.erro);
  if(erros.length){const ue=node('ul');for(const i of erros){const code=i.erro==='FONTE_COMPOSTA_DUPLICADA'?'FONTE_COMPOSTA_DUPLICADA_LOTE':i.erro;ue.append(node('li',`${files[i.indice]?.name??'arquivo'}: ${Object.hasOwn(messages,code)?messages[code]:'não reconhecido com segurança.'}`,'conflitante'));}
    box.append(node('p','Arquivos recusados — retire-os do lote:','conflitante'),ue);}
}
async function identifyBatch(){
  const files=[...$('lote').files],ticket=++loteTicket;loteOk=false;$('lote-status').replaceChildren();
  if(!files.length){syncControls();return;}
  loteBusy=true;syncControls();$('lote-status').textContent='Conferindo os arquivos do lote…';
  try{await sessionReady;if(!sessionAvailable)throw safeError('AUTENTICACAO_NECESSARIA',401);
    const data=new FormData();for(const f of files)data.append('lote',f);
    const r=await(await api('/api/identificar-lote',{method:'POST',body:data})).json();if(ticket!==loteTicket)return;
    renderBatch(files,r);loteOk=r.valido===true;
    const first=r.itens.find(i=>i.papel==='inadimplencia'&&!i.erro);
    if(loteOk&&first&&!$('inadimplencia').files.length){const dt=new DataTransfer();dt.items.add(files[first.indice]);$('inadimplencia').files=dt.files;$('inadimplencia').onchange();}
  }catch(e){if(ticket!==loteTicket)return;$('lote-status').replaceChildren(node('p',e.uiSafe?e.message:messages.RESPOSTA_INESPERADA,'conflitante'));}
  finally{if(ticket===loteTicket){loteBusy=false;syncControls();}}
}
$('lote').onchange=()=>{const previous=current?.id;clearResult('Lote alterado. A análise anterior foi invalidada.');if(previous)api(`/api/conversoes/${previous}`,{method:'DELETE'}).catch(()=>{});identifyBatch();};
function unitLabel(id){const u=details?.codificacao_template?.unidades?.[id];return u?`${u.bloco_original?u.bloco_original+' / ':''}${u.unidade_original}`:id;}
function money(value){const [whole,cents='00']=String(value).split('.');return 'R$ '+whole.replace(/\B(?=(\d{3})+(?!\d))/g,'.')+','+cents.padEnd(2,'0');}
function brDate(s){return s?s.split('-').reverse().join('/'):'';}
function renderValidation(){
  const v=current?.validacao_conversao;
  const estados={conforme:['Conforme','O Excel corresponde às linhas planejadas. Confira os dados antes de baixar.'],conforme_com_ressalvas:['Conforme com ressalvas','O Excel foi conferido, com pendências para revisão. O download permanece apenas diagnóstico.'],erro_critico:['Erro crítico','A conferência encontrou divergências. O download está bloqueado; confira os motivos abaixo.'],sem_arquivo:['Sem arquivo gerado','Não há linhas para gerar o Excel. Isso não representa, por si só, uma falha técnica.']};
  const conhecido=v?.versao==='painel_validacao@1'&&Object.hasOwn(estados,v.estado);
  const estado=conhecido?v.estado:'erro_critico';
  $('central-validacao').dataset.estado=estado;
  $('validacao-estado').textContent=estados[estado][0];
  $('validacao-mensagem').textContent=conhecido?estados[estado][1]:'A conferência está indisponível. O download está bloqueado.';
  $('validacao-indicadores').replaceChildren();
  for(const [key,label] of [['boletos_analisados','Boletos analisados'],['boletos_elegiveis','Boletos elegíveis'],['linhas_divida','Dívidas incluídas'],['linhas_cadastrais','Cadastros adicionais · modo B'],['boletos_em_revisao','Boletos retidos para revisão'],['linhas_lidas_xlsx','Linhas conferidas no Excel']]){
    const card=node('div','','indicador');card.dataset.indicador=key;
    card.append(node('strong',conhecido?v.indicadores?.[key]??'—':'—'),node('span',label));$('validacao-indicadores').append(card);
  }
  $('validacao-pendencias').replaceChildren();
  if(conhecido)for(const item of [...v.erros_criticos,...v.ressalvas])$('validacao-pendencias').append(node('li',`${item.codigo} · ${item.quantidade}: ${item.mensagem}`));
  $('validacao-pendencias').hidden=!$('validacao-pendencias').childElementCount;
  $('download').disabled=!(conhecido&&['conforme','conforme_com_ressalvas'].includes(estado)&&v.excel_diagnostico_disponivel&&current.arquivo_teste_disponivel);
}
const restricoesCadastrais={BPQ_REVISAO_BLOQUEIO_REENVIO:'bloqueio de reenvio automático de boletos',BPQ_REVISAO_NAO_RECEBER_CARTA:'restrição ao recebimento de cartas',BPQ_REVISAO_LITIGIO_SUSPENSAO_CONTATO:'litígio e suspensão de contatos para revisão'};
function renderBills(){
  if(!details)return;const q=$('busca').value.toLocaleLowerCase('pt-BR'),filter=$('filtro').value;
  const items=details.decisoes.filter(d=>(filter==='todas'||(filter==='excluido'?d.situacao_financeira==='excluido':d.situacao===filter))&&`${unitLabel(d.unidade_id)} ${d.id} ${d.boleto} ${d.recibo_original||''}`.toLocaleLowerCase('pt-BR').includes(q));
  $('linhas').replaceChildren();for(const d of items.slice(0,visibleBills)){
    const row=document.createElement('tr');for(const value of [unitLabel(d.unidade_id),`${d.documento_financeiro_original || d.recibo_original || (/(?:^|:)[a-f0-9]{64}$/.test(d.boleto||'')?(details.boletos[d.id]?.composicao?.itens?.[0]?.descricao_original||'Lançamento da fonte'):d.boleto||'Lançamento')} · ${brDate(d.vencimento)}`,money(d.valor),d.situacao_financeira==='elegivel_na_simulacao'?'Elegível pela régua':d.situacao_financeira==='excluido'?'Não elegível':'Em revisão',d.situacao==='elegivel'?'No Excel':d.situacao==='nao_elegivel'?'Fora da seleção':'Retida para revisão',(d.bloqueios||[]).length?'Pendência documental — confira os detalhes':({prazo_nao_atingido:'Prazo não atingido',prazo_satisfeito:'Prazo satisfeito',veto_coletivo:'Veto da unidade',valor_original_zero:'Original sem valor de dívida'}[d.motivo_selecao]||'Conferir detalhes')])row.append(node('td',value));
    const cell=document.createElement('td'),button=node('button','Detalhes','secundario');button.onclick=()=>showBill(d);cell.append(button);row.append(cell);$('linhas').append(row);
  }
  $('contagem').textContent=`${Math.min(visibleBills,items.length)} de ${items.length} boletos neste filtro.`;$('mais-boletos').hidden=items.length<=visibleBills;$('linhas').closest('.table-wrap').scrollLeft=0;
}
function showBill(d){
  const b=details.boletos[d.id];$('detalhes-legiveis').replaceChildren(node('p',`Unidade ${unitLabel(d.unidade_id)} · vencimento ${brDate(d.vencimento)}`),node('p',`Original: ${money(d.valor)} · ${d.situacao_financeira} · resultado: ${d.situacao}`));
  for(const code of d.alertas_cadastrais||[])if(restricoesCadastrais[code])$('detalhes-legiveis').append(node('p',`Revisão humana: ${restricoesCadastrais[code]}. Nenhuma ação de contato autorizada.`));
  for(const item of b?.composicao?.itens||[])$('detalhes-legiveis').append(node('p',`${item.descricao_original||item.codigo}: ${item.valor}`));
  $('json-detalhes').textContent=JSON.stringify({decisao:d,boleto:b},null,2);$('detalhes').showModal();
}
function renderPreview(){
  const p=details?.previa_template;if(!p)return;$('previa-cabecalho').replaceChildren();const header=document.createElement('tr');for(const c of ['Situação',...p.colunas])header.append(node('th',c));$('previa-cabecalho').append(header);$('previa-linhas').replaceChildren();
  for(const line of (previewFocus?[previewFocus]:p.linhas.slice(0,visiblePreview))){const row=document.createElement('tr');row.append(node('td',line.bloqueada?'Retida: '+line.motivos.join(', '):'Apta para diagnóstico'));for(const v of line.valores||Array(30).fill('Indisponível por conflito'))row.append(node('td',v??''));$('previa-linhas').append(row);}
  $('mais-previa').hidden=!!previewFocus||p.linhas.length<=visiblePreview;
  $('previa-geral').hidden=!previewFocus;$('previa-vinculo').textContent=previewFocus?`Prévia vinculada pelos IDs de unidade e lançamento: ${previewFocus.boleto_id}. A situação da linha e a Central continuam independentes.`:'';
}
const motivosCadastro={BPQ_TITULAR_SEM_DOCUMENTO_VALIDO_ASSOCIACAO_RETIDA:'Titular sem documento válido; pagador e locatário não substituem titularidade',VERO_RESPONSAVEL_DIVERGENTE_CADASTRO:'Nome financeiro não corresponde a participante cadastrado',VERO_PARTICIPANTES_AMBIGUOS_ASSOCIACAO_RETIDA:'Participantes ambíguos',VERO_RESPONSAVEL_MULTIPLO_DOCUMENTO_RETIDO:'Multiplicidade sem vínculo pessoal comprovado',VERO_DOCUMENTOS_CONFLITANTES_CADASTRO:'Documentos conflitantes',VERO_DOCUMENTO_INVALIDO_ASSOCIACAO_RETIDA:'Documento inválido',VERO_DOCUMENTO_AUSENTE_ASSOCIACAO_RETIDA:'Documento ausente',VERO_CADASTRO_AUSENTE_ASSOCIACAO_RETIDA:'Unidade sem cadastro',OMA_DOCUMENTO_AUSENTE_OU_INVALIDO_ASSOCIACAO_RETIDA:'Documento ausente ou inválido; associação pessoal retida',PASSAREDO_RESPONSAVEL_DIVERGENTE_CADASTRO:'Nomes divergentes',PASSAREDO_RESPONSAVEL_MULTIPLO_DOCUMENTO_RETIDO:'Multiplicidade sem vínculo documental suficiente',PASSAREDO_DOCUMENTOS_CONFLITANTES_CADASTRO:'Documentos conflitantes'};
function motivoOriginal(item){return typeof item?.motivo==='string'?item.motivo:'MOTIVO_NAO_INFORMADO';}
function motivoGrupo(item){const k=motivoOriginal(item);return reviewKeys.has(k)?k:'OUTROS_MOTIVOS';}
function prepareReview(rows){
  clearReview();reviewRows=Array.isArray(rows)?rows:[];
  const originals=new Map();for(const r of reviewRows){const key=motivoOriginal(r);originals.set(key,(originals.get(key)||0)+1);}
  // Até 99 motivos explícitos e um grupo residual: até 100 opções/contadores.
  reviewKeys=new Set([...originals.keys()].sort().slice(0,99));
  for(const r of reviewRows){const key=motivoGrupo(r);reviewCounts.set(key,(reviewCounts.get(key)||0)+1);}
  for(const [key,count] of reviewCounts){const text=key==='OUTROS_MOTIVOS'?'Outros motivos (agrupados)':key;const option=node('option',`${text} · ${count}`);option.value=key;$('revisao-motivo').append(option);$('revisao-por-motivo').append(node('li',`${text}: ${count}`));}
  const byId=new Map();for(const d of details?.decisoes||[]){if(!byId.has(d.unidade_id))byId.set(d.unidade_id,[]);byId.get(d.unidade_id).push(d);}
  for(const [id,u] of Object.entries(details?.codificacao_template?.unidades||{})){
    if(typeof u.unidade_original!=='string')continue;
    if(!reviewUnitIndex.has(u.unidade_original))reviewUnitIndex.set(u.unidade_original,[]);
    reviewUnitIndex.get(u.unidade_original).push({id,decisoes:byId.get(id)||[]});
  }
  $('revisao-total').textContent=`${reviewRows.length} ocorrência(s) de revisão apresentadas pela análise. Contagem de ocorrências, não de dívidas.`;
  $('revisao-independencia').textContent=current?.validacao_conversao?.estado==='erro_critico'?'O Excel tem erro crítico e seu download continua bloqueado. Revisões cadastrais não reduzem esse bloqueio.':reviewRows.length?'A conferência do Excel e a revisão cadastral são resultados distintos. Excel conforme não comprova identidade ou completude cadastral.':'Não há ocorrências cadastrais nesta lista. Isso não representa homologação da conversão.';
  $('revisao-cadastral').hidden=false;renderReview();
}
function renderReview(){
  const query=$('revisao-busca').value.toLocaleLowerCase('pt-BR'),reason=$('revisao-motivo').value;
  const filtered=reviewRows.filter(r=>(!reason||motivoGrupo(r)===reason)&&String(r.unidade??'').toLocaleLowerCase('pt-BR').includes(query));
  const pages=Math.max(1,Math.ceil(filtered.length/100));reviewPage=Math.min(reviewPage,pages-1);const start=reviewPage*100,items=filtered.slice(start,start+100);
  $('revisao-cadastral-lista').replaceChildren();
  for(const item of items){
    const card=node('article','','revisao-item');card.setAttribute('role','listitem');const code=motivoOriginal(item);
    card.append(node('h4',`Unidade ${item.unidade||'não informada'}`),node('p',`${code}: ${Object.hasOwn(motivosCadastro,code)?motivosCadastro[code]:'Revisão documental ou cadastral necessária; confira o contexto recebido.'}`));
    const matches=reviewUnitIndex.get(item.unidade)||[],decisions=matches.length===1?matches[0].decisoes:[];
    const eligible=decisions.some(d=>d.situacao==='elegivel'),blocked=decisions.some(d=>d.situacao==='revisao'||d.situacao_financeira==='excluido');
    if(eligible)card.append(node('p','Financeiramente elegível, com cadastro retido: há dívida incluída pelo motor nesta unidade. A retenção pessoal não a exclui automaticamente.','revisao-tag elegivel'));
    if(blocked)card.append(node('p','Bloqueio financeiro ou técnico: há lançamentos retidos ou excluídos segundo o motor. Esta revisão não os libera.','revisao-tag bloqueio'));
    if(!eligible&&!blocked)card.append(node('p',matches.length===1?'Revisão documental ou cadastral necessária. Nenhuma liberação é feita neste painel.':'Revisão documental ou cadastral necessária. Sem vínculo inequívoco com as decisões por unidade; não inferimos a situação financeira.','revisao-tag documental'));
    card.append(node('p',`Inadimplência: ${item.responsavel_inadimplencia||'nome preservado na fonte'} · cadastro: ${item.responsavel_cadastro||'associação não comprovada'}.`));
    if(Number.isInteger(item.lancamentos))card.append(node('p',`${item.lancamentos} lançamento(s) informados nesta ocorrência.`));
    $('revisao-cadastral-lista').append(card);
  }
  $('revisao-vazia').hidden=items.length>0;$('revisao-vazia').textContent=reviewRows.length?'Nenhuma ocorrência corresponde ao filtro e à unidade pesquisada.':'Não há ocorrências de revisão cadastral nesta análise.';
  $('revisao-contagem').textContent=filtered.length?`${start+1}–${start+items.length} de ${filtered.length} ocorrência(s) no filtro; ${reviewRows.length} no total.`:`0 de ${filtered.length} ocorrência(s) no filtro; ${reviewRows.length} no total.`;
  $('revisao-anterior').disabled=reviewPage===0;$('revisao-proxima').disabled=reviewPage>=pages-1;
}
$('revisao-motivo').onchange=$('revisao-busca').oninput=()=>{reviewPage=0;renderReview();};
$('revisao-anterior').onclick=()=>{if(reviewPage>0)--reviewPage;renderReview();$('revisao-contagem').focus();};
$('revisao-proxima').onclick=()=>{++reviewPage;renderReview();$('revisao-contagem').focus();};

// FUN-01 PROJECAO INICIO: somente estados/identificadores do resultado recebido.
function buildUnitConference(data, reviews){
  const groups=new Map(), byBill=new Map();
  const model={rows:[],unidentifiedDecisions:0,duplicateDecisions:0,conflictingDecisions:0,unlinkedReviews:0};
  const text=v=>typeof v==='string'&&v.length>0;
  const canonical=v=>JSON.stringify(v&&typeof v==='object'?Array.isArray(v)?v.map(x=>JSON.parse(canonical(x))):Object.fromEntries(Object.keys(v).sort().map(k=>[k,JSON.parse(canonical(v[k]))])):v);
  function group(id){
    if(!groups.has(id))groups.set(id,{id,bloco:null,unidade:null,decisions:[],counts:{analisados:0,incluidos:0,excluidos:0,retidos:0,nao_classificados:0},reviews:0,pendingDocuments:0,labels:new Map()});
    return groups.get(id);
  }
  function label(row,block,unit){if(text(unit)&&typeof block==='string')row.labels.set(JSON.stringify([block,unit]),{bloco:block,unidade:unit});}
  for(const [id,u] of Object.entries(data?.codificacao_template?.unidades||{})){
    if(!text(id)||!u||typeof u!=='object')continue;
    label(group(id),u.bloco_original,u.unidade_original);
  }
  for(const d of Array.isArray(data?.decisoes)?data.decisoes:[]){
    if(!d||!text(d.id)||!text(d.unidade_id)){++model.unidentifiedDecisions;continue;}
    if(!byBill.has(d.id))byBill.set(d.id,[]);byBill.get(d.id).push(d);
  }
  for(const entries of byBill.values()){
    const d=entries[0];
    if(entries.length>1&&entries.slice(1).some(other=>canonical(other)!==canonical(d))){model.conflictingDecisions+=entries.length;continue;}
    model.duplicateDecisions+=entries.length-1;
    const row=group(d.unidade_id);row.decisions.push(d);label(row,d.bloco,d.unidade);
    ++row.counts.analisados;
    const states={elegivel:'incluidos',nao_elegivel:'excluidos',revisao:'retidos'};
    const state=Object.hasOwn(states,d.situacao)?states[d.situacao]:null;
    ++row.counts[state||'nao_classificados'];
    if((Array.isArray(d.pendencias_documentais)&&d.pendencias_documentais.length)||d.contato?.documento==='revisao')++row.pendingDocuments;
  }
  const byUnit=new Map(),byPair=new Map();
  for(const row of groups.values()){
    row.identityProven=row.labels.size===1;
    if(row.identityProven){
      Object.assign(row,[...row.labels.values()][0]);
      for(const [index,key] of [[byUnit,row.unidade],[byPair,JSON.stringify([row.bloco,row.unidade])]]){
        if(!index.has(key))index.set(key,[]);index.get(key).push(row);
      }
    }
    delete row.labels;
    row.mixed=[row.counts.incluidos,row.counts.excluidos,row.counts.retidos].filter(n=>n>0).length>1;
    model.rows.push(row);
  }
  for(const r of Array.isArray(reviews)?reviews:[]){
    let matches=[];
    if(r&&text(r.unidade_id)){if(groups.has(r.unidade_id))matches=[groups.get(r.unidade_id)];}
    else if(r&&text(r.unidade))matches=(typeof r.bloco==='string'?byPair.get(JSON.stringify([r.bloco,r.unidade])):byUnit.get(r.unidade))||[];
    if(matches.length===1)++matches[0].reviews;else ++model.unlinkedReviews;
  }
  return model;
}
// FUN-01 PROJECAO FIM
function clearUnitDetail(){
  conferenceSelection=null;conferenceBillPage=0;$('unidade-detalhe').hidden=true;
  for(const id of ['unidade-selecionada','unidade-lancamentos','unidade-lancamentos-contagem'])$(id).replaceChildren();
  $('unidade-lancamentos-anterior').disabled=$('unidade-lancamentos-proxima').disabled=true;
}
function clearUnitConference(){
  conferenceRows=[];conferenceById=new Map();conferencePage=0;previewFocus=null;
  $('conferencia-unidades').hidden=true;$('unidade-busca').value='';$('unidade-filtro').value='todas';
  for(const id of ['conferencia-unidades-lista','unidade-contagem','unidade-limitacoes','previa-vinculo'])$(id).replaceChildren();
  $('previa-geral').hidden=true;$('unidade-anterior').disabled=$('unidade-proxima').disabled=true;clearUnitDetail();
}
function conferenceLabel(row){return row.identityProven?`${row.bloco?'Bloco / torre '+row.bloco+' · ':''}Unidade ${row.unidade}`:'Identificação original não inequívoca';}
function prepareUnitConference(){
  clearUnitConference();
  const model=buildUnitConference(details,reviewRows);conferenceRows=model.rows;conferenceById=new Map(conferenceRows.map(r=>[r.id,r]));
  const warnings=[];
  if(model.unidentifiedDecisions)warnings.push(`${model.unidentifiedDecisions} decisão(ões) sem IDs suficientes não agrupada(s).`);
  if(model.conflictingDecisions)warnings.push(`${model.conflictingDecisions} registro(s) com ID de lançamento conflitante não contado(s); confira a tabela e rastreabilidade originais.`);
  if(model.duplicateDecisions)warnings.push(`${model.duplicateDecisions} repetição(ões) idêntica(s) de ID contada(s) uma única vez.`);
  if(model.unlinkedReviews)warnings.push(`${model.unlinkedReviews} ocorrência(s) cadastral(is) sem correspondência inequívoca. Consulte Pendências cadastrais; nenhum vínculo foi presumido.`);
  if(conferenceRows.some(r=>!r.identityProven))warnings.push('Há IDs com bloco/unidade ausentes ou divergentes. Permanecem separados por ID; nenhuma equivalência textual é presumida.');
  $('unidade-limitacoes').textContent=warnings.join(' ');$('unidade-limitacoes').hidden=!warnings.length;
  $('conferencia-unidades').hidden=false;renderUnitConference();
}
function renderUnitConference(){
  const q=$('unidade-busca').value.toLocaleLowerCase('pt-BR'),filter=$('unidade-filtro').value;
  const filtered=conferenceRows.filter(r=>(!q||`${r.bloco??''} ${r.unidade??''}`.toLocaleLowerCase('pt-BR').includes(q))&&(filter==='todas'||(filter==='mistas'?r.mixed:r.counts[filter]>0)));
  const pages=Math.max(1,Math.ceil(filtered.length/100));conferencePage=Math.min(conferencePage,pages-1);const start=conferencePage*100;
  $('conferencia-unidades-lista').replaceChildren();
  for(const row of filtered.slice(start,start+100)){
    const tr=node('tr');tr.append(node('td',conferenceLabel(row)));
    for(const key of ['analisados','incluidos','excluidos','retidos'])tr.append(node('td',row.counts[key]));
    const notes=[];
    if(row.mixed)notes.push('Situações financeiras mistas');
    if(row.counts.nao_classificados)notes.push(`${row.counts.nao_classificados} estado(s) não classificado(s); sem inferência`);
    if(row.reviews)notes.push(`${row.reviews} ocorrência(s) cadastral(is) vinculada(s)`);
    if(row.pendingDocuments)notes.push(`${row.pendingDocuments} lançamento(s) com pendência documental explícita`);
    if(!row.reviews&&!row.pendingDocuments)notes.push('Sem pendência vinculada inequívoca nesta visão; não comprova cadastro');
    tr.append(node('td',notes.join(' · ')));
    const cell=node('td'),button=node('button','Ver lançamentos','secundario');button.type='button';button.onclick=()=>{conferenceSelection=row.id;conferenceBillPage=0;renderUnitDetail();$('unidade-selecionada').focus();};cell.append(button);tr.append(cell);$('conferencia-unidades-lista').append(tr);
  }
  const shown=Math.min(100,filtered.length-start);
  $('unidade-contagem').textContent=filtered.length?`${start+1}–${start+shown} de ${filtered.length} unidade(s) no filtro; ${conferenceRows.length} no total.`:`0 de 0 unidade(s) no filtro; ${conferenceRows.length} no total.`;
  $('unidade-vazia').hidden=filtered.length>0;$('unidade-vazia').textContent=conferenceRows.length?'Nenhuma unidade corresponde à busca e ao filtro.':'Não há unidades identificadas para apresentar nesta análise.';
  $('unidade-anterior').disabled=conferencePage===0;$('unidade-proxima').disabled=conferencePage>=pages-1;
}
function linkedPreview(d){
  const matches=(details?.previa_template?.linhas||[]).filter(line=>line.tipo==='divida'&&line.boleto_id===d.id&&line.unidade_id===d.unidade_id);
  return matches.length===1?matches[0]:null;
}
function renderUnitDetail(){
  const row=conferenceById.get(conferenceSelection);if(!row){clearUnitDetail();return;}
  $('unidade-detalhe').hidden=false;$('unidade-selecionada').textContent=`${conferenceLabel(row)} · ID interno: ${row.id}`;
  const pages=Math.max(1,Math.ceil(row.decisions.length/100));conferenceBillPage=Math.min(conferenceBillPage,pages-1);const start=conferenceBillPage*100;
  $('unidade-lancamentos').replaceChildren();
  for(const d of row.decisions.slice(start,start+100)){
    const tr=node('tr');
    for(const value of [d.id,brDate(d.vencimento),d.valor==null?'Não informado':money(d.valor),d.situacao_financeira??'Não informado',d.situacao??'Não informado',[d.motivo_selecao,...(d.motivos||[]),...(d.pendencias_documentais||[]),...(d.alertas_cadastrais||[])].filter(Boolean).join(' · ')||'Sem motivo informado'])tr.append(node('td',value));
    const cell=node('td'),detail=node('button','Detalhes do boleto','secundario');detail.type='button';detail.onclick=()=>showBill(d);cell.append(detail);
    const line=linkedPreview(d);
    if(line){const preview=node('button','Ver prévia vinculada','secundario');preview.type='button';preview.onclick=()=>{previewFocus=line;renderPreview();$('previa-template').open=true;$('previa-vinculo').focus();};cell.append(preview);}
    else cell.append(node('p','Sem ligação única comprovada com a prévia.'));
    tr.append(cell);$('unidade-lancamentos').append(tr);
  }
  $('unidade-lancamentos-contagem').textContent=`${Math.min(start+100,row.decisions.length)-start} de ${row.decisions.length} lançamento(s) desta unidade · página ${conferenceBillPage+1} de ${pages}. Valores originais; sem soma ou recálculo.`;
  $('unidade-lancamentos-anterior').disabled=conferenceBillPage===0;$('unidade-lancamentos-proxima').disabled=conferenceBillPage>=pages-1;
}
$('unidade-busca').oninput=$('unidade-filtro').onchange=()=>{conferencePage=0;clearUnitDetail();renderUnitConference();};
$('unidade-anterior').onclick=()=>{if(conferencePage>0)--conferencePage;clearUnitDetail();renderUnitConference();$('unidade-contagem').focus();};
$('unidade-proxima').onclick=()=>{++conferencePage;clearUnitDetail();renderUnitConference();$('unidade-contagem').focus();};
$('unidade-lancamentos-anterior').onclick=()=>{if(conferenceBillPage>0)--conferenceBillPage;renderUnitDetail();$('unidade-lancamentos-contagem').focus();};
$('unidade-lancamentos-proxima').onclick=()=>{++conferenceBillPage;renderUnitDetail();$('unidade-lancamentos-contagem').focus();};
$('previa-geral').onclick=()=>{previewFocus=null;renderPreview();};
window.addEventListener('pagehide',clearUnitConference);

function renderResult(){
$('resultado').hidden=false;$('contexto').textContent=`${current.administradora} · ${current.condominio} · ${brDate(current.data_ref)} · modo ${current.modo}`;
    $('resumo').replaceChildren();for(const [key,label] of [['unidades','Unidades'],['boletos','Boletos'],['elegiveis_pela_regua','Elegíveis pela régua'],['dividas_efetivamente_geradas','Dívidas no Excel']]){const card=node('div','', 'indicador');card.append(node('strong',current.resumo[key]),node('span',label));$('resumo').append(card);}
    $('avisos').textContent='Excel diagnóstico de 30 colunas. Sem cobrança ou importação operacional. Prévia e resultado expiram em até 15 minutos e são descartados após o download. Nenhuma associação pessoal é presumida.';
    if(current.perfil==='terraco_beach_parque')$('avisos').textContent+=' Beach Parque: atraso superior a 30 dias é hipótese diagnóstica provisória. A régua não autoriza envio de cartas; nenhuma cobrança ou ação judicial será executada.';
    const cadastroAtual=current['cadastro_'+current.perfil];
    const revisaoAtual=current['revisao_cadastral_'+current.perfil]||[];
    if(cadastroAtual?.fornecido){const card=node('div','','indicador');card.append(node('strong',cadastroAtual.associacoes_retidas),node('span','Associações cadastrais retidas'));$('resumo').append(card);}
    if(cadastroAtual?.reconhecido===false)$('avisos').textContent+=' O cadastro complementar não foi reconhecido e ficou retido; nenhuma associação pessoal foi aplicada.';
    if(cadastroAtual?.associacoes_comprovadas)$('avisos').textContent+=` ${cadastroAtual.associacoes_comprovadas} associações individuais foram comprovadas no cadastro.`;
    if(cadastroAtual?.associacoes_retidas)$('avisos').textContent+=` ${cadastroAtual.associacoes_retidas} associações cadastrais retidas, sem excluir dívidas elegíveis.`;
    if(cadastroAtual?.documentos_rejeitados_no_cadastro)$('avisos').textContent+=` ${cadastroAtual.documentos_rejeitados_no_cadastro} documentos inválidos ou malformados no cadastro recebido, preservados como evidência temporária e não atribuídos.`;
    if(cadastroAtual?.emails_rejeitados_no_cadastro)$('avisos').textContent+=` ${cadastroAtual.emails_rejeitados_no_cadastro} campos de e-mail inválidos não foram atribuídos; a evidência original permanece temporária.`;
    if(cadastroAtual?.datas_emissao_cadastro?.length)$('avisos').textContent+=` Cadastro emitido em ${cadastroAtual.datas_emissao_cadastro.map(brDate).join(', ')}; documentos e contatos exigem comprovação da identidade atual.`;
    if(cadastroAtual?.restricoes_por_codigo)for(const [code,count] of Object.entries(cadastroAtual.restricoes_por_codigo))$('avisos').textContent+=` No cadastro histórico completo, ${count} registro(s): ${restricoesCadastrais[code]||'restrição cadastral'}. Revisão humana; nenhuma ação de contato autorizada.`;
    prepareReview(revisaoAtual);prepareUnitConference();
    visibleBills=100;visiblePreview=50;renderBills();renderPreview();renderValidation();

}
function scheduleExpiry(){clearTimeout(expiry);expiry=setTimeout(()=>discard('Resultado expirado e descartado.'),current.retencao_segundos*1000);}
async function loadDetails(){const id=current?.id;if(!id)return;const d=await(await api(`/api/conversoes/${id}/detalhes`)).json();if(current?.id!==id)return;details=d;renderResult();syncControls();}
async function convert(demo=false){
  if(converting||configBusy||reloading||uncertainConversion||(current&&!details))return;
  if(['analisando','confirmacao'].includes(identityState))return;
  if(!demo&&(identityState!=='identificado'||!ctx||identifiedFile!==$('inadimplencia').files[0]||configConflict)){error(safeError('IDENTIFICACAO_NECESSARIA'));return;}
  converting=true;syncControls();let posted=false;
  try{
    await sessionReady;if(!sessionAvailable)throw safeError('AUTENTICACAO_NECESSARIA',401);
    $('erro').hidden=true;const body=new FormData();
    if(demo){$('data-ref').value='2026-10-21';body.append('data_ref','2026-10-21');body.append('modo',document.querySelector('[name=modo]:checked').value);}
    else{const lote=[...$('lote').files];for(const role of ['inadimplencia','cadastro','referencia',...(lote.length?[]:['inadimplencia_adicional','inadimplencia_adicional_2','cadastro_adicional','cadastro_adicional_2'])])if($(role).files[0])body.append(role,$(role).files[0]);for(const f of lote)body.append('lote',f);body.append('data_ref',$('data-ref').value);body.append('modo',document.querySelector('[name=modo]:checked').value);body.append('condominio',config.perfil);body.append('contexto',ctx);}
    if(current){try{await api(`/api/conversoes/${current.id}`,{method:'DELETE'});}catch(e){if(e.status!==404)throw e;}clearResult();}
    $('progresso').hidden=false;$('vazio').hidden=true;
    posted=true;current=await(await api(demo?'/api/exemplo':'/api/conversoes',{method:'POST',body})).json();scheduleExpiry();
    await loadDetails();
  }catch(e){
    contextError(e);error(e);
    if(current&&!details)$('contexto').textContent='A conversão respondeu, mas a prévia não foi carregada. Consulte o resultado existente; não enviaremos novamente os documentos.';
    else if(posted&&!current&&(!e.status||e.status>=500)){uncertainConversion=true;$('contexto').textContent='Não foi possível confirmar se a conversão terminou. Não repita o envio: encerre a sessão para descartar resultados desconhecidos antes de recomeçar.';}
  }finally{converting=false;$('progresso').hidden=true;syncControls();}
}
async function recoverResult(){
  if(!current||converting||downloading)return;const id=current.id;converting=true;syncControls();
  try{const v=await(await api(`/api/conversoes/${id}/validacao`)).json();if(current?.id!==id)return;current.validacao_conversao=v;current.arquivo_teste_disponivel=v.excel_diagnostico_disponivel;await loadDetails();$('erro').hidden=true;}
  catch(e){if(e.status===404){clearResult('O resultado foi consumido, expirou ou foi descartado. Nenhum novo envio foi realizado.');clearContext();}else{contextError(e);error(e);}}
  finally{converting=false;syncControls();}
}
async function discard(message='Análise descartada.'){
  if(current){try{const r=await(await api(`/api/conversoes/${current.id}`,{method:'DELETE'})).json();if(r.descarte_pendente_de_resposta)message='Descarte solicitado; respostas em andamento ainda precisam liberar seus recursos.';}catch(e){if(e.status!==404)message='Prévia local fechada. Não foi possível confirmar o descarte no servidor; o prazo de expiração continua ativo.';}}
  clearResult(message);clearContext();
}
$('converter').onsubmit=e=>{e.preventDefault();convert();};$('demo').onclick=()=>convert(true);$('recuperar-resultado').onclick=()=>recoverResult();
$('filtro').onchange=$('busca').oninput=()=>{visibleBills=100;renderBills();};$('mais-boletos').onclick=()=>{visibleBills+=100;renderBills();};$('mais-previa').onclick=()=>{visiblePreview+=50;renderPreview();};$('fechar').onclick=()=>$('detalhes').close();$('descartar').onclick=()=>discard();
$('download').onclick=async()=>{
  if(!current||downloading||converting)return;downloading=true;syncControls();
  try{const r=await api(`/api/conversoes/${current.id}/excel`),blob=await r.blob(),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='DIAGNOSTICO_NAO_IMPORTAR.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(url),0);clearResult('Download recebido. Prévia local encerrada; o servidor descarta o resultado ao terminar as respostas em andamento. Os arquivos continuam selecionados: troque o modo ou a data e analise novamente, sem reenviar a seleção.');}
  catch(e){error(e);$('contexto').textContent='Não foi possível confirmar o download. Consulte o estado do resultado antes de tentar outra operação; nenhum download será repetido automaticamente.';}
  finally{downloading=false;syncControls();}
};
$('sair').onclick=async()=>{try{await api('/api/sessao',{method:'DELETE'});clearUnitConference();location.reload();}catch(e){error(e);}};
setIdentity('aguardando','Aguardando arquivo. O condomínio será identificado pelo documento, não pelo nome do arquivo.');
const sessionReady=(async()=>{try{const r=await(await api('/api/sessao')).json();csrf=r.csrf;sessionAvailable=typeof csrf==='string'&&csrf.length>0;if(!sessionAvailable)throw safeError('AUTENTICACAO_NECESSARIA',401);}catch(e){setIdentity('erro_comunicacao','Erro de comunicação ou sessão. Recarregue a página quando a sessão estiver disponível.');error(e);}finally{syncControls();}})();
