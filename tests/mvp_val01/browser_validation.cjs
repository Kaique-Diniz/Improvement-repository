'use strict';
// Executar somente contra o servidor sintético de teste em localhost.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright');
const [url, scenario, output, financialFile] = process.argv.slice(2);
assert(['normal','ressalva','critico'].includes(scenario));
assert(new URL(url).hostname === '127.0.0.1');
const expected={normal:['conforme','Conforme'],ressalva:['conforme_com_ressalvas','Conforme com ressalvas'],critico:['erro_critico','Erro crítico']}[scenario];
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM_EXECUTABLE||'/usr/bin/chromium',headless:true,args:['--no-sandbox']});
  const context=await browser.newContext({viewport:{width:1440,height:1000}});
  const page=await context.newPage();let pageErrors=0;page.on('pageerror',()=>pageErrors++);
  try{
    const sessionReady=page.waitForResponse(r=>r.url().endsWith('/api/sessao'));
    await page.goto(url);await sessionReady;
    const responsePromise=page.waitForResponse(r=>r.url().endsWith('/api/exemplo'));
    await page.locator('#demo').click();const response=await responsePromise;
    assert.equal(response.status(),200);const result=await response.json();
    await page.locator('#resultado:visible').waitFor();
    assert.equal(result.validacao_conversao.estado,expected[0]);
    assert.equal(await page.locator('#validacao-estado').innerText(),expected[1]);
    assert.equal(await page.locator('#validacao-indicadores .indicador').count(),6);
    assert.equal(await page.locator('#download').isEnabled(),scenario!=='critico');
    if(scenario==='ressalva')assert((await page.locator('#validacao-pendencias').innerText()).includes('BOLETOS_EM_REVISAO'));
    if(scenario==='critico'){
      assert((await page.locator('#validacao-pendencias').innerText()).includes('CABECALHO_DIVERGENTE'));
      const session=await(await page.request.get(url+'/api/sessao')).json();
      await page.locator('#download').evaluate(n=>n.disabled=false);
      const denied=await page.request.get(url+'/api/conversoes/'+result.id+'/excel',{headers:{'X-CSRF-Token':session.csrf}});
      assert.equal(denied.status(),409);
      await page.evaluate(()=>renderValidation());
    }
    // Prova do sink textContent: mensagem artificial somente na memória do teste.
    const safe=await page.evaluate(()=>{
      const original=current.validacao_conversao;
      current.validacao_conversao={...original,ressalvas:[{codigo:'TESTE_SINTETICO',quantidade:1,mensagem:'<img src=x onerror="window.VAZAMENTO=true">'}]};
      renderValidation();const ok=!document.querySelector('#validacao-pendencias img')&&!window.VAZAMENTO&&document.querySelector('#validacao-pendencias').textContent.includes('<img');
      current.validacao_conversao=original;renderValidation();return ok;
    });assert(safe);
    await page.screenshot({path:path.join(output,'CHROMIUM_'+scenario+'_desktop.png'),fullPage:true});
    await page.setViewportSize({width:390,height:844});
    assert(await page.locator('#validacao-estado').isVisible());
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await page.screenshot({path:path.join(output,'CHROMIUM_'+scenario+'_mobile.png'),fullPage:true});
    const storage=await page.evaluate(()=>({local:localStorage.length,session:sessionStorage.length}));
    assert.deepEqual(storage,{local:0,session:0});
    await page.locator('#descartar').click();await page.locator('#resultado').waitFor({state:'hidden'});
    assert.equal(await page.locator('#validacao-estado').textContent(),'');
    assert.equal((await page.request.get(url+'/api/conversoes/'+result.id+'/validacao')).status(),404);
    let emptyChecked=false,expiryChecked=false;
    if(scenario==='normal'){
      assert(financialFile);
      await page.locator('#inadimplencia').setInputFiles(financialFile);
      await page.waitForFunction(()=>ctx!==null);
      await page.locator('#data-ref').fill('2026-01-01');
      await page.locator('#analisar').click();await page.locator('#resultado:visible').waitFor();
      assert.equal(await page.locator('#validacao-estado').innerText(),'Sem arquivo gerado');
      assert(await page.locator('#download').isDisabled());
      assert((await page.locator('#validacao-mensagem').innerText()).includes('Não há linhas'));
      emptyChecked=true;
      await page.locator('#descartar').click();await page.locator('#resultado').waitFor({state:'hidden'});
      await page.clock.install();
      const next=page.waitForResponse(r=>r.url().endsWith('/api/exemplo'));
      await page.locator('#demo').click();const expiring=await(await next).json();
      await page.locator('#resultado:visible').waitFor();
      await page.clock.fastForward(15*60*1000+1);
      await page.locator('#resultado').waitFor({state:'hidden'});
      assert.equal((await page.request.get(url+'/api/conversoes/'+expiring.id+'/validacao')).status(),404);
      assert.equal(await page.locator('#validacao-estado').textContent(),'');
      expiryChecked=true;
    }
    assert.equal(pageErrors,0);
    fs.writeFileSync(path.join(output,'CHROMIUM_'+scenario+'.json'),JSON.stringify({cenario:scenario,sistema:'Linux',navegador:await browser.version(),estado:expected[0],desktop:true,mobile_390:true,sem_overflow:true,campos_indicadores:6,download_coerente:true,bloqueio_HTTP_critico:scenario==='critico'?'409_CONFIRMADO':'NAO_APLICAVEL',XSS_textContent_recusado:true,armazenamento_browser:storage,descarte_confirmado:true,sem_arquivo_conferido:emptyChecked,expiracao_timer_UI_conferida:expiryChecked,page_errors:pageErrors,resultado:'APROVADO_SINTETICO'},null,2)+'\n');
  }finally{await context.close();await browser.close();}
})().catch(e=>{process.stderr.write(JSON.stringify({resultado:'ENSAIO_CHROMIUM_SINTETICO_FALHOU',erro:e.name,frames:(e.stack||'').split('\n').filter(s=>s.includes('browser_validation.cjs:'))})+'\n');process.exitCode=1;});
