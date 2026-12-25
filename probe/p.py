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



print("=====5"); h=get("https://bgtoll.bg/mto/")
for w in ("surface === 0","surface == 0","surface==0","surface !== 0","ice","м/с","m/s","km/h","км/ч","3.6","NullSurf","stale"):
    for m in list(re.finditer(re.escape(w) if w!="ice" else r"ice(?:Risk|_risk)[^\n]{0,40}(?:surface|<=)",h))[:14]: print("  ",w,"|",re.sub(r"\s+"," ",h[max(0,m.start()-170):m.start()+230]))
