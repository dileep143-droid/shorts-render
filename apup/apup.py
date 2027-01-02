# packs one film after the other and sends 3 files each with one-time links from a private job file. No storage key here; links are never printed.
import os,re,io,json,gzip,time,zipfile,hashlib,threading,queue,requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload,MediaIoBaseUpload
T=threading.local();LG=['te','hi','ta','kn','en','ml'];N,K=int(os.environ['N']),int(os.environ['K']);t00=time.time()
def dr(n):
    a=T.__dict__.setdefault('d',{})
    if n not in a:
        s=json.loads(os.environ[n]);a[n]=build('drive','v3',credentials=Credentials(None,refresh_token=s['refresh_token'],token_uri='https://oauth2.googleapis.com/token',client_id=s['client_id'],client_secret=s['client_secret']),cache_discovery=False)
    return a[n]
def get(n,i):
    b=io.BytesIO();m=MediaIoBaseDownload(b,dr(n).files().get_media(fileId=i),chunksize=64<<20);k=False
    while not k:_,k=m.next_chunk(num_retries=8)
    return b
def find(name):
    f=dr('DRIVE_APP').files().list(q=f"name='{name}' and trashed=false",fields='files(id,parents)').execute(num_retries=8)['files'];return f[0] if f else None
def zp(b):
    z=zipfile.ZipFile(b);assert z.testzip() is None,'broken zip';return {os.path.basename(n):z.read(n) for n in z.namelist() if not n.endswith('/')}
JF=find('app5_job.json.gz');J=json.loads(gzip.decompress(get('DRIVE_APP',JF['id']).getvalue()));TODO=J['films'][K::N];RES={};lk=threading.Lock();RN=f'app5_res_{J["run"]}_{K}.json';rid=[None]
def report():
    m=MediaIoBaseUpload(io.BytesIO(json.dumps(RES).encode()),mimetype='application/json');d=dr('DRIVE_APP').files()
    if rid[0]:d.update(fileId=rid[0],media_body=m).execute(num_retries=8)
    else:rid[0]=d.create(body={'name':RN,'parents':JF['parents']},media_body=m,fields='id').execute(num_retries=8)['id']
def film(f):
    s=f['s'];t0=time.time();note=[];C={k:v for k,v in zp(get('DRIVE_APP',f['clips'])).items() if k.endswith('.mp4')};assert len(C)==f['n'],f'clips {len(C)} of {f["n"]}';assert all(len(v)>10000 and v[4:8]==b'ftyp' for v in C.values()),'a clip is not a film'
    k=[k for k in f['use'] if f'{s}_{k}.mp4' not in C];assert not k,f'clip missing {k[:4]}';G={}
    for l in LG:
        if l=='ml':
            if not f['ml']:continue
            x=None
            for _ in range(240):   # the small Malayalam pieces are made elsewhere at the same time
                x=find(f'app5_ml_{s}.zip')
                if x:break
                time.sleep(15)
            if not x:note.append('ml: pieces did not come');continue
            V=zp(get('DRIVE_APP',x['id']))
        elif l=='en':
            V={}
            for i in f['en']:V.update({k:v for k,v in zp(get('DRIVE_LANE',i)).items() if f'{s}_en_' in k})
        else:V={k:v for k,v in zp(get('DRIVE_LANE',f['v'][l])).items() if f'{s}_{l}_' in k}
        V={k:v for k,v in V.items() if re.search(r'_[NPS]\.(mp3|m4a)$',k)};H={(m[1],m[2]) for m in(re.search(r'_(\d+)_([NPS])\.',k) for k in V)}
        mis=[i for i in f['need'][l] if not((i,'S') in H or ((i,'N') in H and ((i,'P') in H or l in('en','ml'))))];small=[k for k,v in V.items() if len(v)<900]
        if mis or small:
            if l in('en','ml'):note.append(f'{l}: {len(mis)} missing {mis[:4]} {len(small)} empty');continue
            raise AssertionError(f'{l}: {len(mis)} sentences without voice {mis[:4]}, {len(small)} empty')
        G[l]=V
    I={};F=[]
    for gs in([('clips',C)],list(G.items())):
        o=0;B=bytearray()
        for g,V in gs:
            I[g]={}
            for n in sorted(V):B+=V[n];I[g][n]=[o,len(V[n])];o+=len(V[n])
        F.append((B,'application/octet-stream'))
    F.append((json.dumps(I,separators=(',',':')).encode(),'application/json'));puts=0;mb=0
    for (b,t),u in zip(F,f['urls']):
        h=hashlib.md5(b).hexdigest()
        for k in range(2):   # at most two tries for each file
            puts+=1
            try:r=requests.put(u,data=memoryview(b),headers={'Content-Type':t,'Cache-Control':'public, max-age=86400'},timeout=900);e=f'answer {r.status_code}';ok=r.status_code==200 and r.headers.get('ETag','').strip('"')==h
            except Exception as x:ok=False;e=type(x).__name__
            if ok:break
            time.sleep(10)
        with lk:RES.setdefault('puts',0);RES['puts']+=puts;puts=0
        assert ok,'not stored: '+e
        mb+=len(b)/1e6
    return dict(mb=round(mb,1),note=note,l=list(G),sec=round(time.time()-t0))
Q=queue.Queue();[Q.put(f) for f in TODO]
def work():
    while 1:
        try:f=Q.get_nowait()
        except queue.Empty:return
        for k in range(3):
            try:r=film(f);break
            except AssertionError as e:
                r=dict(bad=str(e)[:160])
                if 'not stored' not in str(e):break
            except Exception as e:r=dict(bad=type(e).__name__);time.sleep(30)
        with lk:
            RES[f['s']]=r;print(f['s'],'ok' if 'mb' in r else 'NOT',r.get('mb'),r.get('sec'),round(time.time()-t00),flush=True)
            try:report()
            except Exception as e:print('report',type(e).__name__)
H=[threading.Thread(target=work) for _ in range(8)];[h.start() for h in H];[h.join() for h in H];RES['end']=1;report();print('end',len(RES))
