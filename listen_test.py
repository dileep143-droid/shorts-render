import subprocess,os,glob,json,time,threading,tarfile
os.makedirs('/tmp/out',exist_ok=True); W='/tmp/out/'; T0=time.time()
def sh(c,t=5400,env=None):
    r=subprocess.run(c,shell=True,capture_output=True,text=True,timeout=t,env={**{k:v for k,v in os.environ.items() if k!='DRIVE_LANE'},**(env or {})}); print(round(time.time()-T0),'$',c[:110],'rc',r.returncode,'\n',(r.stdout[-700:]+r.stderr[-1500:]) if r.returncode else r.stdout[-300:],flush=True); return r.returncode
import sys,io; from google.oauth2.credentials import Credentials; from googleapiclient.discovery import build; from googleapiclient.http import MediaIoBaseDownload,MediaFileUpload
c=json.loads(os.environ['DRIVE_LANE']); d=build('drive','v3',credentials=Credentials(None,refresh_token=c['refresh_token'],token_uri='https://oauth2.googleapis.com/token',client_id=c['client_id'],client_secret=c['client_secret'],scopes=['https://www.googleapis.com/auth/drive.file']),cache_discovery=False)
TAG=sys.argv[1]; assert TAG.replace('_','').isalnum(); q=d.files().list(q=f"name='asrchk_{TAG}.bin' and trashed=false",fields='files(id,size)').execute()['files']; r=io.FileIO('/tmp/b.bin','wb'); g=MediaIoBaseDownload(r,d.files().get_media(fileId=q[0]['id']),chunksize=8<<20); ok=False
while not ok: _,ok=g.next_chunk()
r.close(); os.makedirs('/tmp/a',exist_ok=True); os.makedirs('/tmp/w',exist_ok=True); tarfile.open('/tmp/b.bin').extractall('/tmp',filter='data'); S=sorted(glob.glob('/tmp/a/*.mp3'))
for f in S: subprocess.run(['ffmpeg','-v','error','-y','-i',f,'-ac','1','-ar','16000','/tmp/w/'+os.path.basename(f)[:-4]+'.wav'],check=True)
print('clips',len(S),flush=True); sh('pip install -q uv; nproc; df -h / | tail -1')
HEAD='''import glob,json,os,time,sys
F=sorted(glob.glob('/tmp/w/*.wav')); LG=lambda f:os.path.basename(f).split('_')[0]; W='/tmp/out/'
def save(name,R,load,t): json.dump(dict(engine=name,load=load,seconds=t,text=R),open(W+name+'.json','w'),ensure_ascii=False); print(name,'clips',len(R),'load',round(load),'run',round(t),flush=True)
'''
open('/tmp/run_whisper.py','w').write(HEAD+'''
import torch,soundfile as sf
from transformers import WhisperForConditionalGeneration as M,WhisperProcessor as P
t=time.time(); n='vasista22/whisper-telugu-medium'; p=P.from_pretrained(n); m=M.from_pretrained(n).eval(); torch.set_num_threads(4); L=time.time()-t; t=time.time(); R={}
from transformers import GenerationConfig as GC; m.generation_config=GC.from_pretrained('openai/whisper-medium'); m.config.forced_decoder_ids=None; m.config.suppress_tokens=None; m.config.begin_suppress_tokens=None
for f in F:
    x=p(sf.read(f)[0],sampling_rate=16000,return_tensors='pt').input_features
    with torch.inference_mode(): o=m.generate(x,language='te',task='transcribe',max_new_tokens=220,num_beams=1)
    R[os.path.basename(f)[:-4]]=p.batch_decode(o,skip_special_tokens=True)[0]
save('whisperte',R,L,time.time()-t)
''')
open('/tmp/run_nemo.py','w').write(HEAD+'''
import torch,nemo.collections.asr as A
t=time.time(); m=A.models.ASRModel.restore_from('/tmp/multi.nemo',map_location='cuda' if torch.cuda.is_available() else 'cpu'); m.eval(); m.freeze(); L=time.time()-t
def txt(o):
    while isinstance(o,(list,tuple)): o=o[0] if o else ''
    return o if isinstance(o,str) else getattr(o,'text',str(o))
for dec in ('ctc','rnnt'):
    try:
        m.cur_decoder=dec; R={}; t=time.time()
        for f in F: R[os.path.basename(f)[:-4]]=txt(m.transcribe([f],batch_size=1,language_id=LG(f)))
        save('indic_'+dec,R,L,time.time()-t)
    except Exception as e: import traceback; traceback.print_exc()
''')
open('/tmp/run_omni.py','w').write(HEAD+'''
from omnilingual_asr.models.inference.pipeline import ASRInferencePipeline
N=dict(te='tel_Telu',hi='hin_Deva',ta='tam_Taml',kn='kan_Knda',ml='mal_Mlym')
for card in ('omniASR_CTC_1B_v2',):
    try:
        t=time.time(); p=ASRInferencePipeline(model_card=card); L=time.time()-t; t=time.time(); R={}
        for f,o in zip(F,p.transcribe(F,lang=[N[LG(f)] for f in F],batch_size=4)): R[os.path.basename(f)[:-4]]=o if isinstance(o,str) else str(o)
        save('omni',R,L,time.time()-t); del p
    except Exception as e: import traceback; traceback.print_exc()
''')
def whisper(): sh('uv venv -q --python 3.11 /tmp/vw && uv pip install -q --python /tmp/vw/bin/python --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match torch==2.6.0+cpu "transformers==4.49.0" "numpy<2.3" soundfile'); sh('/tmp/vw/bin/python /tmp/run_whisper.py',7200)
def nemo():
    sh('wget -q -O /tmp/multi.nemo https://objectstore.e2enetworks.net/indicconformer/models/indicconformer_stt_multi_hybrid_rnnt_600m.nemo; ls -la /tmp/multi.nemo')
    sh('sudo apt-get install -y -q libsndfile1 sox > /dev/null 2>&1; uv venv -q --python 3.10 /tmp/vn && uv pip install -q --python /tmp/vn/bin/python "setuptools<70" wheel Cython packaging "numpy<2" torch==2.4.1 torchaudio==2.4.1 && uv pip install -q --python /tmp/vn/bin/python --no-build-isolation-package youtokentome "nemo_toolkit[asr] @ git+https://github.com/AI4Bharat/NeMo.git@nemo-v2" "huggingface_hub<0.24" "transformers<4.45" "pytorch-lightning==2.4.0" "lightning==2.4.0" "torchmetrics<1.5" "pyarrow<19" "datasets<3"')
    sh('/tmp/vn/bin/python -c "import nemo.collections.asr" 2>&1 | tail -3; /tmp/vn/bin/python -m pip --version; uv pip list --python /tmp/vn/bin/python 2>/dev/null | grep -iE "lightning|numpy|hydra|omega|nemo|torch"'); sh('/tmp/vn/bin/python /tmp/run_nemo.py',env={'CUDA_VISIBLE_DEVICES':'1' if os.path.exists('/dev/nvidia1') else '0'})
def omni():
    sh('sudo apt-get install -y -q libsndfile1 > /dev/null 2>&1; uv venv -q --python 3.11 /tmp/vo && uv pip install -q --python /tmp/vo/bin/python --index-strategy unsafe-best-match --extra-index-url https://download.pytorch.org/whl/cpu --extra-index-url https://fair.pkg.atmeta.com/fairseq2/whl/pt2.8.0/cpu torch==2.8.0+cpu torchaudio==2.8.0+cpu omnilingual-asr pyarrow==20.0.0'); sh('/tmp/vo/bin/python /tmp/run_omni.py',4000)
def safe(f):
    try: f()
    except Exception as e: print(f.__name__,type(e).__name__,str(e)[:300],flush=True)
SAVED=set()
def up(f):   # fresh Drive connection for every upload: the first one is stale after a long check
    for i in range(6):
        try:
            D=build('drive','v3',credentials=Credentials(None,refresh_token=c['refresh_token'],token_uri='https://oauth2.googleapis.com/token',client_id=c['client_id'],client_secret=c['client_secret'],scopes=['https://www.googleapis.com/auth/drive.file']),cache_discovery=False)
            nm=f'asrchk_{TAG}_'+os.path.basename(f)
            if not D.files().list(q=f"name='{nm}' and trashed=false",fields='files(id)').execute()['files']: D.files().create(body=dict(name=nm,parents=[c['folder']]),media_body=MediaFileUpload(f),fields='id').execute(num_retries=3)
            SAVED.add(f); print('saved',os.path.basename(f),flush=True); return
        except Exception as e: print('upload retry',type(e).__name__,flush=True); time.sleep(10*(i+1))
def watch():
    while True:
        time.sleep(20)
        for f in glob.glob(W+'*.json'):
            if f not in SAVED and time.time()-os.path.getmtime(f)>15: up(f)
threading.Thread(target=watch,daemon=True).start(); safe({'whisper':whisper,'omni':omni}[sys.argv[2]]); t9=time.time()
while len(SAVED)<len(glob.glob(W+'*.json')) and time.time()-t9<600: time.sleep(5)
print('ALL END',round(time.time()-T0)); sys.stdout.flush(); os._exit(0 if len(SAVED)==1 else 1)
