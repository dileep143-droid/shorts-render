# opens the new app like a phone: taps through every part, plays a song, a reel and a film, and says what really moved. argv: device name | engine | speed (full, slow)
import sys,json,time
from playwright.sync_api import sync_playwright
DEV,ENG,SP=sys.argv[1:4];U=__import__('os').environ['APPU'];R={};ER=[]
with sync_playwright() as p:
    b=p.webkit.launch() if ENG=='webkit' else p.chromium.launch(channel='chrome',args=['--autoplay-policy=user-gesture-required']);d=dict(p.devices[DEV]) if DEV in p.devices else dict(viewport=dict(width=320,height=568),device_scale_factor=2,is_mobile=True,has_touch=True);d.pop('default_browser_type',None)
    c=b.new_context(**d);g=c.new_page();g.set_default_timeout(45000);g.on('pageerror',lambda e:ER.append('page: '+str(e)[:160]));g.on('console',lambda m:ER.append('console: '+m.text[:160]) if m.type=='error' else 0)
    if SP=='slow':s=c.new_cdp_session(g);s.send('Network.enable');s.send('Network.emulateNetworkConditions',dict(offline=False,latency=150,downloadThroughput=1.0e6/8,uploadThroughput=4e5/8))
    def step(n,f):
        t=time.time()
        try:r=f()
        except Exception as e:r='FAIL '+str(e).split('\n')[0][:140]
        R[n]=[r,round(time.time()-t,1)];print('RESULT',DEV,ENG,SP,n,'|',r,'|',R[n][1],'s',flush=True)
    J=g.evaluate;wf=lambda s,t=45000:g.wait_for_function(s,timeout=t)
    wide=lambda:J("document.documentElement.scrollWidth>innerWidth+1")
    def first():g.goto(U,timeout=90000);wf("document.querySelectorAll('[data-l]').length==6",90000);g.locator('[data-l="1"]').click();g.locator('[data-j="0"]').click();g.locator('#m [data-s]').first.click();g.locator('#m [data-e]').first.click();g.locator('#m .op').first.click();g.wait_for_selector('#an .card');return 'language, job, state, exam, first question ok'
    def first_film():
        g.locator('#st').click();wf("APP.FM()&&APP.FM().pos()>2.5&&document.querySelector('#film video.v')&&document.querySelector('#film video.v').currentTime>.3",90000);a=J("APP.FM().pos()");time.sleep(3);b_=J("APP.FM().pos()");v=J("document.querySelector('#film video.v').videoWidth");g.locator('#film #x').evaluate('e=>e.click()');g.wait_for_selector('#hm');g.locator('#hm').click();wf("document.getElementById('td')");return f'sound and picture move: {a:.1f} to {b_:.1f} s, picture {v}' if b_>a+1 else 'FAIL film stands still'
    def scr(n,a,sel,mx=45000):
        J(f"APP.go({json.dumps(n)},...{json.dumps(a)})");g.wait_for_selector(sel,timeout=mx);time.sleep(1);w=wide();return 'ok'+(' TOO WIDE' if w else '')
    def sng():
        scr('songs',[],'.sg6');g.locator('.sg6').first.click();wf("document.getElementById('au').currentTime>3",60000);return f"plays, {J('document.getElementById(`au`).currentTime'):.1f} s, words: {bool(J('document.getElementById(`w0`).textContent+document.getElementById(`w1`).textContent'))}"
    def rl():
        J("document.getElementById('au').pause()");scr('short',[],'.rl6');g.locator('.rl6').first.click();wf("document.querySelector('.rv6 video').currentTime>1&&+document.querySelector('.rv6 input').value>5",60000);r='picture and voice move';J("history.back()");time.sleep(1);return r
    def films():
        S=J("fetch('packs.json').then(r=>r.json()).then(z=>Object.keys(z.R))");n=int(sys.argv[4]) if len(sys.argv)>4 else 0;k=3 if SP=='slow' else 6;L=S[n::max(1,len(S)//k)][:k];ok=0;bad=[]
        for s in L:
            try:
                J(f"APP.go('t5','{s}')");g.locator('#g4').click();wf("APP.FM()&&APP.FM().pos()>2&&document.querySelector('#film video.v')&&document.querySelector('#film video.v').currentTime>.2",70000);ok+=1
            except Exception as e:bad.append(s)
            J("APP.OV.length&&history.back()");time.sleep(.8)
        return f'{ok} of {len(L)} films play'+(f' FAIL {bad}' if bad else '')
    def ques(n,d):
        J(f"APP.go('set',{json.dumps(d)})");g.locator('#m .op').nth(1).click();g.wait_for_selector('#nx');time.sleep(2.5);w=''
        if g.locator('#dw details').count():
            g.locator('#dw summary').click();time.sleep(4);f=g.frame_locator('#gf');w=' drawing, steps: '+str(f.locator('#d i').count());f.locator('#x').click()
        return 'answered'+w
    def mp():
        J("APP.tab('maps')");g.locator('#m [data-m="peaks"]').evaluate('e=>e.click()');g.wait_for_selector('.les');time.sleep(8);f=[f for f in g.frames if 'map_quiz3' in f.url];r='opens' if f and f[0].evaluate("document.body.innerText.length>20") else 'FAIL empty';J('history.back()');time.sleep(1);return r
    step('first minute',first);step('first film',first_film);step('home',lambda:scr('hub',[],'#td'));step('learn',lambda:scr('learn',[],'[data-l6]'));step('subject',lambda:scr('subj',['#0'],'[data-u]'));step('unit',lambda:scr('unit',['H12'],'.fr'));step('song',sng);step('reel',rl);step('films',films)
    ff=J("fetch('packs.json').then(r=>r.json()).then(z=>Object.keys(z.R)[7])");step('GK question',lambda:ques('gk',dict(t='gk',s=ff)));step('Maths question',lambda:ques('m',dict(t='m',k='g01_0_p01_T6')));step('revision',lambda:scr('rev5',[ff],'.card'));step('true or false',lambda:scr('tf5',[ff],'.tfb'))
    step('cards and quizzes',lambda:scr('csub',[0],'#cs [data-k]'));step('mind map',lambda:scr('cv6',[0,0,2],'details'));step('books',lambda:scr('texts',[],'details'));step('moving lessons',lambda:scr('mles',[],'[data-i]'));step('clock',lambda:scr('clock',[],'#a'));step('maps',mp)
    g.screenshot(path='shot.png');b.close()
bad=[k for k,v in R.items() if 'FAIL' in str(v[0]) or 'WIDE' in str(v[0])];print('SUMMARY',DEV,ENG,SP,'good',len(R)-len(bad),'of',len(R),'bad',bad,'errors',len(ER),sorted(set(ER))[:6],flush=True)
