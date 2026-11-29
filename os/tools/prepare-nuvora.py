#!/usr/bin/env python3
"""Fetch the exact published Nuvora app; verify its release digest before use."""
from pathlib import Path
import hashlib,json,os,tempfile,urllib.request
root=Path(__file__).resolve().parents[1]
metadata=json.loads((root/'android/prebuilts/nuvora-release.json').read_text())
target=root/'android/prebuilts/Nuvora.apk'
def valid(path):
    if not path.is_file() or path.stat().st_size!=metadata['size_bytes']:return False
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()==metadata['sha256']
if valid(target):
    print('Nuvora.apk: pinned release already verified')
else:
    fd,name=tempfile.mkstemp(dir=target.parent,suffix='.download')
    try:
        with os.fdopen(fd,'wb') as out,urllib.request.urlopen(metadata['url'],timeout=90) as response:
            total=0
            while data:=response.read(1024*1024):
                total+=len(data)
                if total>metadata['size_bytes']:raise SystemExit('Download exceeds expected APK size')
                out.write(data)
        if not valid(Path(name)):raise SystemExit('Nuvora APK digest/size mismatch; refusing to use it')
        os.replace(name,target);print('Nuvora.apk: downloaded and SHA-256 verified')
    finally:
        if os.path.exists(name):os.unlink(name)
