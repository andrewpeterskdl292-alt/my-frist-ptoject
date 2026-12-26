"""Static contract checks, not Android runtime or real-player tests."""
from pathlib import Path
import sys
p=Path(sys.argv[1])
d=p/"app/src/main/java/com/example/thundersubtitles"
s=(d/"SubtitleService.kt").read_text()
c=(d/"FloatingStopControl.kt").read_text()
m=(p/"app/src/main/AndroidManifest.xml").read_text()
a=(p/"app/build.gradle.kts").read_text()
assert 'packageManager.getApplicationInfo(TARGET_PLAYER, 0).uid' in s
assert '.addMatchingUid(playerUid)' in s
assert 'com.xunlei.downloadprovider' in m and 'com.xunlei.downloadprovider' in s
assert 'setAudioSource(' not in s and 'createMicrophoneRecorder' not in s
assert 'FOREGROUND_SERVICE_MICROPHONE' not in m
assert 'android:foregroundServiceType="mediaProjection"' in m
assert 'schedulePartialTranslation(partial)' not in s
assert 'translateSentence(text)' in s
assert 'if (running && queue === jaQueue)' in s
assert 'jaQueue.stop()' in s and 'jaQueue = JaTranslationQueue()' in s
assert 'stopping = true' in s and 'running = false' in s
assert 'audioRecord?.stop()' in s and 'oldProjection?.stop()' in s
assert 'stopControl?.remove()' in s and 'overlay?.remove()' in s
assert 'FLAG_NOT_TOUCHABLE' not in c and 'setOnClickListener { onStop() }' in c
assert 'com.example.thundersubtitles.jadirecttest' in a
assert 'versionCode = 9' in a
print("16 static candidate contract checks pass; Android device behavior not verified")
