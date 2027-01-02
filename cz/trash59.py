import json,io,os
from cz import dr,X
J=json.load(io.BytesIO(X(dr('DRIVE_LANE').files().get_media(fileId=os.environ['JOB']))));d=dr('DRIVE_BIG');W=J['sizes'];F=[];t=None
while 1:
    x=X(d.files().list(q=f"'{J['big']}' in parents and trashed=false",fields='nextPageToken,files(id,name,size)',pageSize=1000,pageToken=t));F+=x['files'];t=x.get('nextPageToken')
    if not t:break
print('in folder',len(F),'listed',len(W),'other names',[f['name'] for f in F if f['name'][:-4] not in W][:10]);n=0;b=0
for f in F:
    s=f['name'][:-4]
    if s in W and f['name'].endswith('.zip'):X(d.files().update(fileId=f['id'],body={'trashed':True},fields='id'));n+=1;b+=int(f['size'])
print('to trash',n,round(b/1e9,1),'GB; left in folder',len(X(d.files().list(q=f"'{J['big']}' in parents and trashed=false",fields='files(id,name)'))['files']))
