import json,time,subprocess,urllib.request,sys,websocket
sh=lambda *a:subprocess.run(['adb',*a],capture_output=True,text=True,timeout=90).stdout.strip()
api=sys.argv[1]; sh('root'); time.sleep(4); sh('wait-for-device'); sh('shell','echo "chrome --disable-fre --no-default-browser-check --no-first-run" > /data/local/tmp/chrome-command-line'); sh('shell','am','set-debug-app','--persistent','com.android.chrome'); U='https://reel-player-test-1223.pages.dev/?m=multi'
v=[l.strip() for l in sh('shell','dumpsys','package','com.android.chrome').splitlines() if 'versionName' in l][:1]; wv=[l.strip() for l in sh('shell','dumpsys','package','com.google.android.webview').splitlines() if 'versionName' in l][:1]; print('Android',sh('shell','getprop','ro.build.version.release'),'Chrome',v,'WebView',wv,flush=True)
sh('shell','am','start','-a','android.intent.action.VIEW','-n','com.android.chrome/com.google.android.apps.chrome.Main','-d',"'"+U+"'"); sh('forward','tcp:9222','localabstract:chrome_devtools_remote'); pg=None
for _ in range(40):
    try:
        pg=[p for p in json.load(urllib.request.urlopen('http://127.0.0.1:9222/json',timeout=5)) if 'reel-player' in p.get('url','')]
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
L=until("typeof R!='undefined'&&!!R&&cur>=0&&V.some(v=>v.ready)"); J("document.getElementById('p').click()"); S=until("au.currentTime>.15&&!V[on].paused&&V[on].currentTime>0"); time.sleep(12); a=J("[au.currentTime,cur,LOG.wait]"); J("[...document.querySelectorAll('.l')].find(b=>b.dataset.l=='hi').click()"); H=until("lang=='hi'&&!au.paused&&!au.muted&&!V[on].paused&&V[on].currentTime>0"); time.sleep(4); J('seek(.75)'); time.sleep(.5); K=until("!au.paused&&!V[on].paused&&V[on].ready"); E=until('au.ended',50)
z=J("({last:cur==R.n-1,w:LOG.wait,rt:LOG.retry,st:LOG.status,sync:LOG.sync.slice().sort((a,b)=>a-b)[Math.floor(LOG.sync.length/2)],ua:navigator.userAgent,msg:document.getElementById('m').textContent})"); subprocess.run('adb exec-out screencap -p > shot.png',shell=True)
print('RESULT Android API',api,'| loaded',L,'| playing',S,'| after 12 s',a,'| Hindi',H,'| skip',K,'| ended',E,'|',z,flush=True); sys.exit(0 if E is not None and S is not None else 1)
