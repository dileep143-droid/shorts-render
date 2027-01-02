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

w.set_script_timeout(60);w.get(__import__('os').environ['APPU'])
def J(s):
    try:return w.execute_script('return eval(arguments[0])',s)
    except Exception as e:print('note',str(e)[:120],flush=True)
def until(s,t=70):
    t0=time.time()
    while time.time()-t0<t:
        if J(s):return round(time.time()-t0,1)
        time.sleep(.4)
ok=TEST(x['name']+' iOS '+re.sub(r'.*iOS-','',r),J,until,lambda:w.save_screenshot('shot.png'));w.quit();sys.exit(0 if ok else 1)
