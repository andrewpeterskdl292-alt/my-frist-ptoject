#!/usr/bin/env python3
"""Apply only Japanese timing and translation-input changes after the existing 1.1 patch."""
from pathlib import Path
import sys
p = Path(sys.argv[1]).resolve()
service = p / "app/src/main/java/com/example/thundersubtitles/SubtitleService.kt"
orig = service.read_text()
s = orig
def replace(old, new):
    global s
    if s.count(old) != 1: raise SystemExit("Unexpected 1.1 source: " + old[:100])
    s = s.replace(old, new, 1)
replace('    @Volatile private var running = false',
'''    private var jaQueue = JaTranslationQueue()
    private var jaWake: Runnable? = null
    @Volatile private var running = false''')
replace('                                    overlay?.setTranslation("")\n                                }\n                                overlay?.setSource(partial)',
'''                                    overlay?.setTranslation("")
                                    if (languageTag == "ja") {
                                        jaQueue.begin()
                                        jaWake?.let(mainHandler::removeCallbacks)
                                        jaWake = null
                                    }
                                }
                                overlay?.setSource(partial)''')
replace('        val candidate = text.trim()\n        pendingPartialText = candidate',
'''        if (languageTag == "ja") {
            jaQueue.offer(text, false, SystemClock.elapsedRealtime())
            pumpJapaneseTranslation()
            return
        }
        val candidate = text.trim()
        pendingPartialText = candidate''')
replace('        if (finalText.isBlank() || finalText == lastFinalSource) return',
'''        if (finalText.isBlank()) return
        if (languageTag == "ja") {
            if (!jaQueue.isOpen()) {
                jaQueue.begin()
                overlay?.setTranslation("")
            }
            overlay?.setSource(finalText)
            jaQueue.offer(finalText, true, SystemClock.elapsedRealtime())
            pumpJapaneseTranslation()
            return
        }
        if (finalText == lastFinalSource) return''')
replace('    private fun translateText(text: String) {',
'''    // All queue operations and ML Kit callbacks are on the main thread.
    private fun pumpJapaneseTranslation() {
        jaWake?.let(mainHandler::removeCallbacks)
        jaWake = null
        if (!running || languageTag != "ja") return
        val localTranslator = translator ?: return
        val queue = jaQueue
        val now = SystemClock.elapsedRealtime()
        val due = queue.dueAt(now)
        if (due == JaTranslationQueue.NO_TIMER) return
        if (due > now) {
            val task = Runnable { if (queue === jaQueue) pumpJapaneseTranslation() }
            jaWake = task
            mainHandler.postDelayed(task, due - now)
            return
        }
        val request = queue.take(now) ?: return
        localTranslator.translate(request.text)
            .addOnSuccessListener { translated ->
                if (running && queue === jaQueue) {
                    if (queue.complete(request, true, SystemClock.elapsedRealtime())) {
                        overlay?.setTranslation(translated)
                    }
                    pumpJapaneseTranslation()
                }
            }
            .addOnFailureListener {
                if (running && queue === jaQueue) {
                    queue.complete(request, false, SystemClock.elapsedRealtime())
                    pumpJapaneseTranslation()
                }
            }
    }

    private fun translateText(text: String) {''')
replace('        running = false\n        partialTranslationRunnable?.let(mainHandler::removeCallbacks)',
'''        running = false
        jaWake?.let(mainHandler::removeCallbacks)
        jaWake = null
        jaQueue.stop()
        jaQueue = JaTranslationQueue()
        partialTranslationRunnable?.let(mainHandler::removeCallbacks)''')
# Do not modify the overlay implementation, existing language options or ASR/MT model.
service.write_text(s,encoding="utf-8")
from shutil import copy2
copy2(Path(__file__).with_name("JaTranslationQueue.java"),service.with_name("JaTranslationQueue.java"))
gradle=p/"app/build.gradle.kts"
g=gradle.read_text()
assert g.count("versionCode = 3") == 1 and g.count('versionName = "1.1.0-lightweight-free"')==1
gradle.write_text(g.replace("versionCode = 3","versionCode = 6").replace('versionName = "1.1.0-lightweight-free"','versionName = "1.2.2-ja-arm-test"\n        ndk { abiFilters += setOf("arm64-v8a", "armeabi-v7a") }'))
print("Applied Japanese 1.2 candidate; overlay unchanged")

# A separate test app avoids overwriting or uninstalling the user's prior debug APK.
g=gradle.read_text()
assert g.count('applicationId = "com.example.thundersubtitles"') == 1
gradle.write_text(g.replace('applicationId = "com.example.thundersubtitles"', 'applicationId = "com.example.thundersubtitles.jatest"'))
manifest=p/"app/src/main/AndroidManifest.xml"
m=manifest.read_text()
assert m.count('android:label="迅雷实时中文字幕助手（免费版）"')==1
manifest.write_text(m.replace('android:label="迅雷实时中文字幕助手（免费版）"','android:label="迅雷字幕助手（日语测试版）"'))
