import os,json,io,re,sys,base64,time
from google.oauth2.credentials import Credentials; from googleapiclient.discovery import build; from googleapiclient.http import MediaFileUpload
c=json.loads(os.environ.pop('DRIVE_LANE')); d=build('drive','v3',credentials=Credentials(None,refresh_token=c['refresh_token'],token_uri='https://oauth2.googleapis.com/token',client_id=c['client_id'],client_secret=c['client_secret'],scopes=['https://www.googleapis.com/auth/drive.file']),cache_discovery=False)
def get(n): return d.files().get_media(fileId=d.files().list(q=f"name='{n}' and trashed=false",fields='files(id)').execute()['files'][0]['id']).execute()
f='/tmp/v.mp4'; open(f,'wb').write(get('gemt_part5.mp4')); TXT=get('gemt_part5.txt').decode('utf-8-sig'); R={}
from playwright.sync_api import sync_playwright
try:
    with sync_playwright() as p:
        b=p.chromium.launch(headless=True); g=b.new_context(locale='en-US').new_page(); g.goto('https://gemini.google.com/app',timeout=40000); g.wait_for_timeout(5000); g.screenshot(path='/tmp/s.png'); R['first']=g.url[:200]+' '+g.inner_text('body')[:500]
        g.locator('button[aria-label="Upload & tools"],button[aria-label^="Open input menu"]').first.click(); g.wait_for_timeout(1500)
        n=g.locator('input[type=file]').count(); 
        print('inputs',g.locator('input[type=file]').count())
        if g.locator('input[type=file]').count(): g.locator('input[type=file]').first.set_input_files(f)
        else:
            m=g.locator('button,[role=menuitem]').filter(has_text=re.compile('Upload files|Upload',re.I)).last
            with g.expect_file_chooser(timeout=9000) as fc: m.click(timeout=8000)
            fc.value.set_files(f)
        g.wait_for_timeout(14000); t=g.inner_text('body'); R['up']=t[-600:]; print('uploaded',len(t))
        ed=g.locator('div[contenteditable=true]').first; ed.click(); g.keyboard.insert_text(TXT); g.wait_for_timeout(2500); g.keyboard.press('Enter')
        for i in range(45):
            g.wait_for_timeout(4000); t=g.inner_text('body')
            if t.count('DONE')>(1 if 'write DONE' in t else 0) or (i>4 and not g.locator('button[aria-label*="Stop"]').count()): break
        R['answer']=t[-12000:]; print('answer length',len(t),'DONE' in t); g.screenshot(path='/tmp/s.png'); b.close()
    
except Exception as e: R['error']=type(e).__name__+' '+str(e)[:300]; print('error',type(e).__name__)
if os.path.exists('/tmp/s.png'): R['shot']=base64.b64encode(open('/tmp/s.png','rb').read()).decode()
json.dump(R,open('/tmp/r.json','w')); d.files().create(body=dict(name='gemt_result.json',parents=[c['folder']]),media_body=MediaFileUpload('/tmp/r.json'),fields='id').execute(num_retries=3); print('END')
