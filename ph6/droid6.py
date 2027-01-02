import json,time,subprocess,urllib.request,sys,websocket
sh=lambda *a:subprocess.run(['adb',*a],capture_output=True,text=True,timeout=90).stdout.strip()
api=sys.argv[1]; sh('root'); time.sleep(4); sh('wait-for-device'); sh('shell','echo "chrome --disable-fre --no-default-browser-check --no-first-run" > /data/local/tmp/chrome-command-line'); sh('shell','am','set-debug-app','--persistent','com.android.chrome'); U=__import__('os').environ['APPU']
v=[l.strip() for l in sh('shell','dumpsys','package','com.android.chrome').splitlines() if 'versionName' in l][:1]; wv=[l.strip() for l in sh('shell','dumpsys','package','com.google.android.webview').splitlines() if 'versionName' in l][:1]; print('Android',sh('shell','getprop','ro.build.version.release'),'Chrome',v,'WebView',wv,flush=True)
sh('shell','am','start','-a','android.intent.action.VIEW','-n','com.android.chrome/com.google.android.apps.chrome.Main','-d',"'"+U+"'"); sh('forward','tcp:9222','localabstract:chrome_devtools_remote'); pg=None
for _ in range(40):
    try:
        pg=[p for p in json.load(urllib.request.urlopen('http://127.0.0.1:9222/json',timeout=5)) if '/app/index.html' in p.get('url','')]
        if pg: break
    except Exception: pass
    time.sleep(3)
if not pg: subprocess.run('adb exec-out screencap -p > shot.png',shell=True); print('RESULT Android',api,'page did not open'); sys.exit(1)
s=websocket.create_connection(pg[0]['webSocketDebuggerUrl'],timeout=60,suppress_origin=True); n=0
def J(e):
    global n; n+=1; s.send(json.dumps({'id':n,'method':'Runtime.evaluate','params':{'expression':e,'returnByValue':True,'userGesture':True}}))
    while True:
        m=json.loads(s.recv())
        if m.get('id')==n: r=m['result']; return r.get('result',{}).get('value') if 'exceptionDetails' not in r else None
def until(e,t=90):
    t0=time.time()
    while time.time()-t0<t:
        if J(e): return round(time.time()-t0,1)
        time.sleep(.2)

# the same short test on every real system: page, song, reel, film, question
def TEST(name,J,until,shot):
    R=[];T=lambda n,v:(R.append((n,v)),print('RESULT',name,'|',n,'|',v,flush=True))
    T('page opens',until("typeof APP!='undefined'&&document.querySelectorAll('[data-l]').length==6",120))
    J("localStorage.setItem('eo4_ok6','1');localStorage.setItem('eo4_lang','1');APP.setL(1);APP.tab('hub');1");T('home',until("!!document.getElementById('td')",60))
    J("APP.go('songs');1");T('song list',until("!!document.querySelector('.sg6')",60));J("document.querySelector('.sg6').click();1");T('song plays',until("document.getElementById('au').currentTime>2",60));J("document.getElementById('au').pause();1")
    J("APP.go('short');1");T('reel list',until("!!document.querySelector('.rl6')",60));J("document.querySelector('.rl6').click();1");T('reel picture and voice',until("!!document.querySelector('.rv6 video')&&document.querySelector('.rv6 video').currentTime>1&&+document.querySelector('.rv6 input').value>3",70));J("history.back();1");time.sleep(1.5)
    J("fetch('packs.json').then(function(r){return r.json()}).then(function(z){window.FS6=Object.keys(z.R)});1");until("!!window.FS6",60)
    for k in(3,200,400):
        J(f"APP.go('t5',FS6[{k}]);1");until("!!document.getElementById('g4')",60);J("document.getElementById('g4').click();1");T(f'film {k}',until("!!APP.FM()&&APP.FM().pos()>2&&!!document.querySelector('#film video.v')&&document.querySelector('#film video.v').currentTime>.2",80))
        if k==3:shot()
        J("APP.OV.length&&history.back();1");time.sleep(1.5)
    J("APP.go('set',{t:'gk',s:FS6[3]});1");until("!!document.querySelector('#m .op')",60);J("document.querySelector('#m .op').click();1");T('question answered',until("!!document.querySelector('#an .card')",20))
    bad=[n for n,v in R if v is None];print('SUMMARY',name,'good',len(R)-len(bad),'of',len(R),'bad',bad,J("navigator.userAgent"),flush=True);return not bad

ok=TEST('Android '+sh('shell','getprop','ro.build.version.release'),J,until,lambda:subprocess.run('adb exec-out screencap -p > shot.png',shell=True));sys.exit(0 if ok else 1)
