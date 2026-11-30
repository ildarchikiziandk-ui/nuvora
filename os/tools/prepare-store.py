#!/usr/bin/env python3
"""Build a small pinned catalog only from a verified official F-Droid JAR.
Requires Python3 and openssl; never fetches or redistributes the application APKs.
"""
from pathlib import Path
import argparse,base64,hashlib,json,re,subprocess,tempfile,urllib.request,zipfile
PIN='43238d512c1e5eb2d6569f4a3afbf5523418b82e0a3ed1552770abb9a9c9ccab'
URL='https://f-droid.org/repo/index-v1.jar'
SELECT={'org.fdroid.fdroid':'F-Droid','org.fossify.notes':'Fossify Notes','org.fossify.musicplayer':'Fossify Music','com.termux':'Termux','org.videolan.vlc':'VLC'}
ROOT=Path(__file__).resolve().parents[1]
def headers(value):
    text=value.decode('utf-8').replace('\r\n','\n');text=re.sub(r'\n ', '',text)
    return dict(line.split(': ',1) for line in text.splitlines() if ': ' in line)
def verify(path):
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as td:
        names=z.namelist()
        if len(names)!=len(set(names)):raise ValueError('Duplicate ZIP entries')
        if z.getinfo('index-v1.json').file_size>256*1024*1024:raise ValueError('Index too large')
        rsa=[n for n in names if re.fullmatch(r'META-INF/[^/]+\.RSA',n)]
        if len(rsa)!=1:raise ValueError('Expected one signer')
        sf=rsa[0][:-4]+'.SF';manifest=z.read('META-INF/MANIFEST.MF');signature=z.read(sf)
        p=Path(td);(p/'block').write_bytes(z.read(rsa[0]));(p/'signature').write_bytes(signature)
        # Verify the signed .SF bytes, then pin the actual signer certificate.
        subprocess.run(['openssl','cms','-verify','-binary','-inform','DER','-in',str(p/'block'),'-content',str(p/'signature'),'-noverify','-signer',str(p/'signer.pem'),'-out',str(p/'verified')],check=True,capture_output=True)
        if (p/'verified').read_bytes()!=signature or (p/'signer.pem').read_text().count('BEGIN CERTIFICATE')!=1:raise ValueError('Unexpected signer output')
        der=subprocess.check_output(['openssl','x509','-in',str(p/'signer.pem'),'-outform','DER'])
        if hashlib.sha256(der).hexdigest()!=PIN:raise ValueError('F-Droid signer does not match pinned certificate')
        # Upstream v1 JAR currently uses SHA1 manifest digests. Follow its exact
        # signed format; APK identities in the verified JSON use SHA-256.
        if headers(signature).get('SHA1-Digest-Manifest')!=base64.b64encode(hashlib.sha1(manifest).digest()).decode():raise ValueError('Manifest digest mismatch')
        sections=manifest.split(b'\r\n\r\n');entry=next((headers(s) for s in sections if headers(s).get('Name')=='index-v1.json'),None)
        raw=z.read('index-v1.json')
        if not entry or entry.get('SHA1-Digest')!=base64.b64encode(hashlib.sha1(raw).digest()).decode():raise ValueError('Index digest mismatch')
        return json.loads(raw),hashlib.sha256(Path(path).read_bytes()).hexdigest()
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--index',type=Path);args=parser.parse_args()
    with tempfile.TemporaryDirectory() as td:
        path=args.index or Path(td)/'index.jar'
        if not args.index:
            with urllib.request.urlopen(URL,timeout=90) as src,path.open('wb') as out:
                size=0
                while data:=src.read(1024*1024):
                    size+=len(data)
                    if size>64*1024*1024:raise ValueError('Download too large')
                    out.write(data)
        index,digest=verify(path);apps={a['packageName']:a for a in index['apps']};result=[]
        for package,name in SELECT.items():
            app=apps[package];suggested=int(app['suggestedVersionCode']);versions=[]
            for v in index['packages'][package]:
                if int(v['versionCode'])>suggested:continue
                if v['hashType']!='sha256' or not re.fullmatch('[0-9a-f]{64}',v['hash']):raise ValueError('Expected SHA256')
                if not re.fullmatch(r'[A-Za-z0-9_.-]+\.apk',v['apkName']):raise ValueError('Unsafe APK name')
                versions.append({k:v[k] for k in ['versionCode','versionName','hash','size','minSdkVersion','apkName','signer']})
                versions[-1]['abis']=v.get('nativecode',[])
            if not versions:raise ValueError('No stable version '+package)
            result.append(dict(package=package,name=name,license=app['license'],source=app['sourceCode'],website='https://f-droid.org/packages/'+package+'/',versions=versions))
        target=ROOT/'android/launcher/assets/store-catalog.json';target.write_text(json.dumps(dict(version=1,repo=URL.rsplit('/',1)[0]+'/',repoSignerSha256=PIN,indexJarSha256=digest,timestamp=index['repo']['timestamp'],apps=result),ensure_ascii=False,indent=2)+'\n')
        print('Verified official F-Droid signature and pinned certificate; wrote',len(result),'catalog entries')
if __name__=='__main__':main()
