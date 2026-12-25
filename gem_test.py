import os,json,io,re,sys,base64,time
from google.oauth2.credentials import Credentials; from googleapiclient.discovery import build; from googleapiclient.http import MediaFileUpload
c=json.loads(os.environ.pop('DRIVE_LANE')); d=build('drive','v3',credentials=Credentials(None,refresh_token=c['refresh_token'],token_uri='https://oauth2.googleapis.com/token',client_id=c['client_id'],client_secret=c['client_secret'],scopes=['https://www.googleapis.com/auth/drive.file']),cache_discovery=False)
def get(n): return d.files().get_media(fileId=d.files().list(q=f"name='{n}' and trashed=false",fields='files(id)').execute()['files'][0]['id']).execute()
R={}; f='/tmp/v.mp4'
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(headless=True)
    for k in (int(sys.argv[1]),):   # one after another, one worker; stops if the site refuses
        r=R[str(k)]={}; t0=time.time()
        try:
            open(f,'wb').write(get(f'gemt_m{k}.mp4')); TXT=get(f'gemt_m{k}.txt').decode('utf-8-sig'); x=b.new_context(locale='en-US'); g=x.new_page(); g.goto('https://gemini.google.com/app',timeout=40000); g.wait_for_timeout(5000)
            g.locator('button[aria-label="Upload & tools"],button[aria-label^="Open input menu"]').first.click(); g.wait_for_timeout(1500)
            if g.locator('input[type=file]').count(): g.locator('input[type=file]').first.set_input_files(f)
            else:
                m=g.locator('button,[role=menuitem]').filter(has_text=re.compile('Upload files|Upload',re.I)).last
                with g.expect_file_chooser(timeout=9000) as fc: m.click(timeout=8000)
                fc.value.set_files(f)
            at=False
            for w in range(12):
                g.wait_for_timeout(2500); at=bool(re.search(r'\b\d:\d\d\b',g.inner_text('body')))
                if at: break
            r['attached']=at; r['inputs']=g.locator('input[type=file]').count(); g.screenshot(path='/tmp/s.png')
            if not at: r['page']=g.inner_text('body')[-900:]; print(k,'voice not attached - not sent',flush=True); x.close(); continue
            g.wait_for_timeout(5000); ed=g.locator('div[contenteditable=true]').first; ed.click(); g.keyboard.insert_text(TXT); g.wait_for_timeout(2500); g.keyboard.press('Enter')
            for i in range(35):
                g.wait_for_timeout(4000); t=g.inner_text('body')
                if t.count('DONE')>TXT.count('DONE') or (i>7 and not g.locator('button[aria-label*="Stop"]').count()): break
            r['answer']=t[-12000:]; r['sec']=round(time.time()-t0); g.screenshot(path='/tmp/s.png'); x.close(); r['t0']=t0; r['t1']=time.time(); print(k,'answer',len(t),r['sec'],flush=True)
            if re.search('limit|unusual traffic|captcha|not a robot',t.split('Gemini said')[-1],re.I): r['stop']=1; print('site limit - stopping'); break
        except Exception as e:
            r['error']=type(e).__name__+' '+str(e)[:200]; print(k,'error',type(e).__name__,flush=True); g.screenshot(path='/tmp/s.png')
        time.sleep(8)
    b.close()
if os.path.exists('/tmp/s.png'): R['shot']=base64.b64encode(open('/tmp/s.png','rb').read()).decode()
json.dump(R,open('/tmp/r.json','w')); d.files().create(body=dict(name=f'gemt_result_{sys.argv[1]}.json',parents=[c['folder']]),media_body=MediaFileUpload('/tmp/r.json'),fields='id').execute(num_retries=3); print('END')
