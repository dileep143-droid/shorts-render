# one script after the other: originals of its clips -> big Drive (one pack per script, unchanged) ; cut + compressed clips -> app Drive (one pack per script, every clip its own file)
import os,sys,re,json,io,zipfile,time,hashlib,subprocess as sp,threading,shutil
from concurrent.futures import ThreadPoolExecutor as TP
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload,MediaIoBaseUpload
T=threading.local()
def dr(n):
    a=T.__dict__.setdefault('d',{})
    if n not in a:
        s=json.loads(os.environ[n]);a[n]=build('drive','v3',credentials=Credentials(None,refresh_token=s['refresh_token'],token_uri='https://oauth2.googleapis.com/token',client_id=s['client_id'],client_secret=s['client_secret']),cache_discovery=False)
    return a[n]
def enc(i,o,sec):
    r=sp.run(['ffmpeg','-y','-v','error','-i',i,'-t',f'{sec:.2f}','-vf',"scale='if(gt(iw,ih),-2,720)':'if(gt(iw,ih),720,-2)'",'-c:v','libx264','-preset','veryfast','-crf','26','-pix_fmt','yuv420p','-c:a','aac','-b:a','64k','-movflags','+faststart',o],capture_output=True,text=True)
    if r.returncode:return r.stderr[-200:]
    q=sp.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',o],capture_output=True,text=True).stdout.strip();full=float(sp.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',i],capture_output=True,text=True).stdout.strip())
    return '' if q and abs(float(q)-min(sec,full))<.35 else f'length {q} wanted {sec} of {full}'
def X(r):   # too many requests at Drive: wait and ask again, up to ~15 minutes
    import random
    for k in range(20):
        try:return r.execute(num_retries=4)
        except Exception as e:
            if k==19 or not re.search('uota|rateLimit|timed out|50[0-9]',str(e)):raise
            time.sleep(random.uniform(20,65))
def has(n,f,name):return X(dr(n).files().list(q=f"name='{name}' and '{f}' in parents and trashed=false",fields='files(id,size,md5Checksum)'))['files']
def up(n,f,path,name):
    for x in has(n,f,name):
        if x.get('md5Checksum')==md(path):return True
        x=dr(n).files().update(fileId=x['id'],media_body=MediaFileUpload(path,mimetype='application/zip',resumable=True,chunksize=64<<20),fields='id,md5Checksum').execute(num_retries=8);return x['md5Checksum']==md(path)   # same name, new content: replaced, never a second file
    x=dr(n).files().create(body={'name':name,'parents':[f]},media_body=MediaFileUpload(path,mimetype='application/zip',resumable=True,chunksize=64<<20),fields='id,size,md5Checksum').execute(num_retries=8)
    return x['md5Checksum']==md(path)
def md(p):
    h=hashlib.md5()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<22),b''):h.update(b)
    return h.hexdigest()
def script(s,C,J,small=True,big=True):   # C = [[clip name, id, size, seconds]]
    t0=time.time();w=f'/tmp/{s}';shutil.rmtree(w,ignore_errors=True);os.makedirs(w+'/a');os.makedirs(w+'/b')
    def get(c):
        for k in range(4):
            open(f'{w}/a/{c[0]}.mp4','wb').write(X(dr('DRIVE_LANE').files().get_media(fileId=c[1])))
            if os.path.getsize(f'{w}/a/{c[0]}.mp4')==c[2]:return ''
        return 'download'
    with TP(6) as e:G=list(e.map(get,C))
    t1=time.time()
    with TP(4) as e:F=list(e.map(lambda c:enc(f'{w}/a/{c[0]}.mp4',f'{w}/b/{c[0]}.mp4',c[3]),C)) if small else ['']*len(C)
    t2=time.time();bad={c[0]:g or f for c,g,f in zip(C,G,F) if g or f};r={}
    for k,n,f,on in(('b','DRIVE_APP',J['app'],small),('a','DRIVE_BIG',J['big'],big)):   # the compressed pack first; the originals never hold it up
        if not on:continue
        p=f'{w}/{k}.zip'
        with zipfile.ZipFile(p,'w',zipfile.ZIP_STORED) as z:
            for c in C:
                if c[0] not in bad:z.write(f'{w}/{k}/{c[0]}.mp4',c[0]+'.mp4')
        try:ok=up(n,f,p,f'{s}.zip');why=''
        except Exception as e:ok=False;why=(type(e).__name__+' '+str(e))[:300]
        r[k]=[ok,os.path.getsize(p),why]
        if ok and not bad:note(J,('cz_' if k=='b' else 'czbig_')+s+'.json',dict(s=s,n=len(C),size=r[k][1],files={c[0]:os.path.getsize(f'{w}/{k}/{c[0]}.mp4') for c in C}))
        os.remove(p)
    shutil.rmtree(w);return dict(n=len(C),bad=bad,small=r.get('b'),big=r.get('a'),sec=[round(t1-t0),round(t2-t1),round(time.time()-t2)])
def note(J,name,o):
    if not has('DRIVE_LANE',J['rep'],name):X(dr('DRIVE_LANE').files().create(body={'name':name,'parents':[J['rep']]},media_body=MediaIoBaseUpload(io.BytesIO(json.dumps(o).encode()),'application/json')))
if __name__=='__main__':
    J=json.load(io.BytesIO(dr('DRIVE_LANE').files().get_media(fileId=os.environ['JOB']).execute(num_retries=8)));N,K=int(os.environ['N']),int(os.environ['K']);T0=time.time();bigon=False   # 2 Jan 2027 owner: no second copy of the originals, only the compressed clips are stored
    for i,(s,C) in enumerate(J['scripts']):
        if i%N!=K or time.time()-T0>5*3600:continue
        a,b=not has('DRIVE_LANE',J['rep'],f'cz_{s}.json'),bigon and not has('DRIVE_LANE',J['rep'],f'czbig_{s}.json')
        if not a and not b:continue
        try:r=script(s,C,J,a,b)
        except Exception as e:print(s,'FAILED',type(e).__name__,str(e)[:200],flush=True);shutil.rmtree(f'/tmp/{s}',ignore_errors=True);continue
        print(s,r['n'],'bad',r['bad'],r['small'],r['big'],r['sec'],flush=True)
        if r['big'] and not r['big'][0] and re.search('[Ll]imit|403',r['big'][2]):bigon=False;print('originals wait: the upload limit of the day is reached',flush=True)
