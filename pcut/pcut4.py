# GitHub: the clearest horizontal picture for each of the 8 stops of a film -> zips on Drive
import os,sys,json,io,time,gzip,zipfile,re,subprocess,urllib.request,threading
from concurrent.futures import ThreadPoolExecutor as TP
from PIL import Image,ImageStat,ImageFilter
from google.oauth2.credentials import Credentials;from googleapiclient.discovery import build;from googleapiclient.http import MediaIoBaseUpload as U
d=build('drive','v3',credentials=Credentials.from_authorized_user_info(json.loads(os.environ['DRIVE_APP'])),cache_discovery=False);FO=os.environ['FOLDER'];K=int(os.environ['PART']);N=int(os.environ['PARTS'])
f=d.files().list(q=f"'{FO}' in parents and name='pcut_job_n.json.gz' and trashed=false",orderBy='createdTime desc',fields='files(id)').execute()['files'][0];JB=json.loads(gzip.decompress(d.files().get_media(fileId=f['id']).execute()));W=sorted(JB['films'])[K::N]
def get(u,r):
    for i in range(5):
        try:return urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Range':f'bytes={r[0]}-{r[0]+r[1]-1}'}),timeout=40).read()
        except Exception:
            if i==4:raise
            time.sleep(3*(i+1))
def score(im):
    g=im.convert('L');a=ImageStat.Stat(g);e=ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).mean[0];return min(a.mean[0],110)/110*(min(a.stddev[0],60)/60)*(min(e,16)/16+.3)
def one(x):
    s,j,C=x;best=None
    for n,r in C[:4]:
        p=f'/tmp/{s}_{j}.mp4';open(p,'wb').write(get(JB['url'][s],r));o=subprocess.run(['ffmpeg','-v','error','-i',p,'-vf','fps=1,scale=480:-2','-frames:v','4','-f','image2pipe','-c:v','ppm','-'],capture_output=True).stdout;os.remove(p);k=0
        while o[k:k+2]==b'P6':
            h=re.match(rb'P6\s(\d+) (\d+)\s255\s',o[k:k+40]);w,hh=int(h[1]),int(h[2]);im=Image.frombytes('RGB',(w,hh),o[k+h.end():k+h.end()+w*hh*3]);k+=h.end()+w*hh*3
            if w<hh:y=int(hh*.42-w*9/32);im=im.crop((0,y,w,y+int(w*9/16)))
            z=score(im)
            if best is None or z>best[0]:best=(z,im,n)
        if best and best[0]>.62:break
    b=io.BytesIO();best[1].resize((480,270),Image.LANCZOS).save(b,'WEBP',quality=76);return s,j,b.getvalue(),round(best[0],2),best[2]
t=time.time();bad=[];tot=0
def safe(x):
    try:return one(x)
    except Exception as e:bad.append((x[0],x[1],repr(e)[:80]))
# covers of all films first, then the other stops; every 160 pictures are saved at once
T=sorted(((s,j,C) for s in W for j,C in enumerate(JB['films'][s])),key=lambda x:(x[1]>0,x[0],x[1]))
with TP(8) as e:
    for c in range(0,len(T),160):
        b=io.BytesIO();z=zipfile.ZipFile(b,'w');I={}
        for r in e.map(safe,T[c:c+160]):
            if r:z.writestr(f'{r[0]}/p{r[1]}.webp',r[2]);I[f'{r[0]}/{r[1]}']=r[3:]
        if not I:print('NOTHING GOOD',bad[:3]);sys.exit(1)
        z.writestr('info.json',json.dumps(dict(i=I,bad=bad)));z.close();tot+=len(I)
        d.files().create(body={'name':f'pcut_out_{K+100}_{c//160}.zip','parents':[FO]},media_body=U(io.BytesIO(b.getvalue()),'application/octet-stream')).execute(num_retries=6);print(tot,'of',len(T),round(time.time()-t),flush=True)
print('END',tot,'bad',len(bad),bad[:5])
