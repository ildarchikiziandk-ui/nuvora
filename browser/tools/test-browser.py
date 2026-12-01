#!/usr/bin/env python3
"""Run Android behavior tests with an explicitly prepared Robolectric classpath."""
import os,subprocess,shutil,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
libs=Path(os.environ['NUVORA_TEST_LIBS']).resolve()
for archive in libs.glob('*.aar'):
    with zipfile.ZipFile(archive) as source:
        if 'classes.jar' in source.namelist():
            (libs/(archive.stem+'-classes.jar')).write_bytes(source.read('classes.jar'))
jar_paths=sorted(libs.glob('*.jar'))
if not jar_paths:raise SystemExit('NUVORA_TEST_LIBS must contain the Robolectric dependencies')
classpath=os.pathsep.join(map(str,jar_paths+[root/'build/preview/classes']))
sources=list((root/'tests/android').rglob('*.java'))
out=root/'build/preview/testclasses';out.mkdir(parents=True,exist_ok=True)
if shutil.which('javac'):
    command=['javac','--release','8','-encoding','UTF-8','-classpath',classpath,'-d',str(out)]
else:
    command=['java','-jar',os.environ['NUVORA_ECJ_JAR'],'-1.8','-proc:none','-encoding','UTF-8','-classpath',classpath,'-d',str(out)]
subprocess.run(command+list(map(str,sources)),check=True)
sdk_options=['-Drobolectric.dependency.repo.url=https://repo.maven.apache.org/maven2']
if list(libs.glob('android-all-instrumented-*.jar')):
    sdk_options=['-Drobolectric.offline=true','-Drobolectric.dependency.dir='+str(libs)]
subprocess.run(['java','-Xmx1536m','--add-opens=java.base/java.io=ALL-UNNAMED']+sdk_options+['-cp',classpath+os.pathsep+str(out),'org.junit.runner.JUnitCore']+['.'.join(p.relative_to(root/'tests/android').with_suffix('').parts) for p in sorted(sources) if p.name.endswith('Test.java')],cwd=root,check=True)
