"""Optional secondary source. Search public artist/title metadata, confirm IDs before use."""
import json,sys,re,time
from urllib.request import urlopen,Request
from urllib.parse import urlencode
from urllib.error import HTTPError

def fetch(path):
    req=Request('https://lrclib.net/api/'+path,headers={'User-Agent':'HanSojeol local lyric study 1.0'})
    time.sleep(.6)
    with urlopen(req,timeout=12) as response:
        return json.load(response)

def find(i,artist,title):
    data=fetch('search?'+urlencode(dict(artist_name=artist,track_name=title)))
    found={}
    for r in data:
        if not r.get('plainLyrics') and not r.get("instrumental"):
            continue
        k=(r["artistName"],r["trackName"])
        found.setdefault(k,(r["id"],len(r.get("plainLyrics") or ''),r["instrumental"]))
    return [i,[[*k,*v] for k,v in list(found.items())[:5]]]

if __name__=="__main__":
    for q in json.load(sys.stdin):
        try:
            if len(q)==3:
                print(json.dumps(find(*q),ensure_ascii=False))
            else:
                key,track=q
                item=fetch('get/'+str(int(track)))
                if item["id"]!=track or not item.get("plainLyrics"):
                    raise ValueError(track)
                print(json.dumps(dict(key=key,artist=item['artistName'],song=item['trackName'],id=str(track),
                    body=item['plainLyrics'],writer="",url="https://lrclib.net/api/get/"+str(track)),ensure_ascii=False))
        except Exception as e:
            print(q[0],type(e).__name__,getattr(e,'code',''),file=sys.stderr)
