# small picture test: opens Meta AI once per prompt, saves the biggest finished picture to Drive. Public log: counts only.
import json,os,sys,time,re,base64
from concurrent.futures import ThreadPoolExecutor
sys.excepthook=lambda t,v,b:print('worker error',t.__name__,flush=True)
exec(open('drive_only.py',encoding='utf-8').read())
CFG=json.loads(boot_get(sys.argv[1]));S3=LaneS3(None,CFG['folder']);ST='/tmp/s.json';open(ST,'wb').write(S3.get_object(Bucket='drive',Key=CFG['session'])['Body'].read())
from playwright.sync_api import sync_playwright
JS="()=>[...document.querySelectorAll('main img')].filter(e=>e.complete&&e.naturalWidth>=300&&!/^data:/.test(e.src)).map(e=>[e.currentSrc||e.src,e.naturalWidth,e.naturalHeight])"
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,args=['--disable-blink-features=AutomationControlled']);c=b.new_context(storage_state=ST,user_agent=CFG.get('ua') or None,viewport={'width':1280,'height':900},locale='en-IN',timezone_id='Asia/Kolkata');P=[];n=0
    for it in CFG['items']:
        g=c.new_page();g.set_default_timeout(60000);g.goto('https://www.meta.ai/',wait_until='domcontentloaded');e=g.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first
        try:e.wait_for(state='visible')
        except Exception:print('no prompt box',flush=True);break
        time.sleep(2);e.click();g.keyboard.insert_text(it['prompt']);time.sleep(1);g.keyboard.press('Enter');time.sleep(5);P.append([it,g,time.time(),0])
    print('sent',len(P),flush=True)
    while P and time.time()-P[0][2]<600:
        time.sleep(8)
        for x in P[:]:
            it,g,t,k=x
            try:I=g.evaluate(JS)
            except Exception:continue
            if not I and time.time()-t<240:
                if 75<time.time()-t<200 and it.get('r',0)<2 and time.time()-it.get('rt',0)>45 and '/prompt' in g.url+'/prompt':
                    it['r']=it.get('r',0)+1;it['rt']=time.time()
                    try:g.reload(wait_until='domcontentloaded')
                    except Exception:pass
                continue
            if I and x[3]<2:x[3]+=1;continue       # wait until the picture is really finished
            S=[]
            for j,(u,w,h) in enumerate(I[:4]):
                try:r=c.request.get(u);S3.put_object(Bucket='drive',Key=CFG['out']+f"{it['id']}_{j}.img",Body=r.body());S.append([w,h,r.status])
                except Exception as e:S.append(type(e).__name__)
            S3.put_object(Bucket='drive',Key=CFG['out']+it['id']+'.png',Body=g.screenshot()) if not S else None;txt=g.evaluate("()=>(document.querySelector('main')||document.body).innerText")[-1200:];S3.put_object(Bucket='drive',Key=CFG['out']+it['id']+'.json',Body=json.dumps({'s':S,'text':txt,'sec':round(time.time()-t)}).encode());n+=bool(S);P.remove(x);g.close()
        print('pictures',n,'left',len(P),flush=True)
    for it,g,t,k in P:S3.put_object(Bucket='drive',Key=CFG['out']+it['id']+'.json',Body=json.dumps({'s':[],'text':'timeout'}).encode())
    b.close()
