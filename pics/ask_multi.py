# tries the same picture tasks on one account after another until each has a new picture. argv: job key
import json,subprocess,sys,os,re
exec(open('drive_only.py',encoding='utf-8').read())
C=json.loads(boot_get(sys.argv[1]));S=LaneS3(None,C['folder']);left=C['items']
for n,(a,ua) in enumerate(C['accounts']):
    if not left:break
    k=f"{sys.argv[1]}_{n}.json";S.put_object(Bucket='drive',Key=k,Body=json.dumps({**{x:C[x] for x in('folder','out','tabs')},'min':9,'a':a,'name':f"{C['name']}_{a}",'session':f's2work/meta_tunnel/session_{a}.json','ua':ua,'items':left}).encode())
    subprocess.run([sys.executable,'ask_worker.py',k]);N=LaneS3(None,C['folder']);rest=[];res=[]
    for i in left:
        try:z=json.loads(N.get_object(Bucket='drive',Key=C['out']+i['id']+'.json')['Body'].read())
        except Exception:z={}
        t=z.get('text','');bad=not z.get('imgs') or re.search(r'reached your limit|quota is exhausted|couldn.t (create|make)|could not (create|make)',t);res.append(bool(bad))
        if bad:rest.append(i)
    left=rest;S.put_object(Bucket='drive',Key=C['out']+'_multi_'+C['name']+f'_{n}.json',Body=json.dumps({'a':a,'left':len(left)}).encode());print('round',n,'left',len(left),flush=True)
S.put_object(Bucket='drive',Key=C['out']+'_multi_'+C['name']+'_end.json',Body=json.dumps({'left':[i['id'] for i in left]}).encode())
