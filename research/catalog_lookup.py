"""Read public JLC catalog identities; never submits an order or design."""
import concurrent.futures,json,urllib.request
from pathlib import Path
P=Path(__file__).resolve().parent
body={'ascFlag':True,'baseQueryDto':{},'pageVo':{'pageNum':1,'pageSize':10},'queryString':'TPS2553DBVR','sortMode':'COMPREHENSIVE'}
urls=['https://www.jlc-smt.com/api/smtComponentOrder/componentSearchController/selectPasteComponentList','https://www.jlc-smt.com/smtComponentOrder/componentSearchController/selectPasteComponentList','https://smtapi.jlc.com/smtComponentOrder/componentSearchController/selectPasteComponentList']
def get(url):
 try:
  req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Origin':'https://www.jlc-smt.com','User-Agent':'Mozilla/5.0'})
  b=urllib.request.urlopen(req,timeout=15).read();j=json.loads(b);print(url,j.get('success'),str(j)[:170]);return url,j
 except Exception as e:print(url,type(e).__name__,str(e));return None
if __name__=='__main__':
 with concurrent.futures.ThreadPoolExecutor() as e:r=list(e.map(get,urls))
 (P/'catalog-endpoint-probe.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
