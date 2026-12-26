#!/usr/bin/env python3
from pathlib import Path
from shutil import copy2
import sys
p=Path(sys.argv[1]).resolve();here=Path(__file__).parent
src=p/"app/src/main/java/com/example/thundersubtitles"
def replace(s,old,new):
 if s.count(old)!=1:raise RuntimeError("unexpected source "+old[:90])
 return s.replace(old,new,1)
def section(s,start,end,new):
 i=s.index(start);j=s.index(end,i);return s[:i]+new+s[j:]
def apply(path,pairs):
 s=path.read_text()
 for old,new in pairs:s=replace(s,old,new)
 path.write_text(s)
copy2(here/"NanoTokenizer.java",src/"NanoTokenizer.java")
copy2(here/"NanoTranslator.java",src/"NanoTranslator.java")
copy2(here/"OfflineModelInstaller.kt",src/"ModelInstaller.kt")
s=(src/"SubtitleService.kt").read_text()
s="\n".join(x for x in s.split("\n") if not x.startswith("import com.google.mlkit."))
s=replace(s,"    private var translator: Translator? = null","    private var translator: NanoTranslator? = null\n    private val translateExecutor = java.util.concurrent.Executors.newSingleThreadExecutor()")
s=replace(s,"        const val EXTRA_MOBILE_MODELS = \"mobile_models\"\n","")
s=replace(s,"    private var allowMobileModels = false\n","")
s=replace(s,"            allowMobileModels = intent.getBooleanExtra(EXTRA_MOBILE_MODELS, false)\n","")
s=section(s,"    private fun prepareLocalEngines() {","    private fun startCaptureThread()",'''    private fun prepareLocalEngines() {
        Thread {
            var loadedModel: Model? = null
            var loadedRecognizer: Recognizer? = null
            var localTranslator: NanoTranslator? = null
            var loadPhase = "日语语音识别"
            try {
                reportStatus("正在加载内置日语语音模型…")
                val model = Model(modelPath).also { loadedModel = it }
                val rec = Recognizer(model, SAMPLE_RATE.toFloat()).also { loadedRecognizer = it }
                loadPhase = "日中翻译引擎"
                reportStatus("正在加载内置日中翻译模型（不联网）…")
                val tr = NanoTranslator(ModelInstaller.translationPath(this).toPath()).also { localTranslator = it }
                mainHandler.post {
                    if (!running) {
                        runCatching { rec.close() }
                        runCatching { model.close() }
                        Thread { runCatching { tr.close() } }.start()
                        return@post
                    }
                    voskModel = model
                    recognizer = rec
                    translator = tr
                    reportStatus("离线模型已就绪，正在监听迅雷声音…")
                    startCaptureThread()
                }
                loadedModel = null
                loadedRecognizer = null
                localTranslator = null
            } catch (e: Throwable) {
                runCatching { loadedRecognizer?.close() }
                runCatching { loadedModel?.close() }
                runCatching { localTranslator?.close() }
                mainHandler.post {
                    if (running) {
                        val details = generateSequence(e) { it.cause }.take(4).joinToString(" ← ") {
                            it.javaClass.simpleName + ": " + (it.message ?: "无详细消息")
                        }.take(500)
                        android.util.Log.e("OfflineModel", "Failed at " + loadPhase, e)
                        reportStatus("本地模型加载失败（" + loadPhase + "）：" + details)
                        stopEverything()
                    }
                }
            }
        }.apply { name = "local-ai-initializer"; start() }
    }

''')
# Retain complete Japanese/Chinese pairing; don't discard a pending final result when the next partial starts.
s=section(s,"                        val startsNewUtterance = lastPartial.isEmpty()","                    }\n                }\n            }\n            return audioSeen", """                        lastPartial = partial
                        // Wait for a final utterance before changing the subtitle pair.
""")
s=section(s,"    /**\n     * Translate a stable Vosk partial","    private fun rms(",'''    private fun translateSentence(text: String) {
        val finalText = text.trim()
        if (finalText.isBlank()) return
        if (!jaQueue.isOpen()) {
            jaQueue.begin()
            overlay?.setTranslation("")
        }
        overlay?.setSource(finalText)
        jaQueue.offer(finalText, true, SystemClock.elapsedRealtime())
        pumpJapaneseTranslation()
    }

    // The queue and UI stay on main; neural inference is single-flight on a worker.
    private fun pumpJapaneseTranslation() {
        jaWake?.let(mainHandler::removeCallbacks)
        jaWake = null
        if (!running) return
        val tr = translator ?: return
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
        translateExecutor.execute {
            val translated = runCatching { tr.translate(request.text) }.getOrNull()
            mainHandler.post {
                if (running && queue === jaQueue) {
                    if (queue.complete(request, !translated.isNullOrBlank(), SystemClock.elapsedRealtime())) {
                        overlay?.setTranslation(translated.orEmpty())
                        reportStatus("迅雷内部音频：本地日语→中文字幕正常运行。")
                    } else if (translated.isNullOrBlank()) reportStatus("本地翻译失败，等待下一句或重试。")
                    pumpJapaneseTranslation()
                }
            }
        }
    }

''')
s=replace(s,"        runCatching { translator?.close() }\n        translator = null","        val tr = translator\n        translator = null\n        // Do not close native sessions while inference is in flight.\n        if (tr != null) translateExecutor.execute { runCatching { tr.close() } }\n        translateExecutor.shutdown()")
(src/"SubtitleService.kt").write_text(s)

s=(src/"MainActivity.kt").read_text()
for old,new in [
("import android.widget.CheckBox\n",""),
("    private lateinit var mobileModels: CheckBox\n    private var pendingMobileModels = false","    private var startGeneration = 0\n    private var preparing = false"),
("                putExtra(SubtitleService.EXTRA_MOBILE_MODELS, pendingMobileModels)\n",""),
("免费本地版：语音识别和翻译都在手机上运行。首次使用需要联网下载语言模型；下载完成后，播放和翻译不需要 API Key，也不按分钟收费。","完整离线测试版：语音识别和日中翻译模型均已随安装包提供。首次仅本地解包，不联网下载，不需要 API Key。"),
("版本1.3.0直采测试","版本1.4.1兼容修正版"),
("                startService(Intent(this@MainActivity, SubtitleService::class.java).apply {","                startGeneration++\n                preparing = false\n                startService(Intent(this@MainActivity, SubtitleService::class.java).apply {"),
("首次启动需要下载语音模型和中文翻译模型，并授权悬浮窗、麦克风及系统音频捕获。","首次启动仅本地解包两套模型，需要悬浮窗及系统音频捕获授权。"),
("模型下载后可离线使用。完整句翻译优先；现有识别/翻译模型仍可能误识别或错译，待真机核验。","无需模型下载。完整句翻译优先；新翻译引擎仍可能误译，待真机核验。"),
("        pendingMobileModels = mobileModels.isChecked\n",""),
("        showStatus(\"正在检查${pendingLanguage.label}语音模型…\")","        if (preparing) return\n        preparing = true\n        val generation = ++startGeneration\n        showStatus(\"正在检查内置语音及翻译模型…\")"),
("onProgress = { message -> runOnUiThread { showStatus(message) } },","onProgress = { message -> runOnUiThread { if (generation == startGeneration) showStatus(message) } },"),
("                    pendingModelPath = path","                    if (generation != startGeneration) return@runOnUiThread\n                    preparing = false\n                    pendingModelPath = path"),
("onError = { message -> runOnUiThread { showStatus(\"模型准备失败：$message\") } }","onError = { message -> runOnUiThread { if (generation == startGeneration) { preparing = false; showStatus(\"模型准备失败：$message\") } } }"),
("语音模型已就绪，正在请求系统音频捕获授权…","内置两套模型已就绪，正在请求系统音频捕获授权…"),
]:s=replace(s,old,new)
s=section(s,"        mobileModels = CheckBox(this).apply {","        val start = Button(this).apply {","")
(src/"MainActivity.kt").write_text(s)

apply(p/"app/build.gradle.kts",[
('applicationId = "com.example.thundersubtitles.jadirecttest"','applicationId = "com.example.thundersubtitles.jaofflinetest"'),
('versionCode = 9','versionCode = 11'),
('versionName = "1.3.0-ja-direct-test"','versionName = "1.4.1-ja-offline-test"'),
('ndk { abiFilters += setOf("arm64-v8a", "armeabi-v7a") }','ndk { abiFilters += setOf("arm64-v8a") }'),
('    implementation("com.google.mlkit:translate:17.0.3")','    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.32.0")')
])
apply(p/"app/src/main/AndroidManifest.xml",[
('    <uses-permission android:name="android.permission.INTERNET" />\n','')
])
print("Offline candidate patch applied")
