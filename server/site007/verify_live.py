"""External HTTPS readback of all allowlisted changed files; no redirects off host."""
import hashlib
import json
import sys
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from urllib.error import HTTPError

HOST="https://xn--80aaal6bitebn.xn--p1ai"
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
def check(receipt):
    opener=build_opener(NoRedirect())
    files=receipt["files"]
    from release import FILES
    if set(files)!=set(FILES): raise ValueError("unexpected receipt")
    for name,expected in files.items():
        path="/" if name=="index.html" else "/"+name.removesuffix("index.html")
        req=Request(HOST+path,headers={"Cache-Control":"no-cache","Accept-Encoding":"identity"})
        try:
            response=opener.open(req,timeout=12)
        except HTTPError as exc:
            if name=="404.html" and exc.code==404:
                response=exc
            else:
                raise
        with response:
            if response.code not in ((200,404) if name=="404.html" else (200,)):
                raise ValueError("HTTP mismatch "+name)
            data=response.read(5_000_001)
            if len(data)>5_000_000 or hashlib.sha256(data).hexdigest()!=expected:
                raise ValueError("HTTPS SHA mismatch: "+name)
    print("LIVE_SHA_MATCH "+str(len(files)))
if __name__=="__main__":
    with open(sys.argv[1],encoding="utf-8") as f: check(json.load(f))
