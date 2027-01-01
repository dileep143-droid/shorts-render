# one script after the other: originals of its clips -> big Drive (one pack per script, unchanged) ; cut + compressed clips -> app Drive (one pack per script, every clip its own file)
import os,sys,json,io,zipfile,time,hashlib,subprocess as sp,threading,shutil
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
def has(n,f,name):return dr(n).files().list(q=f"name='{name}' and '{f}' in parents and trashed=false",fields='files(id,size,md5Checksum)').execute(num_retries=8)['files']
def up(n,f,path,name):
    for x in has(n,f,name):
        if x.get('md5Checksum')==md(path):return True
    x=dr(n).files().create(body={'name':name,'parents':[f]},media_body=MediaFileUpload(path,mimetype='application/zip',resumable=True,chunksize=64<<20),fields='id,size,md5Checksum').execute(num_retries=8)
    return x['md5Checksum']==md(path)
def md(p):
    h=hashlib.md5()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1<<22),b''):h.update(b)
    return h.hexdigest()
def script(s,C,J):   # C = [[clip name, id, size, seconds]]
    t0=time.time();w=f'/tmp/{s}';shutil.rmtree(w,ignore_errors=True);os.makedirs(w+'/a');os.makedirs(w+'/b')
    def get(c):
        for k in range(4):
            open(f'{w}/a/{c[0]}.mp4','wb').write(dr('DRIVE_LANE').files().get_media(fileId=c[1]).execute(num_retries=8))
            if os.path.getsize(f'{w}/a/{c[0]}.mp4')==c[2]:return ''
        return 'download'
    with TP(6) as e:G=list(e.map(get,C))
    t1=time.time()
    with TP(4) as e:F=list(e.map(lambda c:enc(f'{w}/a/{c[0]}.mp4',f'{w}/b/{c[0]}.mp4',c[3]),C))
    t2=time.time();bad={c[0]:g or f for c,g,f in zip(C,G,F) if g or f};r={}
    for k,n,f in(('b','DRIVE_APP',J['app']),('a','DRIVE_BIG',J['big'])):
        p=f'{w}/{k}.zip'
        with zipfile.ZipFile(p,'w',zipfile.ZIP_STORED) as z:
            for c in C:
                if c[0] not in bad:z.write(f'{w}/{k}/{c[0]}.mp4',c[0]+'.mp4')
        r[k]=[up(n,f,p,f'{s}.zip'),os.path.getsize(p)]
    rep=dict(s=s,n=len(C),bad=bad,small=r['b'],big=r['a'],sec=[round(t1-t0),round(t2-t1),round(time.time()-t2)],files={c[0]:os.path.getsize(f'{w}/b/{c[0]}.mp4') for c in C if c[0] not in bad})
    shutil.rmtree(w);return rep
if __name__=='__main__':
    J=json.load(io.BytesIO(dr('DRIVE_LANE').files().get_media(fileId=os.environ['JOB']).execute(num_retries=8)));N,K=int(os.environ['N']),int(os.environ['K']);T0=time.time()
    for i,(s,C) in enumerate(J['scripts']):
        if i%N!=K or time.time()-T0>5*3600:continue
        if has('DRIVE_LANE',J['rep'],f'cz_{s}.json'):continue
        try:r=script(s,C,J)
        except Exception as e:print(s,'FAILED',type(e).__name__,str(e)[:200],flush=True);continue
        print(s,r['n'],'bad',r['bad'],r['small'],r['big'],r['sec'],flush=True)
        if r['small'][0] and r['big'][0]:dr('DRIVE_LANE').files().create(body={'name':f'cz_{s}.json','parents':[J['rep']]},media_body=MediaIoBaseUpload(io.BytesIO(json.dumps(r).encode()),'application/json')).execute(num_retries=8)
