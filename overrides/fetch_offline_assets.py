#!/usr/bin/env python3
"""Build-time only, deterministic official model URLs and SHA-256 checks."""
import concurrent.futures, hashlib, json, pathlib, sys, urllib.request, urllib.error, time
here=pathlib.Path(__file__).parent
target=pathlib.Path(sys.argv[1])/"app/src/main/assets/offline"
target.mkdir(parents=True,exist_ok=True)
manifest=json.loads((here/"offline_assets.json").read_text())
def fetch_once(item):
 dst=target/item["name"];dst.parent.mkdir(parents=True,exist_ok=True)
 digest=hashlib.sha256()
 with urllib.request.urlopen(item["url"],timeout=120) as r, dst.open("wb") as f:
  while chunk:=r.read(1024*1024):
   digest.update(chunk);f.write(chunk)
 assert dst.stat().st_size==item["size"],str(dst)
 assert digest.hexdigest()==item["sha256"],str(dst)
 print(item["name"],item["size"],digest.hexdigest(),flush=True)
def fetch(item):
 try:fetch_once(item)
 except (urllib.error.URLError,TimeoutError) as e:
  if isinstance(e,urllib.error.HTTPError) and e.code<500:raise
  print("One bounded retry for transient source error:",item["name"])
  time.sleep(3);fetch_once(item)
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
 list(pool.map(fetch,manifest["files"]))
(target/"manifest.json").write_text(json.dumps({"files":[{k:v for k,v in i.items() if k!="url"} for i in manifest["files"]]},indent=2))
(target/"MODEL_NOTICES.txt").write_text("""Offline test model attribution:
Vosk Japanese small 0.22 by Vosk/Alpha Cephei. Apache License 2.0, https://www.apache.org/licenses/LICENSE-2.0 ; official model list https://alphacephei.com/vosk/models .
NanoSakura-0.3B-Onnx by telecomadm1145, model card declares MIT, https://huggingface.co/telecomadm1145/NanoSakura-0.3B-Onnx/tree/a46f2ed2dd1b8a601f0d8f5cb381804e745fae72 . Model weights are unmodified.
MIT license text: https://opensource.org/license/mit .
Uses ONNX Runtime (Microsoft, MIT), and Vosk API (Apache 2.0), their official notices accompany the libraries.
""")
