import {defineConfig,devices} from '@playwright/test';
import {resolve} from 'node:path';
const outputDir=process.env.SP_BROWSER_ARTIFACT_DIR;
if(!outputDir||!resolve(outputDir).includes(resolve('output/playwright')+'/'))throw new Error('SP browser artifacts must stay in their unique output/playwright directory.');
export default defineConfig({testDir:resolve('tests'),testMatch:'sp-portal.spec.ts',timeout:90000,expect:{timeout:15000},fullyParallel:false,workers:1,retries:0,outputDir:resolve(outputDir,'test-output'),reporter:[[resolve('scripts/qa-sp-browser-reporter.ts')]],use:{baseURL:process.env.TEST_BASE_URL??'http://localhost:3000',trace:'off',video:'off',screenshot:'off'},projects:[{name:'sp-desktop',use:{...devices['Desktop Chrome'],viewport:{width:1440,height:1000}}},{name:'sp-mobile',use:{...devices['iPhone 13'],defaultBrowserType:'chromium'}}]});
