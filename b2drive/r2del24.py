# 24 Dec, owner-approved step: delete NON-APP work files from R2 (only s2work/, never s2work/ai_lane, never app files), ONLY when the same content is on Drive right now. usage: r2del24.py <plan|delete>. Public log = counts only.
import os,sys,json,time,subprocess,re,collections,boto3
from concurrent.futures import ThreadPoolExecutor as TP
from botocore.config import Config
MODE=sys.argv[1]; SET=(sys.argv[2:] or [''])[0].strip() or 'work'; assert SET in('work','app'); assert MODE in('plan','delete'); T0=time.time(); ROOT='gdrive,root_folder_id=root:'; S=ROOT+'B2_BACKUP/_STORAGE_1223/'; PRE='s2work/'; SKIP='s2work/ai_lane/'
def say(*a): print('RESULT',f'{(time.time()-T0)/60:.1f}m',*a,flush=True)
def rc(*a): return subprocess.run(['rclone',*a,'-q','--retries','5','--low-level-retries','20'],stderr=subprocess.DEVNULL).returncode
s3=boto3.client('s3',endpoint_url=os.environ['CF_R2_ENDPOINT'],aws_access_key_id=os.environ['CF_R2_ACCESS_KEY_ID'],aws_secret_access_key=os.environ['CF_R2_SECRET_ACCESS_KEY'],region_name='auto',config=Config(signature_version='s3v4',max_pool_connections=40)); BK=os.environ.get('R2_BUCKET') or 'eduorbex-media'; pages=[0]
def ls(p,d=None):
    K=[];C=[];t={}
    while True:
        r=s3.list_objects_v2(Bucket=BK,Prefix=p,MaxKeys=1000,**({'Delimiter':d} if d else {}),**t); pages[0]+=1; K+=r.get('Contents',[]); C+=[x['Prefix'] for x in r.get('CommonPrefixes',[])]
        if not r.get('IsTruncated'): return K,C
        t={'ContinuationToken':r['NextContinuationToken']}
def listing():
    K,C=ls(PRE,'/'); C=[c for c in C if c!=SKIP]
    with TP(12) as x:
        for k,_ in x.map(ls,C): K+=k
    assert all(k['Key'].startswith(PRE) and not k['Key'].startswith(SKIP) for k in K); return K
os.makedirs('/tmp/idx',exist_ok=True); assert rc('copy',S+'index/','/tmp/idx','--include','r2_*.jsonl')==0
P={}
for f in os.listdir('/tmp/idx'):
    for l in open('/tmp/idx/'+f,encoding='utf-8'):
        r=json.loads(l)
        if r.get('proven') and r.get('md5'): P[r['id']]=r
MD=collections.defaultdict(str)   # (md5,size) that exist on Drive right now
def lj(p,deep):
    for t in range(3):
        o=subprocess.run(['rclone','lsjson',*(['-R'] if deep else []),'--files-only','--hash','--no-modtime','--no-mimetype','--checkers','16','--drive-pacer-min-sleep','20ms',ROOT+p],capture_output=True)
        if o.returncode==0: return p,json.loads(o.stdout)
        time.sleep(20)
    raise SystemExit('RESULT drive list failed, nothing deleted')
def subs(p):
    o=subprocess.run(['rclone','lsf','--dirs-only',ROOT+p],capture_output=True,text=True); assert o.returncode==0; return [p+'/'+x.rstrip('/') for x in o.stdout.splitlines() if x.strip()]
parts=[]; flat=['BuBu TV Archive','B2_BACKUP']
for r0 in list(flat):
    for d1 in subs(r0):   # big folders are split two levels deeper so that nothing is one long silent listing
        a=subs(d1)
        if len(a)<2: parts.append(d1); continue
        flat.append(d1)
        for d2 in a:
            b=subs(d2) if d2.rsplit('/',1)[1] in('s2work','R2','prod1','clips') else []
            if len(b)<2: parts.append(d2)
            else: flat.append(d2); parts+=b
say('Drive folders to read',len(parts),'+',len(flat)); nf=[0,0]
def takein(z):
    p,X=z; nf[0]+=1; nf[1]+=len(X)
    for d in X:
        if re.search(r'(^|/)TEST_',p+'/'+d['Path']): nf.append(1); continue   # temporary folders never count as a safe copy
        h=(d.get('Hashes') or {}).get('md5')
        if h: MD[(h,d['Size'])]=p+'/'+d['Path']
    if nf[0]%25==0: say('folders read',nf[0],'files',nf[1])
with TP(6) as x:
    for z in x.map(lambda p:lj(p,False),flat): takein(z)
    for z in x.map(lambda p:lj(p,True),parts): takein(z)
say('Drive files read',nf[1],'temporary ones ignored',len(nf)-2)
if SET=='app':   # owner 24 Dec: 487 old reels (not in the live app list) + the backup pictures. Nothing else.
    def listing():
        j=json.loads(s3.get_object(Bucket=BK,Key='reel_search.json')['Body'].read()); live={x['slug'] for x in j['reels']}; assert len(live)>=3990 and len(live)==len(j['reels'])
        txt=s3.get_object(Bucket=BK,Key='free_allowlist.json')['Body'].read().decode(); live|=set(json.loads(txt).get('reel_slugs',[]))
        _,C=ls('reels_multi/','/'); old=[c for c in C if c.split('/')[1] not in live]; names={c.split('/')[1] for c in old}
        for q in ('deep_knowledge.json','study/index.json','csat/meta.json','song_search.json','node_covers.json','topic_titles_i18n.json'):
            t=s3.get_object(Bucket=BK,Key=q)['Body'].read().decode('utf-8','replace'); assert not ('_img_backup' in t or '_png_backup' in t or any(('/'+n+'/') in t or ('"'+n+'"') in t for n in names)),'a live list uses one of these'; say('live list checked, not used there')
        assert len(old) in (0,487),('unexpected number of old reels',len(old))
        with TP(12) as x: K=[k for q,_ in x.map(ls,old+['_img_backup/','covers/_png_backup/']) for k in q]
        assert all((k['Key'].startswith(('_img_backup/','covers/_png_backup/')) or (k['Key'].startswith('reels_multi/') and k['Key'].split('/')[1] not in live)) for k in K); assert len(K)<=26750,len(K)
        say('live reels protected',len(live),'old reels',len(old),'groups',dict(collections.Counter(k['Key'].split('/')[0] for k in K))); return K
K=listing(); say('R2 work files now',len(K),f"{sum(k['Size'] for k in K)/1e9:.2f} GB",'| list calls',pages[0],'| proof records',len(P))
OK=[];NO=collections.Counter();NOB=0; WEEK=0
for k in K:
    e=k['ETag'].strip('"'); s=k['Size']; r=P.get(k['Key']); at=None
    if re.fullmatch('[0-9a-f]{32}',e): at=MD.get((e,s))                                     # etag is the file's md5
    if not at and r and r['etag']==e and r['size']==s: at=MD.get((r['md5'],s))              # read in full earlier, unchanged since
    if at: OK.append((k['Key'],s,e,at))
    else: NO['empty' if s==0 else 'new or changed' if k['LastModified'].timestamp()>1766466000+365*86400 else 'no proof']+=1; NOB+=s
say('may be deleted',len(OK),f"{sum(o[1] for o in OK)/1e9:.2f} GB",'| kept',sum(NO.values()),dict(NO),f'{NOB/1e9:.4f} GB')
new=max(k['LastModified'] for k in K); say('newest work file on R2',new.strftime('%d %b %H:%M'),'UTC; changed in last 24h',sum(time.time()-k['LastModified'].timestamp()<86400 for k in K))
if MODE=='delete':
    os.makedirs('/tmp/del',exist_ok=True); n=f'/tmp/del/r2_deleted_{SET}_{time.strftime("%d%H%M%S")}.jsonl'; open(n,'w',encoding='utf-8').write('\n'.join(json.dumps({'key':a,'size':b,'etag':c,'at':d},ensure_ascii=False) for a,b,c,d in OK)+'\n')
    assert rc('copy','/tmp/del',S+'deleted_lists/')==0 and rc('check','/tmp/del',S+'deleted_lists/','--one-way')==0,'list not saved'; say('names list saved on Drive')
    C=collections.Counter()
    def d(B):
        r=s3.delete_objects(Bucket=BK,Delete={'Objects':[{'Key':b[0]} for b in B],'Quiet':False}); return len(r.get('Deleted',[])),len(r.get('Errors',[]))
    with TP(6) as x:
        for a,b in x.map(d,[OK[i:i+1000] for i in range(0,len(OK),1000)]): C['ok']+=a; C['error']+=b
    say('deleted',dict(C),'of',len(OK)); K=listing(); say('R2 work files after',len(K),f"{sum(k['Size'] for k in K)/1e9:.4f} GB")
say('END',MODE)
