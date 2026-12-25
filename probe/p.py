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


print("=====4")
import datetime; print(datetime.datetime.utcnow())
h=get("https://bgtoll.bg/index.php/mto/data")
print(re.sub(r"\}\s*,\s*\{","},\n{",h)[:60000])
