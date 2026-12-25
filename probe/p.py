# probe: which public file does bgtoll.bg's weather map read, and what terms does the site state (a few plain GETs)
import re, sys, time, urllib.parse, socket, urllib.request
g=socket.getaddrinfo; socket.getaddrinfo=lambda h,p,f=0,*a,**k:g(h,p,socket.AF_INET,*a,**k)
def get(u):
    time.sleep(2)
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"avtoban-alert-bg/1.0"}),timeout=60)
        b=r.read(); print("GET",u,r.status,r.headers.get("content-type"),r.headers.get("last-modified"),len(b)); return b.decode("utf-8","replace")
    except Exception as e: print("GET",u,"ERR",e); return ""
W=re.compile(r"meteo|weather|времет|метео|услови|лиценз|terms|open-?data|отворени",re.I)
def links(h,base):
    return sorted({(urllib.parse.urljoin(base,m[0]),re.sub(r"<[^>]+>|\s+"," ",m[1]).strip()[:80]) for m in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>',h,re.S)})

print("=====3")
h=get("https://bgtoll.bg/mto/")
for m in sorted(set(re.findall(r"""["'`]([^"'`\s<>]*(?:feed=|data|\.json|api/|mto)[^"'`\s<>]*)["'`]""",h)))[:80]: print("  URL",m[:250])
for m in re.finditer(r"fetch\(|\$\.(?:get|ajax|getJSON)\(|XMLHttpRequest",h): print("  F",re.sub(r"\s+"," ",h[max(0,m.start()-250):m.start()+350]))
for m in re.finditer(r"(?i)(?:risk|риск)[^\n]{0,200}",h[:400000]): print("  R",m[0][:200])
