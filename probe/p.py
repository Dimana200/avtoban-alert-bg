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
home=get("https://bgtoll.bg/")
L=[l for l in links(home,"https://bgtoll.bg/") if W.search(urllib.parse.unquote(l[0])+l[1])]
for l in L: print("LINK",*l)
seen=set()
for u,_ in L[:8]:
    if "bgtoll.bg" not in u or u.split("#")[0] in seen or re.search(r"\.(pdf|docx?|zip)$",u): continue
    seen.add(u.split("#")[0]); h=get(u)
    for m in sorted(set(re.findall(r"""["'`]((?:https?:)?/?[^"'`\s<>]*(?:feed=|/data|\.json|api/|weather|meteo)[^"'`\s<>]*)["'`]""",h)))[:60]: print("  URL",m[:250])
    for m in sorted(set(re.findall(r'<(?:script|iframe)[^>]+src="([^"]+)"',h)))[:40]: print("  SRC",m[:200])
    t=re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>"," ",h,flags=re.S)
    for m in re.finditer(r"[^.\n]{0,160}(?:CC BY|лиценз|свободно|условия за ползване|източник)[^.\n]{0,200}",t,re.I): print("  TXT",re.sub(r"\s+"," ",m[0])[:360])
print("=====2")
h=get("https://bgtoll.bg/otvoreni-danni")
b=re.sub(r"<script.*?</script>|<style.*?</style>","",h,flags=re.S)
i=b.find('meteorologichni-danni-ot-ptnata-mrezha"') 
b=re.sub(r'<a[^>]+href="([^"]+)"[^>]*>',r' [\1] ',b[max(0,i-200):]); print(re.sub(r"(\s|&nbsp;)+"," ",re.sub(r"<[^>]+>"," ",b))[:14000].replace(". ",".\n"))
