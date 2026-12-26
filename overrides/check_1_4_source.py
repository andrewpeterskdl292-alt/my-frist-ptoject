from pathlib import Path
import sys,json,hashlib
p=Path(sys.argv[1]);d=p/"app/src/main/java/com/example/thundersubtitles"
s=(d/"SubtitleService.kt").read_text()
m=(p/"app/src/main/AndroidManifest.xml").read_text()
a=(p/"app/build.gradle.kts").read_text()
i=(d/"ModelInstaller.kt").read_text()
assert "com.google.mlkit" not in a and "com.google.mlkit" not in s
assert "downloadModelIfNeeded" not in s and "HttpURLConnection" not in i
assert 'android.permission.INTERNET' not in m
assert 'assets.open("offline/$name")' in i and 'stage.renameTo(dest)' in i
assert 'MessageDigest.getInstance("SHA-256")' in i
assert 'NanoTranslator(ModelInstaller.translationPath(this).toPath())' in s
assert 'translateExecutor.execute' in s and 'translateExecutor.shutdown()' in s
assert 'addMatchingUid(playerUid)' in s and 'createMicrophoneRecorder' not in s
assert 'stopControl?.remove()' in s and 'queue === jaQueue' in s
assert 'com.example.thundersubtitles.jaofflinetest' in a
root=p/"app/src/main/assets/offline"
manifest=json.loads((root/"manifest.json").read_text())
assert len(manifest["files"])==6
for f in manifest["files"]:
 b=root/f["name"];assert b.stat().st_size==f["size"];assert hashlib.sha256(b.read_bytes()).hexdigest()==f["sha256"]
print("Offline source and six pinned assets verified; phone behavior remains untested.")

# Android Pattern rejects UNICODE_CHARACTER_CLASS; ensure compatible explicit character classes.
t=(d/"NanoTokenizer.java").read_text()
assert "UNICODE_CHARACTER_CLASS" not in t
assert "loadPhase" in s and "it.javaClass.simpleName" in s
assert 'versionCode = 11' in a and '1.4.1-ja-offline-test' in a
