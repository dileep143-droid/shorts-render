# 23 Dec, owner-approved step: empty B2, ONLY versions that are proven by content on Drive. usage: b2del23.py <plan|delete> . Public log = counts only.
import os,sys,json,time,subprocess,configparser,base64,urllib.request,urllib.error,threading,collections
from concurrent.futures import ThreadPoolExecutor as TP
MODE=sys.argv[1]; T0=time.time(); ROOT='gdrive,root_folder_id=root:'; S=ROOT+'B2_BACKUP/_STORAGE_1223/'; DEST=ROOT+'B2_BACKUP/B2_OLDVERSIONS_20261223'
def say(*a): print('RESULT',f'{(time.time()-T0)/60:.1f}m',*a,flush=True)
def rc(*a): return subprocess.run(['rclone',*a,'-q','--retries','5','--low-level-retries','20'],stderr=subprocess.DEVNULL).returncode
os.makedirs('/tmp/idx',exist_ok=True); assert rc('copy',S+'index/','/tmp/idx','--include','b2*_*.jsonl')==0
P={}
for f in os.listdir('/tmp/idx'):
    for l in open('/tmp/idx/'+f,encoding='utf-8'):
        r=json.loads(l)
        if r.get('proven') and r.get('at'): P[r['id']]=r
o=subprocess.run(['rclone','lsjson','-R','--files-only','--no-modtime','--no-mimetype',DEST],capture_output=True); assert o.returncode==0
D={x['Path']:x['Size'] for x in json.loads(o.stdout)}; say('proof records',len(P),'files on Drive now',len(D))
if MODE=='verify':   # read everything back from Drive: open every small-file pack; compare the sha1 of every big file
    import tarfile,hashlib
    o=subprocess.run(['rclone','lsjson','-R','--files-only','--hash','--no-modtime','--no-mimetype',DEST],capture_output=True); H={x['Path']:(x.get('Hashes') or {}).get('sha1') for x in json.loads(o.stdout)}
    big=[r for r in P.values() if '::' not in r['at']]; say('big files right',sum(bool(r['sha1']) and H.get(r['at'])==r['sha1'] for r in big),'of',len(big))
    N=collections.defaultdict(dict); [N[r['at'].split('::')[0]].__setitem__(r['at'].split('::',1)[1],r['sha1']) for r in P.values() if '::' in r['at']]
    good=tot=0
    for t,w in sorted(N.items()):
        tot+=len(w); seen=0; rc('copy',DEST+'/_small_files_packed/'+t,'/tmp/t/')
        try:
            with tarfile.open('/tmp/t/'+t) as T:
                for m in T:
                    if m.isfile() and w.get(m.name) and hashlib.sha1(T.extractfile(m).read()).hexdigest()==w[m.name]: seen+=1; w[m.name]=None
            os.remove('/tmp/t/'+t)
        except Exception as e: say('pack problem',type(e).__name__)
        good+=seen; say('packed files right',good,'of',tot)
    say('END verify'); sys.exit(0)
def there(r):   # still on Drive right now
    a=r['at']
    if '::' in a: return D.get('_small_files_packed/'+a.split('::')[0],0)>0
    return D.get(a)==r['size']
c=configparser.ConfigParser(); c.read(os.path.expanduser('~/.config/rclone/rclone.conf')); K=c['b2']
def auth(): return json.load(urllib.request.urlopen(urllib.request.Request('https://api.backblazeb2.com/b2api/v2/b2_authorize_account',headers={'Authorization':'Basic '+base64.b64encode(f"{K['account']}:{K['key']}".encode()).decode()}),timeout=60))
au=auth(); caps=au['allowed']['capabilities']; say('key can delete','deleteFiles' in caps)
def post(u,d):
    for i in range(6):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(au['apiUrl']+'/b2api/v2/'+u,data=json.dumps(d).encode(),headers={'Authorization':au['authorizationToken']}),timeout=90))
        except urllib.error.HTTPError as e:
            if e.code==400 and b'file_not_present' in e.read(): return {'gone':1}
            if i==5: raise
        except Exception:
            if i==5: raise
        time.sleep(2*(i+1))
def listing():
    V=[]
    for b in post('b2_list_buckets',{'accountId':au['accountId']})['buckets']:
        nx={}
        while True:
            r=post('b2_list_file_versions',{'bucketId':b['bucketId'],'maxFileCount':1000,**nx}); V+=[dict(f,bucket=b['bucketName']) for f in r['files']]
            if not r.get('nextFileName'): break
            nx={'startFileName':r['nextFileName'],'startFileId':r['nextFileId']}
    return V
V=listing(); say('B2 now',dict(collections.Counter((f['bucket'],f['action']) for f in V)),f"{sum(f.get('contentLength') or 0 for f in V)/1e9:.2f} GB")
OK=[];NO=[]
for f in V:
    if f['action']!='upload': continue
    r=P.get(f['fileId']); (OK if r and r['name']==f['fileName'] and r['size']==f['contentLength'] and there(r) else NO).append(f)
say('may be deleted',len(OK),f"{sum(f['contentLength'] for f in OK)/1e9:.2f} GB",'| kept, not proven',len(NO),f"{sum(f['contentLength'] for f in NO)/1e9:.4f} GB"); say('kept groups',dict(collections.Counter('in proof list' if f['fileId'] in P else 'no proof' for f in NO)))
if MODE=='delete':
    assert OK and len(NO)<=len(V)*.01,'too many unproven, stop'
    os.makedirs('/tmp/del',exist_ok=True); n=f'/tmp/del/b2_deleted_{time.strftime("%d%H%M%S")}.jsonl'; open(n,'w',encoding='utf-8').write('\n'.join(json.dumps({'id':f['fileId'],'name':f['fileName'],'bucket':f['bucket'],'size':f['contentLength'],'at':P[f['fileId']]['at']},ensure_ascii=False) for f in OK)); assert rc('copy',n,S+'deleted_lists/')==0,'list not saved'; assert rc('check','/tmp/del',S+'deleted_lists/','--one-way')==0,'list differs'; say('list of names saved on Drive')
    C=collections.Counter()
    def d(f):
        try: post('b2_delete_file_version',{'fileName':f['fileName'],'fileId':f['fileId']}); return 'ok'
        except Exception as e: return type(e).__name__
    for i in range(0,len(OK),6000):
        with TP(24) as x: C.update(x.map(d,OK[i:i+6000]))
        say('deleted',dict(C),'of',len(OK))
    V=listing(); say('B2 after',len(V),f"{sum(f.get('contentLength') or 0 for f in V)/1e9:.4f} GB")
say('END',MODE)
