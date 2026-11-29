#!/bin/sh
# Build using an existing official Android SDK; no Gradle/plugins/network needed.
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
sdk=${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}
jar=${NUVORA_ANDROID_JAR:-${sdk:+$sdk/platforms/android-35/android.jar}}
bt=${NUVORA_BUILD_TOOLS:-${sdk:+$sdk/build-tools/35.0.0}}
if [ -z "$jar" ] || [ -z "$bt" ] || [ ! -f "$jar" ] || [ ! -x "$bt/aapt2" ]; then
  echo 'Set ANDROID_HOME to an SDK with platform 35 and build-tools 35.0.0.' >&2
  echo 'Or set NUVORA_ANDROID_JAR and NUVORA_BUILD_TOOLS to existing SDK paths.' >&2
  exit 2
fi
out="$root/build/android"
mkdir -p "$out/resources" "$out/generated" "$out/classes" "$out/dex"
"$bt/aapt2" compile --dir "$root/android/launcher/res" -o "$out/resources"
"$bt/aapt2" link -o "$out/resources.apk" -I "$jar" \
  --manifest "$root/android/launcher/AndroidManifest.xml" --java "$out/generated" \
  --min-sdk-version 16 --target-sdk-version 35 -A "$root/android/launcher/assets" \
  "$out/resources/"*.flat
find "$root/android/launcher/src" "$out/generated" -name '*.java' > "$out/sources.txt"
if command -v javac >/dev/null 2>&1; then
  javac --release 8 -encoding UTF-8 -classpath "$jar" -d "$out/classes" @"$out/sources.txt"
elif [ -n "${NUVORA_ECJ_JAR:-}" ] && [ -f "$NUVORA_ECJ_JAR" ]; then
  java -jar "$NUVORA_ECJ_JAR" -1.8 -encoding UTF-8 -proc:none -bootclasspath "$jar" -d "$out/classes" @"$out/sources.txt"
else
  echo 'Install a JDK or set NUVORA_ECJ_JAR to an Eclipse Java compiler JAR.' >&2
  exit 2
fi
python3 - "$out/classes" "$out/classes.jar" <<'PYZIP'
import pathlib,sys,zipfile
root=pathlib.Path(sys.argv[1])
with zipfile.ZipFile(sys.argv[2],'w',compression=zipfile.ZIP_DEFLATED) as z:
    for path in sorted(root.rglob('*.class')):z.write(path,path.relative_to(root).as_posix())
PYZIP
"$bt/d8" --min-api 16 --lib "$jar" --output "$out/dex" "$out/classes.jar"
cp "$out/resources.apk" "$out/unsigned.apk"
python3 - "$out/unsigned.apk" "$out/dex/classes.dex" <<'PY'
import sys,zipfile
with zipfile.ZipFile(sys.argv[1],'a',compression=zipfile.ZIP_STORED) as z:z.write(sys.argv[2],'classes.dex')
PY
"$bt/zipalign" -f -p 4 "$out/unsigned.apk" "$out/aligned.apk"
# This explicitly marked development certificate is never used for the Nuvora app.
if [ ! -f "$out/development.keystore" ]; then
  keytool -genkeypair -keystore "$out/development.keystore" -storepass android \
    -keypass android -alias androiddebugkey -dname 'CN=Nuvora Development' \
    -validity 365 -keyalg RSA -keysize 2048 >/dev/null 2>&1
fi
"$bt/apksigner" sign --ks "$out/development.keystore" --ks-key-alias androiddebugkey \
  --ks-pass pass:android --key-pass pass:android --out "$out/NuvoraHome-dev.apk" "$out/aligned.apk"
"$bt/apksigner" verify "$out/NuvoraHome-dev.apk"
echo "Built: $out/NuvoraHome-dev.apk (development signature; not a phone firmware image)."
