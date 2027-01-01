# clip controller: orders clips, collects results. Texts and state live on Google Drive. Log shows counts only.
import sys,json,time,re,os,collections,gzip,io,urllib.request
exec(open('drive_only.py',encoding='utf-8').read())
class gh:
    @staticmethod
    def g(p,d=None):
        for i in range(6):
            try:
                x=urllib.request.urlopen(urllib.request.Request('https://api.github.com/repos/'+os.environ['GITHUB_REPOSITORY']+p,data=json.dumps(d).encode() if d else None,headers={'Authorization':'Bearer '+os.environ['GITHUB_TOKEN'],'User-Agent':'x','Accept':'application/vnd.github+json'}),timeout=30).read(); return json.loads(x or b'{}')
            except Exception as e:
                if i==5: raise
                time.sleep(5*(i+1))
W_='s2work/ai_lane/workers/'; SOUND='. Sound: only the natural sounds of the scene (wind, water, footsteps, birds, fire, crowd murmur without words). No human speech, no talking, no dialogue, no singing, no narration, no voice-over.'
ACS=['45', '46', '47', '48', '49', '50', '52', '53', '54', '55', '56', '57', '58', '43', '44']; MAXN=int(os.environ.get('CLIP_MAX','0')); PER=int(os.environ.get('CLIP_PER','34')); MAXW=int(os.environ.get('CLIP_WORKERS','15')); ONLY=os.environ.get('CLIP_ONLY','')   # 31 Dec 2026 owner: 14 clip accounts, 10 workers on this account, 20 tabs
def log(*a): print(time.strftime('%H:%M:%S'),*a,flush=True)
S=LaneS3(None,os.environ.get('CLIP_LANE') or None); S.tf=time.time(); FO=os.environ.get('CLIP_FOLDER','').strip()
def ff(n,many=False):   # files of this program in the clips folder
    q=f"name {'contains' if many else '='} '{n}' and trashed=false"; return S._ex(S.d.files().list(q=q,orderBy='modifiedTime desc',pageSize=100,fields='files(id,name,modifiedTime,parents)'))['files']
def rd(i):
    for n in range(5):
        try: return S.d.files().get_media(fileId=i).execute()
        except Exception:
            if n==4: raise
            time.sleep(6)
def wr(b): return MediaIoBaseUpload(io.BytesIO(b),mimetype='application/octet-stream',resumable=False)
SF=ff('clipctl_state3.json.gz'); assert SF,'no state file'; SID=SF[0]['id']; Z=json.loads(gzip.decompress(rd(SID))); LS=[0]
def save(force=False):
    if force or time.time()-LS[0]>90: S._ex(S.d.files().update(fileId=SID,media_body=wr(gzip.compress(json.dumps(Z,ensure_ascii=False).encode())))); LS[0]=time.time()
WT=[j['t'] for j in Z['jobs'].values() if j['st']=='wait']; S.idx={}; S.t=min(WT+[time.time()])-120
stop=lambda:bool(ff('clipctl3_STOP'))
assert S.folder==Z['lane'],'the Drive login here points to another lane folder: nothing was started'
assert gh.g('')['private'] is False   # public repo: no private minutes
P={}
for f in sorted(ff('clipctl_v2texts_',True),key=lambda f:f['name']):
    for r,sh in json.loads(gzip.decompress(rd(f['id']))).items():
        for k,v in sh.items(): P.setdefault(f'{r}/{k}',(lambda w:(w[1]+'\n\n' if len(w)==3 else '')+'Create a video: '+w[-1]+SOUND)(v.split('@@')))   # @@web search request@@ scene
from concurrent.futures import ThreadPoolExecutor
TP=ThreadPoolExecutor(10)
ORDER=[q for q in P if q in Z['jobs']];   # only the share of this program ORDER=sorted(ORDER,key=lambda q:not P[q].startswith('First search the web'));   # logofirst: owner wants to see all logos early
ORDER=ORDER[:MAXN] if MAXN else ORDER; Z['order']=len(ORDER)
for q in ORDER: Z['jobs'].setdefault(q,{'st':'new','try':0,'used':[]})
for a in ACS:   # login files by exact name
    for n in(f's2work/meta_tunnel/ua_{a}.json',f's2work/meta_tunnel/session_{a}.json'):
        z=S._ex(S.d.files().list(q=f"name='{n}' and '{S.folder}' in parents and trashed=false",orderBy='modifiedTime desc',pageSize=1,fields='files(id,name,modifiedTime,size)'))['files']
        if z: S.idx[n]=z[0]
UA={a:json.loads(S.get_object(Bucket='drive',Key=f's2work/meta_tunnel/ua_{a}.json')['Body'].read())['ua'] for a in ACS if f's2work/meta_tunnel/ua_{a}.json' in S.idx and f's2work/meta_tunnel/session_{a}.json' in S.idx}
put=lambda k,d:S.put_object(Bucket='drive',Key=k,Body=json.dumps(d,ensure_ascii=False).encode()); log('clips',len(ORDER),'accounts with login',len(UA)); T0=time.time(); lastr=0; lastl=0
LIMIT=float(os.environ.get('HOURS','4.2'))*3600; halt=0; lasts=0
SEENR={}
while time.time()-T0<LIMIT:
  if time.time()-lasts>240:
    lasts=time.time()
    try: halt=stop()
    except Exception: pass
  if halt: log('stop file seen'); break
  try:
    J=Z['jobs']
    S._refresh(); tr=time.time()
    def rd1(q):   # ten results at the same time (31 Dec: one by one took many minutes)
        try:
            rk=f"s2work/ai_lane/{J[q]['nm']}/result.json"
            f=S._find(rk)
            if not f: return q,None
            c=SEENR.get(rk); mt=f.get('modifiedTime')
            if c and mt and c[0]==mt: return q,c[1]   # unchanged since the last look: not asked again (1 Jan)
            r=json.loads(S.get_object(Bucket='drive',Key=rk)['Body'].read())
            if str(r.get('state','')) in('started','sent') and mt: SEENR[rk]=(mt,r)
            return q,r
        except Exception as e: log('retry read',type(e).__name__); return q,{'state':'sent'}
    for q,r in TP.map(rd1,[q for q in ORDER if J[q]['st']=='wait']):   # answers
        j=J[q]
        if r is not None:
            s=r.get('state','')
            if s in('started','sent'):
                if time.time()-j['t']<50*60: continue
                s='CLIP TIMEOUT (worker)'
            if s=='CLIP LINK' and r.get('saved'): Z.setdefault('nobox',{}).pop(j['a'],None); Z.setdefault('nv',{}).pop(j['a'],None); j.update(st='ok',file=r['saved'],w=r.get('w'),h=r.get('h'),sec=r.get('sec'),mb=round(r.get('bytes',0)/1e6,1),sound=r.get('sound'),min=round((time.time()-j['t'])/60,1)); (Z['redo'].remove(q),j.clear(),j.update({'st':'new','try':0,'used':[]})) if q in Z.get('redo',[]) else None; continue
            if re.search('quota|CLIP_LIMITED',s):   # 31 Dec: only Meta's own words "you reached your limit" count
                try: pg=S.get_object(Bucket='drive',Key=f"s2work/ai_lane/{j['nm']}/page_full.txt")['Body'].read().decode('utf8','ignore')
                except Exception: pg=''
                if not re.search(r"you(.?ve)? (have )?reached (your|the) [\w ]{0,20}limit|wait until tomorrow",pg,re.I):
                    if pg: j['try']+=1; j['why']='could not make it right now'
                    j['st']='new' if j['try']<3 else 'aside'; Z['off'][j['a']]=max(Z['off'].get(j['a'],0),time.time()+900); log('account',j['a'],'false alarm: only one clip failed, worker changed')
                    try: put(f"{W_}w{j['a']}/STOP_{r.get('worker')}",{}); S.delete_object(Bucket='drive',Key=f"s2work/clips/accounts/{j['a']}.json")
                    except Exception as e: log('retry',type(e).__name__)
                    continue
            if re.search('quota|CLIP_LIMITED',s): Z['off'][j['a']]=time.time()+9e8; j['st']='new'; log('account',j['a'],'video limit: not started again (owner 31 Dec)'); continue
            if re.search('NO_VIDEO|no_video',s):   # 1 Jan: one clip's answer 'can't make videos' is not an account stop; 5 workers in a row = look at it
                f=Z.setdefault('nv',{})
                if Z['off'].get(j['a'],0)<time.time(): f[j['a']]=f.get(j['a'],0)+1; Z['off'][j['a']]=time.time()+(900 if f[j['a']]<5 else 9e8); log('account',j['a'],'says no video, rests 15 min, time',f[j['a']]); j['try']+=1; j['why']='no video'
                j['st']='new' if j['try']<3 else 'aside'
                try: put(f"{W_}w{j['a']}/STOP_{r.get('worker')}",{}); S.delete_object(Bucket='drive',Key=f"s2work/clips/accounts/{j['a']}.json")
                except Exception as e: log('retry',type(e).__name__)
                continue
            if re.search('LOGGED|CHECKPOINT',s): Z['off'][j['a']]=time.time()+9e8; j['st']='new'; log('account',j['a'],s[:50],'- needs the owner'); continue
            if 'NO PROMPT BOX' in s or 'account stop' in s:   # 25 Dec: the page had no writing box: account rests 1 hour, second time it waits for the owner; not the clip's fault
                f=Z.setdefault('nobox',{}); 
                if Z['off'].get(j['a'],0)<time.time(): f[j['a']]=f.get(j['a'],0)+1; Z['off'][j['a']]=time.time()+(900 if f[j['a']]<8 else 9e8); log('account',j['a'],'no writing box,','rests 15 min' if f[j['a']]<8 else 'needs the owner')
                j['st']='new'; continue
            j['try']+=1; j['why']=r.get('bad') or s; j['st']='new' if j['try']<3 else 'aside'; log('a clip','again' if j['st']=='new' else 'SET ASIDE')
        elif time.time()-j['t']>75*60: j['st']='new'; j['try']+=1; log('no answer from a worker, sent again')
    tr=time.time()-tr; SEND=[]
    if time.time()-lastr>90:
        lastr=time.time(); runs=[x['display_title'] for st in('in_progress','queued') for x in gh.g(f'/actions/runs?status={st}&per_page=100')['workflow_runs']]; cl={m[1] for x in runs if (m:=re.search(r'/w(\d+)_',x)) and m[1] in ACS}
    left=[q for q in ORDER if J[q]['st']=='new']; left.sort(key=lambda q:bool(J[q].get('used'))); left=left if time.time()-T0<LIMIT-300 else []   # the last 5 minutes only collect; the next run collects the rest
    left=left[:600]; wn=collections.Counter(J[q]['a'] for q in ORDER if J[q]['st']=='wait'); free=[a for a in ACS if a in UA and Z['off'].get(a,0)<time.time()]
    for a in sorted(free,key=lambda a:(a not in cl,wn[a])):   # start workers and give each at most PER open clips
        if not left: break
        if a not in cl:
            if len(cl)>=MAXW: continue   # 25 Dec: 5 at once (6 text + 5 voices + 5 clips leaves room for the voice downloads); rested accounts take turns
            n=f"w{a}_{time.strftime('%d%H%M%S')}"; kk=W_+n+'.json'
            put(kk,{'name':n,'session':f's2work/meta_tunnel/session_{a}.json','ua':UA[a],'tabs':20,'dir':f'{W_}w{a}/','clips':True,'race':False,'lane':'drive','folder':S.folder,'clip_folder':Z['folder'],'idle_min':20,'clip_quota_h':1,'max_min':270,'hard_min':290})
            gh.g('/actions/workflows/meta_clip3.yml/dispatches',{'ref':'main','inputs':{'job':kk}}); runs.append(kk); cl.add(a); log('worker',a,'started'); time.sleep(1)
        while wn[a]<PER and left:
            q=next((x for x in left if a not in J[x]['used']),left[0]); left.remove(q); j=J[q]; r,k=q.split('/'); nm=f"clip25_{r}_{k}_{int(time.time())%1000000}"
            SEND.append((q,f'{W_}w{a}/inbox/{nm}.json',{'kind':'clip','name':nm,'prompt':P[q],'out':f's2work/ai_lane/{nm}/','max_min':25,'clip':{'id':nm,'reel':r,'key':k,'shot':'A','sec':5,'file':f'clip_{r}_{k}.mp4','ref_image_r2_key':None}}))
            j.update(st='wait',a=a,nm=nm,t=time.time(),used=(j['used']+[a])[-6:]); wn[a]+=1
    def sd(x):
        try: put(x[1],x[2]); return None
        except Exception as e: log('retry send',type(e).__name__); return x[0]
    for q in TP.map(sd,SEND):
        if q: J[q]['st']='new'
    save(); c=collections.Counter(J[q]['st'] for q in ORDER)
    if time.time()-lastl>120: lastl=time.time(); log('progress: saved',c['ok'],'of',len(ORDER),'| waiting',c['wait'],'| left',c['new'],'| set aside',c['aside'],'| workers',sorted(cl),'| read s',round(tr),'sent',len(SEND),'| min',round((time.time()-T0)/60,1))
    if not c['new'] and not c['wait']: break
  except Exception as e: log('retry',type(e).__name__)
  time.sleep(15)
save(True); log('CLIPS END',dict(collections.Counter(Z['jobs'][q]['st'] for q in ORDER)))
