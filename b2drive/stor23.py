# 23 Dec owner: copy EVERYTHING left in B2 + the non-app R2 files that are not on Drive, prove each by content. COPY ONLY - this script contains no delete call.
# usage: stor23.py <b2big|b2small|r2> [limit]. Public log = counts only (no file names).
import os,sys,json,time,hashlib,subprocess,threading,tarfile,shutil,re,configparser,base64,urllib.request,gzip,collections
from concurrent.futures import ThreadPoolExecutor as TP
MODE=sys.argv[1]; LIM=int(sys.argv[2]) if len(sys.argv)>2 and sys.argv[2].strip() else 0; T0=time.time(); TMAX=325*60
ROOT='gdrive,root_folder_id=root:'; IDX=f'{ROOT}B2_BACKUP/_STORAGE_1223/index/'; W='/tmp/w/'; TEST='TEST_' if LIM else ''
def say(*a): print('RESULT',f'{(time.time()-T0)/60:.1f}m',*a,flush=True)
def rc(*a): return subprocess.run(['rclone',*a,'-q','--log-file','/tmp/rc.log','--retries','5','--low-level-retries','20']).returncode
def rcout(*a): return subprocess.run(['rclone',*a],capture_output=True).stdout
def ship(d,dest):   # upload a folder, then compare CONTENT (md5) with Drive -> set of proven relative paths
    rc('copy',d,dest,'--transfers','12','--checkers','16','--drive-chunk-size','64M','--drive-pacer-min-sleep','20ms','--ignore-times'); m='/tmp/match.txt'; open(m,'w').close()
    rc('check',d,dest,'--one-way','--checkers','16','--match',m); return set(l.rstrip('\n') for l in open(m,encoding='utf-8'))
DONE={}   # resume: finished records of earlier runs
def load_index():
    os.makedirs('/tmp/idx',exist_ok=True); rc('copy',IDX,'/tmp/idx','--include',f'{TEST}{MODE}_*.jsonl')
    for f in os.listdir('/tmp/idx'):
        for l in open('/tmp/idx/'+f,encoding='utf-8'):
            r=json.loads(l)
            if r.get('proven'): DONE[r['id']]=r
part=[0]
def save_index(R):
    part[0]+=1; f=f'/tmp/{TEST}{MODE}_{time.strftime("%d%H%M%S")}_{part[0]:04d}.jsonl'; open(f,'w',encoding='utf-8').write('\n'.join(json.dumps(r,ensure_ascii=False) for r in R)+'\n')
    assert rc('copy',f,IDX)==0,'index not saved'
load_index(); say('already proven earlier',len(DONE)); OKN=[0,0,0]; L=threading.Lock()
def fresh():
    shutil.rmtree(W,ignore_errors=True); os.makedirs(W)
if MODE.startswith('b2'):
    c=configparser.ConfigParser(); c.read(os.path.expanduser('~/.config/rclone/rclone.conf')); K=c['b2']
    au=json.load(urllib.request.urlopen(urllib.request.Request('https://api.backblazeb2.com/b2api/v2/b2_authorize_account',headers={'Authorization':'Basic '+base64.b64encode(f"{K['account']}:{K['key']}".encode()).decode()}),timeout=60)); tok={'t':au['authorizationToken'],'x':time.time()}
    def post(u,d):
        for i in range(6):
            try: return json.load(urllib.request.urlopen(urllib.request.Request(au['apiUrl']+'/b2api/v2/'+u,data=json.dumps(d).encode(),headers={'Authorization':tok['t']}),timeout=90))
            except Exception:
                if i==5: raise
                time.sleep(3*(i+1))
    V=[]
    for b in post('b2_list_buckets',{'accountId':au['accountId']})['buckets']:
        nx={}
        while True:
            r=post('b2_list_file_versions',{'bucketId':b['bucketId'],'maxFileCount':1000,**nx}); V+=[dict(f,bucket=b['bucketName']) for f in r['files'] if f['action']=='upload']
            if not r.get('nextFileName') or (LIM and len(V)>30000): break
            nx={'startFileName':r['nextFileName'],'startFileId':r['nextFileId']}
    def h(f): x=(f.get('contentSha1') or '').replace('unverified:',''); return x if x and re.fullmatch('[0-9a-f]{40}',x) else (f.get('fileInfo') or {}).get('large_file_sha1')
    G=collections.OrderedDict()
    for f in V: G.setdefault((h(f) or f['fileId'],f['contentLength']),[]).append(f)   # same sha1+size = one copy, every version is written in the index
    say('B2 versions',len(V),'unique contents',len(G),f"{sum(k[1] for k in G)/1e9:.2f} GB")
    big=MODE=='b2big'; U=[(k,v) for k,v in G.items() if (k[1]>=5e6)==big and any(f['fileId'] not in DONE for f in v)]
    if LIM: U=U[:LIM]
    say('to copy in this part',len(U),f"{sum(k[0][1] for k in U)/1e9:.2f} GB")
    DEST=f'{ROOT}B2_BACKUP/{TEST}B2_OLDVERSIONS_20261223'
    def get(u):
        (key,sz),v=u; f=v[0]; s=h(f); st,ex=os.path.splitext(f['fileName']); rel=f"{f['bucket']}/{st}-v{f['uploadTimestamp']}_{f['fileId'][-6:]}_{(s or 'x')[:8]}{ex}"
        for i in range(6):
            try:
                r=urllib.request.urlopen(urllib.request.Request(au['downloadUrl']+'/b2api/v2/b2_download_file_by_id?fileId='+f['fileId'],headers={'Authorization':tok['t']}),timeout=180); p=W+'f/'+rel; os.makedirs(os.path.dirname(p),exist_ok=True); H=hashlib.sha1(); n=0
                with open(p,'wb') as o:
                    while True:
                        b=r.read(1<<20)
                        if not b: break
                        o.write(b); H.update(b); n+=len(b)
                if n==sz and (not s or s==H.hexdigest()): return u,rel,H.hexdigest()
            except Exception as e: err=e
            time.sleep(2*(i+1))
        return u,None,None
    i=0; CAPB,CAPN=(8e9,400) if big else (700e6,12000)
    while i<len(U) and time.time()-T0<TMAX:
        B=[];s=0
        while i<len(U) and len(B)<CAPN and (s<CAPB): B.append(U[i]); s+=U[i][0][1]; i+=1
        fresh(); os.makedirs(W+'f')
        with TP(32) as x: R=list(x.map(get,B))
        R=[r for r in R if r[1]]; REC=[]
        if big: ok=ship(W+'f',DEST); loc=lambda rel:rel if rel in ok else None
        else:   # small files: one .tar per batch, re-read from disk and hashed before upload, then md5 against Drive
            n=f'pack_{time.strftime("%d%H%M%S")}.tar'; os.makedirs(W+'p')
            with tarfile.open(W+'p/'+n,'w') as t: [t.add(W+'f/'+r[1],arcname=r[1]) for r in R]
            inside={}
            with tarfile.open(W+'p/'+n) as t:
                for m in t: inside[m.name]=hashlib.sha1(t.extractfile(m).read()).hexdigest()
            lst=W+'p/'+n+'.names.txt'; open(lst,'w',encoding='utf-8').write('\n'.join(r[1] for r in R)); ok=ship(W+'p',DEST+'/_small_files_packed'); good=n in ok; loc=lambda rel:n+'::'+rel if good and inside.get(rel)==HH[rel] else None
        HH={r[1]:r[2] for r in R}
        for u,rel,sha in R:
            l=loc(rel)
            for f in u[1]: REC.append({'id':f['fileId'],'name':f['fileName'],'bucket':f['bucket'],'size':u[0][1],'sha1':sha,'at':l,'proven':bool(l)})
            OKN[0 if l else 1]+=1; OKN[2]+=u[0][1] if l else 0
        save_index(REC); say('contents done',i,'of',len(U),'proven',OKN[0],'not proven',OKN[1]+len(B)-len(R),f'{OKN[2]/1e9:.2f} GB')
else:
    import boto3; from botocore.config import Config
    s3=boto3.client('s3',endpoint_url=os.environ['CF_R2_ENDPOINT'],aws_access_key_id=os.environ['CF_R2_ACCESS_KEY_ID'],aws_secret_access_key=os.environ['CF_R2_SECRET_ACCESS_KEY'],region_name='auto',config=Config(signature_version='s3v4',max_pool_connections=40)); BK=os.environ.get('R2_BUCKET') or 'eduorbex-media'
    U=[json.loads(l) for l in gzip.decompress(rcout('cat',f'{ROOT}B2_BACKUP/_STORAGE_1223/r2_list.jsonl.gz')).decode().splitlines()]; U=[u for u in U if u['k'] not in DONE]
    if LIM: U=U[:LIM]
    say('R2 files',len(U),f"{sum(u['s'] for u in U)/1e9:.2f} GB"); DEST=f'{ROOT}BuBu TV Archive/{TEST}R2_FINAL_20261223'
    def get(u):
        for i in range(5):
            try:
                r=s3.get_object(Bucket=BK,Key=u['k']); H=hashlib.md5(); n=0; p=W+'f/'+u['k']; os.makedirs(os.path.dirname(p),exist_ok=True)
                with open(p,'wb') as o:
                    for b in r['Body'].iter_chunks(1<<20): o.write(b); H.update(b); n+=len(b)
                e=r['ETag'].strip('"'); m=H.hexdigest()
                if n==r['ContentLength'] and e==u['e'] and ('-' in e or e==m):
                    if m in u.get('d',[]): os.remove(p); return u,m,'already'   # read in full: same md5 as the file already on Drive
                    return u,m,'new'
                return u,None,'changed'   # changed since the list -> leave it alone
            except Exception: time.sleep(2*(i+1))
        return u,None,'error'
    i=0
    while i<len(U) and time.time()-T0<TMAX:
        B=[];s=0
        while i<len(U) and len(B)<2500 and s<6e9: B.append(U[i]); s+=U[i]['s']; i+=1
        fresh(); os.makedirs(W+'f')
        with TP(16 if s/len(B)<5e6 else 3) as x: R=list(x.map(get,B))
        ok=ship(W+'f',DEST) if any(r[2]=='new' for r in R) else set(); REC=[]
        for u,m,st in R:
            pr=st=='already' or (st=='new' and u['k'] in ok); REC.append({'id':u['k'],'size':u['s'],'etag':u['e'],'md5':m,'how':st,'proven':pr}); OKN[0 if pr else 1]+=1; OKN[2]+=u['s'] if pr else 0
        save_index(REC); say('files done',i,'of',len(U),'proven',OKN[0],'not proven',OKN[1],f'{OKN[2]/1e9:.2f} GB',dict(collections.Counter(r[2] for r in R)))
say('FINISHED' if i>=len(U) else 'TIME LIMIT - run again to resume',MODE,'proven',OKN[0],'not proven',OKN[1])
