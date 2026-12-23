import subprocess as sp,json,re,sys,time,threading,os,shutil
want=sys.argv[1]; U='https://reel-player-test-1223.pages.dev/?m=multi'; H=os.path.dirname(os.path.abspath(__file__)); BID='test.reel.player'
o=lambda *c,t=300:sp.run(c,capture_output=True,text=True,timeout=t)
D=json.loads(o('xcrun','simctl','list','devices','available','-j').stdout)['devices']; rt=sorted([r for r in D if 'iOS-'+want in r and D[r]],key=lambda r:[int(x) for x in re.findall(r'\d+',r)])
print('iOS here',[r.split('iOS-')[1] for r in D if 'iOS-' in r and D[r]],flush=True); R=rt[-1]; x=next((d for d in D[R] if 'SE' in d['name']),D[R][0]); u=x['udid']; print('RESULT phone',x['name'],R[-8:],flush=True)
arch=os.uname().machine; sdk=o('xcrun','--sdk','iphonesimulator','--show-sdk-path').stdout.strip(); app='/tmp/T.app'; os.makedirs(app,exist_ok=True)
r=o('xcrun','swiftc','-module-name','T','-sdk',sdk,'-target',f'{arch}-apple-ios15.0-simulator',H+'/main.swift','-o',app+'/T'); print('build',r.returncode,r.stderr[-1500:] if r.returncode else '',flush=True)
if r.returncode: sys.exit(1)
import plistlib; plistlib.dump({'CFBundleIdentifier':BID,'CFBundleExecutable':'T','CFBundleName':'T','CFBundlePackageType':'APPL','CFBundleVersion':'1','CFBundleShortVersionString':'1','UILaunchScreen':{},'LSRequiresIPhoneOS':True,'MinimumOSVersion':'15.0'},open(app+'/Info.plist','wb')); o('codesign','-s','-','--force',app)
o('xcrun','simctl','boot',u); o('xcrun','simctl','bootstatus',u,t=600); r=o('xcrun','simctl','install',u,app); print('install',r.returncode,r.stderr[-300:],flush=True)
bad=0
print('RESULT touch tool',o('idb','--companion-path',os.environ['IDBC'],'describe','--udid',u,t=90).stdout[:120].replace(chr(10),' '),flush=True)
for mode in sys.argv[2:]:
    p=sp.Popen(['xcrun','simctl','launch','--console-pty','--terminate-running-process',u,BID,U,mode],stdout=sp.PIPE,stderr=sp.STDOUT,text=True); L=[]
    def rd():
        for l in p.stdout: L.append(l.strip()); print(l.strip()[:900],flush=True)
    th=threading.Thread(target=rd,daemon=True); th.start(); t0=time.time(); n=0; last=0
    while p.poll() is None and time.time()-t0<240 and not any(l.endswith(' END') for l in L):
        time.sleep(1)
        if mode=='tap' and any('READY' in l for l in L) and not any('tap trusted' in l for l in L) and n<8 and time.time()-last>8:
            n+=1; last=time.time(); r=o('idb','--companion-path',os.environ['IDBC'],'ui','tap','--udid',u,'187','200',t=60); print('finger tap',n,r.returncode,r.stderr[-200:],flush=True)
        if len([l for l in L if 'PLAYING' in l])==1 and not os.path.exists(f'shot_{mode}.png'): o('xcrun','simctl','io',u,'screenshot',f'shot_{mode}.png')
    if not any('FINISHED' in l and 'FINISHED null' not in l for l in L): bad+=1; print('RESULT',mode,'did not finish',flush=True); o('xcrun','simctl','io',u,'screenshot',f'shot_{mode}_end.png')
    p.kill()
sys.exit(bad)
