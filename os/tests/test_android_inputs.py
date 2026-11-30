"""Check pinned, signed build inputs; the SDK tools are required explicitly."""
from pathlib import Path
import hashlib,json,os,subprocess,xml.etree.ElementTree as E
root=Path(__file__).resolve().parents[1]
meta=json.loads((root/'android/prebuilts/nuvora-release.json').read_text())
apk=root/'android/prebuilts/Nuvora.apk'
if not apk.is_file():raise SystemExit('Run tools/prepare-nuvora.py first')
with apk.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==meta['sha256']
assert apk.stat().st_size==meta['size_bytes']
bt=Path(os.environ['NUVORA_BUILD_TOOLS'])
subprocess.run([str(bt/'apksigner'),'verify',str(apk)],check=True)
badging=subprocess.check_output([str(bt/'aapt2'),'dump','badging',str(apk)],text=True)
assert "name='ru.nvra.app'" in badging and "minSdkVersion:'24'" in badging
manifest=E.parse(root/'android/launcher/AndroidManifest.xml').getroot()
ns='{http://schemas.android.com/apk/res/android}'
assert manifest.attrib['package']=='pro.nuvora.os'
assert {x.attrib[ns+'name'] for x in manifest.findall('uses-permission')}=={'android.permission.REQUEST_INSTALL_PACKAGES','android.permission.REQUEST_DELETE_PACKAGES','android.permission.INTERNET','android.permission.ACCESS_NETWORK_STATE','android.permission.CAMERA','android.permission.CALL_PHONE','android.permission.READ_CALL_LOG','android.permission.POST_NOTIFICATIONS','android.permission.USE_FULL_SCREEN_INTENT'}
providers=manifest.findall('application/provider');assert len(providers)==2 and all(p.attrib[ns+'exported']=='false' and p.attrib[ns+'grantUriPermissions']=='true' for p in providers)
service=manifest.find('application/service');assert service.attrib[ns+'permission']=='android.permission.BIND_INCALL_SERVICE'
aliases=manifest.findall('application/activity-alias')
assert len(aliases)==9
permissions={x.attrib[ns+'name'] for x in manifest.findall('uses-permission')}
assert 'android.permission.MANAGE_EXTERNAL_STORAGE' not in permissions and 'android.permission.RECORD_AUDIO' not in permissions
print('PASS: actual Nuvora APK digest, Android signature and package/min API; launcher permission/provider boundaries')
