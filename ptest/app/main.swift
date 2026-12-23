import UIKit
import WebKit
setvbuf(stdout, nil, _IONBF, 0)
let A = ProcessInfo.processInfo.arguments; let URLS = A.count > 1 ? A[1] : ""; let FREE = A.count > 2 && A[2] == "free"
let JS = """
(async()=>{const say=x=>webkit.messageHandlers.t.postMessage(x),W=ms=>new Promise(r=>setTimeout(r,ms)),U=async(f,ms)=>{const t0=performance.now();while(performance.now()-t0<ms){try{if(f())return (performance.now()-t0)/1000}catch(e){}await W(50)}return null};
const st=()=>JSON.stringify({cur,want,lang,au:[au.readyState,au.paused,+au.currentTime.toFixed(2)],V:V.map(v=>[v.i,v.ready,v.readyState,v.paused,+v.currentTime.toFixed(2)]),err:LOG.err,fb:LOG.fb,w:LOG.wait});
document.addEventListener('click',e=>say('tap trusted '+e.isTrusted),true);
const L=await U(()=>typeof R!='undefined'&&!!R&&cur>=0&&V.some(v=>v.ready),60000);say('READY '+L+' '+navigator.userAgent.slice(13,60));if(FREE)go();
const ok=()=>!au.paused&&!au.muted&&au.currentTime>.15&&!V[on].paused&&V[on].currentTime>0;
const T0=await U(()=>want,120000),P=await U(ok,15000);say('PLAYING '+P+' '+st());if(P===null){say('END');return}
await W(9000);const c0=cur,t0=au.currentTime;say('after 9 s '+st());setLang('hi');const H=await U(()=>lang=='hi'&&cur>=0&&ok(),15000);say('HINDI '+H+' clip '+(c0+1)+'->'+(cur+1)+' '+st());await W(3000);
seek(.7);const S=await U(()=>cur>=R.n*.5&&ok(),15000);say('SKIP '+S+' '+st());const E=await U(()=>au.ended,60000);const s=LOG.sync.slice().sort((a,b)=>a-b);say('FINISHED '+E+' last clip '+(cur+1)+' of '+R.n+' apart typical '+s[s.length>>1]+' 95% '+s[Math.floor(s.length*.95)]+' '+st());say('END')})()
""".replacingOccurrences(of: "if(FREE)", with: FREE ? "if(true)" : "if(false)")
class VC: UIViewController, WKScriptMessageHandler {
  func userContentController(_ u: WKUserContentController, didReceive m: WKScriptMessage) { print("RESULT", FREE ? "app-setting" : "real-tap", m.body); if "\(m.body)" == "END" { exit(0) } }
  override func viewDidLoad() { super.viewDidLoad(); let c = WKWebViewConfiguration(); c.allowsInlineMediaPlayback = true; c.mediaTypesRequiringUserActionForPlayback = FREE ? [] : .all
    c.userContentController.add(self, name: "t"); c.userContentController.addUserScript(WKUserScript(source: JS, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
    let w = WKWebView(frame: view.bounds, configuration: c); w.autoresizingMask = [.flexibleWidth, .flexibleHeight]; view.addSubview(w); w.load(URLRequest(url: URL(string: URLS)!)); print("app started") }
}
class AD: UIResponder, UIApplicationDelegate { var window: UIWindow?
  func application(_ a: UIApplication, didFinishLaunchingWithOptions o: [UIApplication.LaunchOptionsKey: Any]?) -> Bool { window = UIWindow(frame: UIScreen.main.bounds); window!.rootViewController = VC(); window!.makeKeyAndVisible(); return true } }
UIApplicationMain(CommandLine.argc, CommandLine.unsafeArgv, nil, NSStringFromClass(AD.self))
