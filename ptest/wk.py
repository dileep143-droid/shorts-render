import sys,time,json
from playwright.sync_api import sync_playwright
q=lambda v,p:sorted(v)[min(len(v)-1,int(len(v)*p))] if v else -1
name,mode,dev,mb=sys.argv[1:5]; FAIL=len(sys.argv)>5
with sync_playwright() as p:
    b=p.webkit.launch(); c=b.new_context(**p.devices[dev]); g=c.new_page(); err=[]; g.on('pageerror',lambda e:err.append(str(e)[:90]))
    if float(mb): s=c.new_cdp_session(g); s.send('Network.enable'); s.send('Network.emulateNetworkConditions',{'offline':False,'latency':80,'downloadThroughput':float(mb)*125000,'uploadThroughput':125000})
    cnt={}
    def brk(rt):
        u=rt.request.url; cnt[u]=cnt.get(u,0)+1
        rt.fulfill(status=522,body='x') if cnt[u]==1 else rt.continue_()
    if FAIL: g.route('**/*.bin',brk); g.route('**/*.m4a',brk)
    t0=time.time(); g.goto('https://reel-player-test-1223.pages.dev/?m='+mode); g.wait_for_function("typeof R!='undefined'&&R&&cur>=0&&V.some(v=>v.ready)",timeout=50000); g.click('#p'); g.wait_for_function("au.currentTime>.15&&!V[on].paused",timeout=50000); f=time.time()-t0
    g.wait_for_timeout(14000); g.screenshot(path='shot_webkit.png',full_page=True); w1=g.evaluate('LOG.wait'); c0=g.evaluate('cur'); t1=time.time(); g.evaluate("setLang('hi')"); g.wait_for_function("lang=='hi'&&!au.paused&&!au.muted&&!V[on].paused&&V[on].currentTime>0",timeout=50000); lt=time.time()-t1; c1=g.evaluate('cur')
    g.wait_for_timeout(5000); g.evaluate('seek(.75)'); t2=time.time(); g.wait_for_timeout(150); g.wait_for_function("!au.paused&&!V[on].paused&&V[on].ready",timeout=50000); sk=time.time()-t2; g.wait_for_function('au.ended',timeout=25000)
    r=g.evaluate("({ok:cur==R.n-1,s:LOG.sync,w:LOG.wait,ms:LOG.waitMs,st:LOG.status,mb:LOG.bytes/1e6,rt:LOG.retry})")
    print(f"RESULT WebKit {name} start {f:.1f}s | waits in first 14 s {w1} | Hindi after {lt:.1f}s (clip {c0+1}->{c1+1}) | skip {sk:.1f}s | reached last clip {r['ok']} | apart typical {q(r['s'],.5)*1000:.0f} ms, 95% {q(r['s'],.95)*1000:.0f} ms | total waits {r['w']} | {r['mb']:.1f} MB | retries {r['rt']} | {r['st']} | errors {err}",flush=True); b.close()
