import copy,hashlib,json,re
from pathlib import Path
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sha=lambda b:hashlib.sha256(b).hexdigest()
a=(H/'position-attestations-report.json').read_bytes();assert sha(a)=='742343dcbc747164e08ca6cf9119804e2c4b04d302bf3779a387abf2dc3d0b95';report=json.loads(a)
b=(H/'position-delta-draft-v4.json').read_bytes();assert sha(b)=='841eee86cb3d47ae2bad5b584421b7776790bcc9afb0824830eee7bf62b4b642';draft={x['item_id']:x for x in json.loads(b)['items']}
out=[];samples=[]
for row in report['items']:
 item=draft[row['item_id']]['preimage']['item'];text=item['text'];matches=list(re.finditer(r'(?<=\w)-\s+(?=\w)',text));s=copy.deepcopy(row['sample_draft'])
 if matches:
  s['literal_text_in_page']=False
  corrected=re.sub(r'(?<=\w)-\s+(?=\w)','',text)
  out.append({'item_id':item['id'],'code':item['code'],'current_item_sha256':draft[item['id']]['preimage']['canonical_item_sha256'],'original_text':text,'original_text_sha256':sha(text.encode()),'proposed_text':corrected,'proposed_text_sha256':sha(corrected.encode()),'spans':[{'start':m.start(),'end':m.end(),'printed_break':m.group(),'left_context':text[max(0,m.start()-18):m.start()],'right_context':text[m.end():m.end()+18]} for m in matches],'source_evidence':item['evidence'],'decision':'proposed_unreviewed','requires':['independent lexical and source-cell review','typographic span proof bound to corrected candidate and source','updated text hash, sample and receipt','preservation and transactional application']})
 samples.append(s)
assert len(out)==6 and sum(len(x['spans']) for x in out)==11
result={'source_sha256':json.loads(b)['source_sha256'],'manifest_sha256':json.loads(b)['manifest_sha256'],'position_report_sha256':sha(a),'position_draft_sha256':sha(b),'items':out,'sample_drafts':samples,'status':'unreviewed_uninstalled','limits':['Regex proposes joining 11 printed line-break hyphens; it cannot decide lexical correctness.','False literal flag fails current delivery gate until a supported typographic proof exists and corrected text is actually installed.','Position attestations remain bound to original text hash and proposed positions; correcting text requires reissuing them and independent scope binding.']}
with (H/'text-remediation-draft.json').open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print('proposed',len(out),'spans',sum(len(x['spans']) for x in out),'samples false',sum(s['literal_text_in_page'] is False for s in samples))
