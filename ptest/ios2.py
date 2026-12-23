import json,time,subprocess,sys,re
from selenium import webdriver
from selenium.webdriver.safari.options import Options
from selenium.webdriver.safari.service import Service
want=sys.argv[1]; d=json.loads(subprocess.check_output(['xcrun','simctl','list','devices','available','-j']))['devices']
rt=sorted([k for k in d if 'iOS' in k and any('iPhone' in x['name'] for x in d[k])],key=lambda k:[int(x) for x in re.findall(r'\d+',k)]); print('iOS versions here:',[re.sub(r'.*iOS-','',k) for k in rt],flush=True)
r=rt[0] if want=='old' else rt[-1]; P=[x for x in d[r] if 'iPhone' in x['name']]; x=next((p for p in P if 'SE' in p['name']),P[0]) if want=='old' else P[-1]
subprocess.run(['xcrun','simctl','boot',x['udid']]); subprocess.run(['xcrun','simctl','bootstatus',x['udid']],timeout=600,stdout=subprocess.DEVNULL)
subprocess.run(['xcrun','simctl','openurl',x['udid'],'https://example.com']); time.sleep(45)   # let the simulator and Safari finish their first start
from selenium.webdriver.remote.remote_connection import RemoteConnection
try: RemoteConnection.set_timeout(400)
except Exception as e: print('timeout setting',e)
import socket; socket.setdefaulttimeout(400); print('simulator ready',x['name'],r[-6:],flush=True)
o=Options()
try:
    from selenium.webdriver.remote.client_config import ClientConfig
    CC=ClientConfig(remote_server_addr='http://localhost',timeout=400)
except Exception: CC=None
o.set_capability('platformName','iOS'); o.set_capability('safari:useSimulator',True); o.set_capability('safari:deviceUDID',x['udid'])
for k in range(3):
    try:
        sv=Service(executable_path='/usr/bin/safaridriver'); sv.start(); from selenium.webdriver.remote.webdriver import WebDriver
        CC.remote_server_addr=sv.service_url; w=WebDriver(command_executor=RemoteConnection(client_config=CC),options=o); break
    except Exception as e: print('retry',str(e)[:150],flush=True); time.sleep(20)
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.common.actions.pointer_input import PointerInput
def TAP(w,k=0):   # tap the middle of the picture; other ways if the tool's tap does not arrive
    n=lambda:w.execute_script("return EV.filter(x=>x.startsWith('tap')).length"); n0=n()
    for how in ('click','touch','script')[k:]:
        try:
            if how=='click': w.find_element('id','s').click()
            if how=='touch':
                b=ActionBuilder(w,mouse=PointerInput('touch','f')); b.pointer_action.move_to_location(180,200); b.pointer_action.pointer_down(); b.pointer_action.pause(.08); b.pointer_action.pointer_up(); b.perform()
            if how=='script': w.execute_script("document.getElementById('s').click()")
        except Exception as e: print('tap',how,str(e)[:90],flush=True)
        time.sleep(1)
        if n()>n0: print('RESULT-DIAG tap arrived by',how,flush=True); return
OK=[]
for Q in ('m=multi','m=multi&fb=1','m=one'):
  try:
    w.set_script_timeout(60); w.get('https://backup.reel-player-test-1223.pages.dev/?'+Q); J=lambda s:w.execute_script('return '+s)
    def until(s,t=70):
        t0=time.time()
        while time.time()-t0<t:
            try:
                if J(s): return round(time.time()-t0,1)
            except Exception as e: err=str(e)[:100]
            time.sleep(.2)
        return None
    name=x['name']+' iOS '+re.sub(r'.*iOS-','',r); L=until("typeof R!='undefined'&&!!R&&cur>=0&&V.some(v=>v.ready)"); D=lambda:J("JSON.stringify({cur,want,btn:document.getElementById('p').textContent,au:[au.readyState,au.paused,au.currentTime,au.error&&au.error.code+' '+au.error.message,au.networkState],V:V.map(v=>[v.i,v.ready,v.readyState,v.paused,v.currentTime]),err:LOG.err,ev:window.EV})")
    w.execute_script("window.EV=[];['play','playing','pause','waiting','stalled','error','ended'].forEach(n=>au.addEventListener(n,()=>EV.push(n+' '+au.currentTime.toFixed(2))));document.addEventListener('click',e=>EV.push('tap '+(e.target.id||e.target.tagName)+' trusted '+e.isTrusted),true);scrollTo(0,0)")
    TAP(w); time.sleep(1); print('RESULT-DIAG after 1 s',D(),flush=True); time.sleep(4); print('RESULT-DIAG after 5 s',D(),flush=True)
    if J("au.paused||au.currentTime<.1"): TAP(w,1); time.sleep(3); print('RESULT-DIAG second tap',D(),flush=True)
    S=until("au.currentTime>.15&&!V[on].paused&&V[on].currentTime>0")
    time.sleep(12); a=J("[au.currentTime,cur,LOG.wait]"); w.execute_script("[...document.querySelectorAll('.l')].find(b=>b.dataset.l=='hi').click()"); H=until("lang=='hi'&&!au.paused&&!au.muted&&!V[on].paused&&V[on].currentTime>0"); time.sleep(4); w.execute_script('seek(.75)'); time.sleep(.5); K=until("!au.paused&&!V[on].paused&&V[on].ready"); E=until("au.ended",40)
    z=J("({last:cur==R.n-1,w:LOG.wait,rt:LOG.retry,st:LOG.status,sync:LOG.sync.slice().sort((a,b)=>a-b)[Math.floor(LOG.sync.length/2)],fb:LOG.fb,err:LOG.err,vw:V[on].videoWidth})"); w.save_screenshot('shot_'+str(len(Q))+'.png')
    print('RESULT',name,Q,'| loaded',L,'| playing',S,'| after 12 s',a,'| Hindi',H,'| skip',K,'| ended',E,'|',z,flush=True)
    OK.append(E is not None and S is not None)
  except Exception as e: print('RESULT',Q,'script error',str(e)[:200],flush=True); OK.append(False)
w.quit(); sys.exit(0 if all(OK) else 1)
