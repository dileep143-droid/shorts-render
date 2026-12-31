# measures: size and length of our clips, time and size of 720p versions. Only reads the clips; writes one small result file.
import json,os,sys,time,subprocess,re,statistics as st
from concurrent.futures import ThreadPoolExecutor as T
exec(open('drive_only.py',encoding='utf-8').read())
S=LaneS3(None,sys.argv[1]);d=S.d;F=[]
for off in('2026-12-30T12:00:00','2026-12-31T06:00:00','2026-12-31T19:00:00'):
    F+=d.files().list(q=f"mimeType contains 'video' and trashed=false and modifiedTime>'{off}'",orderBy='modifiedTime',pageSize=14,fields='files(id,name,size)',includeItemsFromAllDrives=True,supportsAllDrives=True).execute(num_retries=5)['files']
F=[f for f in F if int(f.get('size',0))>50000][:40];os.makedirs('/tmp/c',exist_ok=True)
def sh(a):
    t=time.time();r=subprocess.run(a,capture_output=True,text=True);return time.time()-t,r
def get(x):
    i,f=x;S2=LaneS3(None,sys.argv[1]).d if 0 else d;open(f'/tmp/c/{i}.mp4','wb').write(S2.files().get_media(fileId=f['id']).execute(num_retries=5))
t0=time.time();[get(x) for x in enumerate(F)];td=time.time()-t0;P=[]
for i,f in enumerate(F):
    r=json.loads(sh(['ffprobe','-v','error','-show_entries','stream=codec_name,width,height,r_frame_rate,codec_type:format=duration,size,bit_rate','-of','json',f'/tmp/c/{i}.mp4'])[1].stdout);v=[s for s in r['streams'] if s['codec_type']=='video'][0];P.append((v['width'],v['height'],v['r_frame_rate'],v['codec_name'],float(r['format']['duration']),int(r['format']['size'])))
O={'n':len(F),'cpu':os.cpu_count(),'download_s':round(td,1),'forms':sorted({p[:4] for p in P}),'length_mean':round(st.mean(p[4] for p in P),2),'MB_mean':round(st.mean(p[5] for p in P)/1e6,2),'enc':{}}
SC="scale='if(gt(iw,ih),-2,720)':'if(gt(iw,ih),720,-2)'"
for n,a in {'h264 crf26 veryfast':['-c:v','libx264','-preset','veryfast','-crf','26'],'h264 crf26 medium':['-c:v','libx264','-preset','medium','-crf','26'],'h264 crf28 medium':['-c:v','libx264','-preset','medium','-crf','28'],'h265 crf28 fast':['-c:v','libx265','-preset','fast','-crf','28','-tag:v','hvc1','-x265-params','log-level=error']}.items():
    def e(i):return sh(['ffmpeg','-y','-v','error','-i',f'/tmp/c/{i}.mp4','-vf',SC,*a,'-pix_fmt','yuv420p','-c:a','aac','-b:a','64k','-movflags','+faststart',f'/tmp/c/o{i}.mp4'])[1].returncode
    t=time.time()
    with T(4) as x:R=list(x.map(e,range(len(F))))
    dt=time.time()-t;sz=[os.path.getsize(f'/tmp/c/o{i}.mp4') for i in range(len(F))];ss=[]
    for i in range(0,len(F),8):
        q=sh(['ffmpeg','-v','info','-i',f'/tmp/c/o{i}.mp4','-i',f'/tmp/c/{i}.mp4','-lavfi',f"[1:v]{SC}[r];[0:v][r]ssim",'-f','null','-'])[1].stderr;m=re.search(r'All:([0-9.]+)',q);ss.append(float(m[1]) if m else 0)
    O['enc'][n]={'clips_per_min':round(len(F)/dt*60,1),'MB_mean':round(st.mean(sz)/1e6,3),'likeness':round(st.mean(ss),4),'errors':sum(map(bool,R))}
json.dump(O,open('/tmp/r.json','w'));S.put_object(Bucket='drive',Key='comp_test_result.json',Body=json.dumps(O).encode());print('measured',len(F),flush=True)
