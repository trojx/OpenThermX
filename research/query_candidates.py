"""Fetch public catalog rows for the necessary V5 changes, read-only."""
import concurrent.futures,json,urllib.request
from pathlib import Path
P=Path(__file__).resolve().parent
URL='https://www.jlc-smt.com/api/smtComponentOrder/componentSearchController/selectPasteComponentList'
TERMS=['TPS2553DBVR','INA190A1DCKR','TLV6700DDCR','TPS3831G33DQNR','TLVH431AIDBZR','TLP2361','0805 32.4k','0805 1.2Ω','0805 23.2k','0805 10k']
def get(term):
 body={'ascFlag':True,'baseQueryDto':{},'pageVo':{'pageNum':1,'pageSize':10},'queryString':term,'sortMode':'COMPREHENSIVE'}
 req=urllib.request.Request(URL,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Origin':'https://www.jlc-smt.com','User-Agent':'Mozilla/5.0'})
 try:
  j=json.load(urllib.request.urlopen(req,timeout=20));rows=j.get('data',{}).get('data') or [];print(term,[(r['componentCode'],r['componentModel'],r['componentSpecification']) for r in rows[:7]]);return term,j
 except Exception as e:print(term,e);return term,{'error':str(e)}
if __name__=='__main__':
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as e:result=dict(e.map(get,TERMS))
 (P/'catalog-candidates.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
