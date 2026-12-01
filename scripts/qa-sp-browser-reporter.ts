import type {Reporter,TestCase,TestResult,FullResult} from '@playwright/test/reporter';
import {mkdirSync,writeFileSync} from 'node:fs';
import {dirname} from 'node:path';
export default class SpBrowserReporter implements Reporter{
 private tests:Record<string,unknown>[]=[];
 onTestEnd(test:TestCase,result:TestResult){this.tests.push({title:test.title,project:test.parent.project()?.name,status:result.status,duration_ms:result.duration,errors:result.errors.map(error=>(error.message??'Falha sem mensagem.').slice(-4000)),annotations:test.annotations.filter(annotation=>!annotation.type.startsWith('pw:')).map(annotation=>({type:annotation.type,description:annotation.description??''}))});}
 onStdOut(){}onStdErr(){}
 async onEnd(result:FullResult){const path=process.env.QA_SP_BROWSER_REPORT_FILE;if(!path)throw new Error('QA_SP_BROWSER_REPORT_FILE is required.');mkdirSync(dirname(path),{recursive:true});writeFileSync(path,JSON.stringify({kind:'sp-portal-browser',finished_at:new Date().toISOString(),status:result.status,trace:'off',video:'off',automatic_screenshots:'off',tests:this.tests},null,2)+'\n',{mode:0o600,flag:'wx'});}
}
