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
gradle.write_text(g.replace("versionCode = 3","versionCode = 7").replace('versionName = "1.1.0-lightweight-free"','versionName = "1.2.3-ja-only-test"\n        ndk { abiFilters += setOf("arm64-v8a", "armeabi-v7a") }'))
print("Applied Japanese 1.2 candidate; overlay unchanged")

# A separate test app avoids overwriting or uninstalling the user's prior debug APK.
g=gradle.read_text()
assert g.count('applicationId = "com.example.thundersubtitles"') == 1
gradle.write_text(g.replace('applicationId = "com.example.thundersubtitles"', 'applicationId = "com.example.thundersubtitles.jatest"'))
manifest=p/"app/src/main/AndroidManifest.xml"
m=manifest.read_text()
assert m.count('android:label="迅雷实时中文字幕助手（免费版）"')==1
manifest.write_text(m.replace('android:label="迅雷实时中文字幕助手（免费版）"','android:label="迅雷字幕助手（日语测试版）"'))

# This is now a Japanese-to-Simplified-Chinese-only product.
src = service.parent
model_file = src / "ModelInstaller.kt"
m = model_file.read_text()
left = m.index("    val languages = listOf(")
right = m.index("    fun ensureModel(",left)
m = m[:left] + """    val languages = listOf(
        SpeechLanguage(
            label = "日语",
            tag = "ja",
            modelFolder = "vosk-model-small-ja-0.22",
            modelUrl = "https://alphacephei.com/vosk/models/vosk-model-small-ja-0.22.zip"
        )
    )

""" + m[right:]
model_file.write_text(m)
activity_file = src / "MainActivity.kt"
m = activity_file.read_text()
def repl_activity(old,new):
    global m
    if m.count(old)!=1: raise SystemExit("Unexpected activity source: "+old[:100])
    m=m.replace(old,new,1)
repl_activity('    private lateinit var languageSpinner: Spinner\n','')
repl_activity('import android.widget.ArrayAdapter\n','')
repl_activity('import android.widget.Spinner\n','')
left=m.index('        content.addView(label("视频原语言（第一版请选择一种）")')
right=m.index('        val start = Button(this)',left)
m=m[:left]+'        content.addView(label("翻译方向：日语 → 简体中文"), matchWrap())\n\n'+m[right:]
repl_activity('pendingLanguage = ModelInstaller.languages[languageSpinner.selectedItemPosition]','pendingLanguage = ModelInstaller.languages.first()')
repl_activity('注意：第一版提供英语、日语、韩语三种语音模型，需要手动选择视频语言。','注意：本测试版专注日语转简体中文，无需选择其他语言。')
activity_file.write_text(m)

# 1.2.4 startup diagnostic fix: do not place diagnostic text over videos.
# Keep the same recognition and translation queue; expose lifecycle separately.
s = service.read_text()
replace('        const val EXTRA_LANGUAGE_LABEL = "speech_language_label"',
'''        const val EXTRA_LANGUAGE_LABEL = "speech_language_label"
        const val EXTRA_MOBILE_MODELS = "mobile_models"
        @Volatile var lastStatus: String? = null
        var statusObserver: ((String) -> Unit)? = null
''')
replace('    private var languageLabel: String = "英语"','''    private var languageLabel: String = "日语"
    private var allowMobileModels = false
    private var audioSeen = false
    private var sourceSeen = false''')
replace('            stopEverything()\n            return START_NOT_STICKY\n        }\n        if (intent?.action == ACTION_START', '''            reportStatus("字幕助手已停止。")
            stopEverything()
            return START_NOT_STICKY
        }
        if (intent?.action == ACTION_START''')
replace('            startForegroundCompat()\n            if (resultData', '''            allowMobileModels = intent.getBooleanExtra(EXTRA_MOBILE_MODELS, false)
            audioSeen = false
            sourceSeen = false
            try {
                startForegroundCompat()
            } catch (e: Exception) {
                reportStatus("无法启动后台录音服务：" + (e.message ?: "请检查录音权限"))
                stopSelf()
                return START_NOT_STICKY
            }
            if (resultData''')
replace('            overlay = SubtitleOverlay(this).also {\n                it.show()\n                it.setStatus("正在准备免费的本地识别与翻译模型…")\n            }', '''            try {
                overlay = SubtitleOverlay(this).also { it.show() }
            } catch (e: Exception) {
                reportStatus("悬浮窗启动失败，请允许显示在其他应用上层。")
                stopEverything()
                return START_NOT_STICKY
            }
            reportStatus("正在准备免费的本地识别与翻译模型…")''')
# Deliberately retain SubtitleOverlay.kt unchanged; redirect diagnostics to UI/notification.
s = s.replace('overlay?.setStatus(', 'reportStatus(')
replace('                override fun onStop() {\n                    reportStatus("系统已停止音频捕获")', '''                override fun onStop() {
                    if (!running) return
                    reportStatus("系统已停止音频捕获，请重新启动。")''')
replace('                    reportStatus("首次准备中文翻译模型（之后可离线使用）…")\n                    localTranslator.downloadModelIfNeeded(DownloadConditions.Builder().requireWifi().build())', '''                    reportStatus(if (allowMobileModels)
                        "正在准备日语和中文翻译模型（允许移动数据，首次可能需几分钟）…"
                    else "正在准备翻译模型，如未下载请连接 Wi-Fi，或停止后勾选允许移动数据再启动。")
                    val conditions = DownloadConditions.Builder()
                    if (!allowMobileModels) conditions.requireWifi()
                    localTranslator.downloadModelIfNeeded(conditions.build())''')
replace('                            reportStatus("中文翻译模型下载失败。请连接 Wi-Fi 后重新启动：${error.message ?: "未知错误"}")','''                            if (!running) return@addOnFailureListener
                            reportStatus("翻译模型下载失败。请检查网络，或勾选移动数据后重新启动：" + (error.message ?: "未知错误"))'''.replace(r'${','${'))
replace('                overlay?.setStatus(', 'reportStatus(') if '                overlay?.setStatus(' in s else None
replace('                    if (isPlayback) foundPlayback = true','''                    if (isPlayback) foundPlayback = true
                    if (!audioSeen) {
                        audioSeen = true
                        reportStatus("已收到声音，正在识别日语…")
                    }''')
replace('                    if (text.isNotBlank()) {\n                        // Serialize', '''                    if (text.isNotBlank()) {
                        if (!sourceSeen) { sourceSeen = true; reportStatus("已识别日语，正在翻译…") }
                        // Serialize''')
replace('                        val startsNewUtterance = lastPartial.isEmpty()', '''                        if (!sourceSeen) { sourceSeen = true; reportStatus("已识别日语，正在翻译…") }
                        val startsNewUtterance = lastPartial.isEmpty()''')
replace('                        overlay?.setTranslation(translated)\n                    }\n                    pumpJapaneseTranslation()', '''                        overlay?.setTranslation(translated)
                        if (translated.isNotBlank()) reportStatus("日语→中文字幕正常运行。")
                    }
                    pumpJapaneseTranslation()''')
replace('                    queue.complete(request, false, SystemClock.elapsedRealtime())\n                    pumpJapaneseTranslation()', '''                    queue.complete(request, false, SystemClock.elapsedRealtime())
                    reportStatus("翻译暂时失败，正在等待下一段日语或重试。")
                    pumpJapaneseTranslation()''')
replace('    private fun startForegroundCompat() {', '''    // This state is separate from video subtitles; do not put errors over the video.
    private fun reportStatus(value: String) {
        if (Looper.myLooper() != Looper.getMainLooper()) {
            mainHandler.post { if (running) reportStatus(value) }
            return
        }
        if (lastStatus == value) return
        lastStatus = value
        statusObserver?.invoke(value)
    }

    private fun startForegroundCompat() {''')
# Ensure defaults remain Japanese, and report common native-load failures, not silently crash.
replace('    private var languageTag: String = "en"', '    private var languageTag: String = "ja"')
replace('            } catch (e: Exception) {\n                mainHandler.post {\n                    reportStatus("本地模型加载失败', '''            } catch (e: LinkageError) {
                mainHandler.post {
                    if (running) {
                        reportStatus("本地识别组件加载失败：" + (e.message ?: "手机架构不兼容"))
                        stopEverything()
                    }
                }
            } catch (e: Exception) {
                mainHandler.post {
                    if (!running) return@post
                    reportStatus("本地模型加载失败''')
service.write_text(s, encoding="utf-8")

m = activity_file.read_text()
repl_activity('import android.widget.Button', 'import android.widget.Button\nimport android.widget.CheckBox')
repl_activity('    private var pendingModelPath: String = ""', '''    private var pendingModelPath: String = ""
    private lateinit var mobileModels: CheckBox
    private var pendingMobileModels = false''')
repl_activity('                putExtra(SubtitleService.EXTRA_LANGUAGE_LABEL, pendingLanguage.label)', '''                putExtra(SubtitleService.EXTRA_LANGUAGE_LABEL, pendingLanguage.label)
                putExtra(SubtitleService.EXTRA_MOBILE_MODELS, pendingMobileModels)''')
repl_activity('            ContextCompat.startForegroundService(this, service)\n            showStatus("已启动。现在切换到迅雷播放${pendingLanguage.label}视频。")','''            showStatus("系统授权已提交，正在启动字幕服务，请等待识别与翻译模型就绪。")
            try {
                ContextCompat.startForegroundService(this, service)
            } catch (e: Exception) {
                showStatus("启动字幕服务失败：" + (e.message ?: "请检查录音及悬浮窗权限"))
            }'''.replace(r'${','${'))
repl_activity('        val start = Button(this)', '''        mobileModels = CheckBox(this).apply {
            text = "允许使用移动数据下载翻译模型（首次可能消耗几十 MB）"
            isChecked = false
        }
        content.addView(mobileModels, matchWrap())
        val start = Button(this)''')
repl_activity('                    action = SubtitleService.ACTION_STOP\n                })\n                showStatus("已发送停止命令。")', '''                    action = SubtitleService.ACTION_STOP
                })
                showStatus("正在停止字幕助手。")''')
repl_activity('    private fun beginStartFlow() {\n        pendingLanguage', '''    override fun onStart() {
        super.onStart()
        SubtitleService.statusObserver = { showStatus(it) }
        SubtitleService.lastStatus?.let { showStatus(it) }
    }

    override fun onStop() {
        SubtitleService.statusObserver = null
        super.onStop()
    }

    private fun beginStartFlow() {
        SubtitleService.lastStatus = null
        pendingMobileModels = mobileModels.isChecked
        pendingLanguage''')
activity_file.write_text(m, encoding="utf-8")
g=gradle.read_text()
assert g.count('versionCode = 7')==1
gradle.write_text(g.replace('versionCode = 7','versionCode = 8').replace('1.2.3-ja-only-test','1.2.4-ja-startup-fix'))
# User requested a simple product name.
m = manifest.read_text()
assert m.count('android:label="迅雷字幕助手（日语测试版）"') == 1
manifest.write_text(m.replace('android:label="迅雷字幕助手（日语测试版）"', 'android:label="翻译助手"'), encoding="utf-8")
m = activity_file.read_text()
assert m.count('text = "迅雷实时中文字幕助手"') == 1
activity_file.write_text(m.replace('text = "迅雷实时中文字幕助手"', 'text = "翻译助手"'), encoding="utf-8")
s = service.read_text()
assert s.count('.setContentTitle("迅雷实时中文字幕助手")') == 1
service.write_text(s.replace('.setContentTitle("迅雷实时中文字幕助手")', '.setContentTitle("翻译助手")'), encoding="utf-8")
print("Applied 1.2.4 startup and status fix; subtitle overlay unchanged.")
