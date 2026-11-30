"""Exercise the build-time upstream signature boundary with an ephemeral test signer."""
import base64,hashlib,importlib.util,json,subprocess,tempfile,unittest,zipfile
from pathlib import Path
spec=importlib.util.spec_from_file_location('store_prepare',Path(__file__).resolve().parents[1]/'tools/prepare-store.py')
store=importlib.util.module_from_spec(spec);spec.loader.exec_module(store)
class SignatureBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.p=Path(cls.tmp.name)
        subprocess.run(['openssl','req','-new','-newkey','rsa:2048','-x509','-nodes','-subj','/CN=Nuvora test only','-days','1','-keyout',str(cls.p/'key.pem'),'-out',str(cls.p/'cert.pem')],check=True,capture_output=True)
        der=subprocess.check_output(['openssl','x509','-in',str(cls.p/'cert.pem'),'-outform','DER']);cls.pin=hashlib.sha256(der).hexdigest()
        cls.raw=b'{"repo":{"timestamp":123},"apps":[],"packages":{}}'
        digest=lambda b:base64.b64encode(hashlib.sha1(b).digest())
        cls.manifest=b'Manifest-Version: 1.0\r\n\r\nName: index-v1.json\r\nSHA1-Digest: '+digest(cls.raw)+b'\r\n\r\n'
        sf=b'Signature-Version: 1.0\r\nSHA1-Digest-Manifest: '+digest(cls.manifest)+b'\r\n\r\n'
        (cls.p/'sig.sf').write_bytes(sf)
        subprocess.run(['openssl','cms','-sign','-binary','-in',str(cls.p/'sig.sf'),'-signer',str(cls.p/'cert.pem'),'-inkey',str(cls.p/'key.pem'),'-outform','DER','-out',str(cls.p/'sig.rsa')],check=True,capture_output=True)
        cls.entries={'META-INF/MANIFEST.MF':cls.manifest,'META-INF/TEST.SF':sf,'META-INF/TEST.RSA':(cls.p/'sig.rsa').read_bytes(),'index-v1.json':cls.raw}
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def archive(self,change=None):
        path=self.p/'test.jar';entries=dict(self.entries);entries.update(change or {})
        with zipfile.ZipFile(path,'w') as z:
            for key,value in entries.items():z.writestr(key,value)
        return path
    def verify(self,path):
        pin=store.PIN
        try:store.PIN=self.pin;return store.verify(path)
        finally:store.PIN=pin
    def test_valid_chain(self):self.assertEqual(self.verify(self.archive())[0]['repo']['timestamp'],123)
    def test_untrusted_certificate(self):
        with self.assertRaises(ValueError):store.verify(self.archive())
    def test_changed_json(self):
        with self.assertRaises(ValueError):self.verify(self.archive({'index-v1.json':self.raw+b' '}))
    def test_changed_manifest(self):
        with self.assertRaises(ValueError):self.verify(self.archive({'META-INF/MANIFEST.MF':self.manifest+b'x'}))
    def test_changed_signature(self):
        changed=bytearray(self.entries['META-INF/TEST.RSA']);changed[-10]^=1
        with self.assertRaises((ValueError,subprocess.CalledProcessError)):self.verify(self.archive({'META-INF/TEST.RSA':bytes(changed)}))
if __name__=='__main__':unittest.main()
