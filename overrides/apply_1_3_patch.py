#!/usr/bin/env python3
"""Isolated 迅雷-only digital capture and stop-control candidate, after 1.2.4."""
from pathlib import Path
import sys
p=Path(sys.argv[1]).resolve()
src=p/"app/src/main/java/com/example/thundersubtitles"
def edit(path, changes):
    s=path.read_text()
    for old,new in changes:
        if s.count(old)!=1: raise RuntimeError(f"{path.name}: expected once: {old[:80]}")
        s=s.replace(old,new,1)
    path.write_text(s)
s=src/"SubtitleService.kt"
edit(s,[
("import android.media.MediaRecorder\n",""),
("        private const val CHANNEL_ID",'''        private const val TARGET_PLAYER = "com.xunlei.downloadprovider"
        private const val CHANNEL_ID'''),
("    private var audioRecord: AudioRecord? = null","    @Volatile private var audioRecord: AudioRecord? = null\n    private val recorderLock = Any()"),
("    private var overlay: SubtitleOverlay? = null","    private var overlay: SubtitleOverlay? = null\n    private var stopControl: FloatingStopControl? = null\n    private var playerUid: Int = -1\n    private var stopping = false"),
("intent?.action == ACTION_START && !running","intent?.action == ACTION_START && !running && !stopping"),
("            running = true\n            try {",'''            playerUid = try {
                packageManager.getApplicationInfo(TARGET_PLAYER, 0).uid
            } catch (_: android.content.pm.PackageManager.NameNotFoundException) {
                reportStatus("未找到迅雷官方安卓版；本测试版不会录制其它应用。")
                stopEverything()
                return START_NOT_STICKY
            }
            running = true
            try {'''),
("                overlay = SubtitleOverlay(this).also { it.show() }",'''                overlay = SubtitleOverlay(this).also { it.show() }
                stopControl = FloatingStopControl(this) {
                    reportStatus("翻译已关闭。")
                    stopEverything()
                }.also { it.show() }'''),
("            startProjection(resultCode, resultData)\n            prepareLocalEngines()",'''            startProjection(resultCode, resultData)
            if (projection == null) {
                stopEverything()
                return START_NOT_STICKY
            }
            prepareLocalEngines()'''),
("            if (Build.VERSION.SDK_INT >= 30) types = types or ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE\n",""),
("""                voskModel = loadedModel
                recognizer = loadedRecognizer
                translator = localTranslator
                mainHandler.post {
                    if (!running) return@post""",'''                mainHandler.post {
                    if (!running) {
                        runCatching { loadedRecognizer.close() }
                        runCatching { loadedModel.close() }
                        runCatching { localTranslator.close() }
                        return@post
                    }
                    voskModel = loadedModel
                    recognizer = loadedRecognizer
                    translator = localTranslator'''),
("""            val internal = createPlaybackRecorder()
            val internalWorked = if (internal != null) {
                reportStatus("正在尝试直接捕获迅雷内部声音…")
                captureFrom(internal, isPlayback = true)
            } else false

            if (running && !internalWorked) {
                reportStatus("未能捕获迅雷内部声音，切换为麦克风收听手机扬声器…")
                val mic = createMicrophoneRecorder()
                if (mic != null) captureFrom(mic, isPlayback = false)
                else reportStatus("麦克风启动失败，请检查录音权限")
            }""",'''            try {
                val internal = createPlaybackRecorder()
                if (internal != null) {
                    reportStatus("音源：迅雷内部音频，等待声音…")
                    captureFrom(internal)
                } else reportStatus("无法建立迅雷内部音频捕获，请检查系统授权。未启用麦克风。")
                mainHandler.post {
                    if (running) stopEverything()
                }
            } finally {
                // The capture worker owns ASR resources while it can still read.
                // Closing them on the UI thread while a native call is in flight is unsafe.
                closeRecognizer()
            }'''),
("                .addMatchingUsage(AudioAttributes.USAGE_GAME)\n                .build()","                .addMatchingUsage(AudioAttributes.USAGE_GAME)\n                .addMatchingUid(playerUid)\n                .build()"),
])
t=s.read_text()
a=t.index("    private fun createMicrophoneRecorder()")
b=t.index("    private fun captureFrom",a)
t=t[:a]+t[b:]
s.write_text(t)
edit(s,[
("private fun captureFrom(recorder: AudioRecord, isPlayback: Boolean): Boolean","private fun captureFrom(recorder: AudioRecord): Boolean"),
("        var foundPlayback = false","        var silenceReported = false"),
("""            recorder.startRecording()
            audioRecord = recorder""",'''            synchronized(recorderLock) {
                if (!running) return false
                recorder.startRecording()
                audioRecord = recorder
            }'''),
("                    if (isPlayback) foundPlayback = true\n                    if (!audioSeen) {","                    if (!audioSeen || silenceReported) {\n                        silenceReported = false"),
('reportStatus("已收到声音，正在识别日语…")','reportStatus("已收到迅雷内部声音，正在识别日语…")'),
("""                if (isPlayback && !foundPlayback && SystemClock.elapsedRealtime() - lastSoundAt > 15_000) {
                    return false
                }""",'''                if (!silenceReported && SystemClock.elapsedRealtime() - lastSoundAt > 15_000) {
                    silenceReported = true
                    reportStatus("暂未检测到迅雷声音；请继续播放。不会切换麦克风。")
                }'''),
('                                schedulePartialTranslation(partial)','                                // Accuracy first: only translate the completed utterance.'),
("            if (recorder.state != AudioRecord.STATE_INITIALIZED) return false","            if (recorder.state != AudioRecord.STATE_INITIALIZED) { reportStatus(\"迅雷内部录音初始化失败。\"); return false }"),
("                if (count <= 0) break","                if (count <= 0) { if (running) reportStatus(\"迅雷内部录音读取中断。\"); break }"),
("            return foundPlayback || !isPlayback","            return audioSeen"),
("""            runCatching { recorder.stop() }
            runCatching { recorder.release() }
            if (audioRecord === recorder) audioRecord = null""",'''            synchronized(recorderLock) {
                runCatching { recorder.stop() }
                runCatching { recorder.release() }
                if (audioRecord === recorder) audioRecord = null
            }'''),
('if (translated.isNotBlank()) reportStatus("日语→中文字幕正常运行。")','if (translated.isNotBlank()) reportStatus("迅雷内部音频：日语→中文字幕正常运行。")'),
("""        if (!running && overlay == null && projection == null) {
            stopSelf()
            return
        }
        running = false""","""        if (stopping) return
        stopping = true
        running = false"""),
("""        runCatching { audioRecord?.stop() }
        captureThread?.interrupt()
        runCatching { captureThread?.join(800) }
        captureThread = null
        audioRecord = null

        runCatching { recognizer?.close() }
        recognizer = null
        runCatching { voskModel?.close() }
        voskModel = null""",'''        // Stop the blocking read promptly; the worker releases recorder and ASR.
        synchronized(recorderLock) { runCatching { audioRecord?.stop() } }
        if (captureThread == null) closeRecognizer()
        captureThread?.interrupt()'''),
("""        overlay?.remove()
        overlay = null""",'''        stopControl?.remove()
        stopControl = null
        overlay?.remove()
        overlay = null'''),
("""    override fun onDestroy() {
        running = false
        super.onDestroy()
    }""",'''    private fun closeRecognizer() {
        runCatching { recognizer?.close() }
        recognizer = null
        runCatching { voskModel?.close() }
        voskModel = null
    }

    override fun onDestroy() {
        stopEverything()
        super.onDestroy()
    }''')
])
edit(src/"MainActivity.kt",[
("需要麦克风权限，才能在迅雷不允许内部音频捕获时使用扬声器收音备用方案。","需要系统录音权限来捕获迅雷内部音频；本版不会使用麦克风。"),
("        content.addView(label(\"翻译方向：日语 → 简体中文\"), matchWrap())","        content.addView(label(\"翻译方向：日语 → 简体中文｜版本1.3.0直采测试\"), matchWrap())\n        content.addView(label(\"音源：仅迅雷内部音频；不会切换麦克风。右上角浮动按钮可停止翻译。\"), matchWrap())"),
("小模型的识别准确度会受口音、背景音乐和扬声器音量影响。","完整句翻译优先；现有识别/翻译模型仍可能误识别或错译，待真机核验。")
])
edit(p/"app/src/main/AndroidManifest.xml",[
('    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_MICROPHONE" />\n',''),
('    <application','    <queries>\n        <package android:name="com.xunlei.downloadprovider" />\n    </queries>\n\n    <application'),
('android:foregroundServiceType="mediaProjection|microphone"','android:foregroundServiceType="mediaProjection"')
])
edit(p/"app/build.gradle.kts",[
('applicationId = "com.example.thundersubtitles.jatest"','applicationId = "com.example.thundersubtitles.jadirecttest"'),
('versionCode = 8','versionCode = 9'),
('versionName = "1.2.4-ja-startup-fix"','versionName = "1.3.0-ja-direct-test"')
])
(src/"FloatingStopControl.kt").write_text('''package com.example.thundersubtitles
import android.content.Context
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.WindowManager
import android.widget.TextView

/** Separate touchable stop button; the existing subtitle overlay is unchanged. */
class FloatingStopControl(private val context: Context, onStop: () -> Unit) {
    private val wm = context.getSystemService(Context.WINDOW_SERVICE) as WindowManager
    private fun dp(n: Int) = (n * context.resources.displayMetrics.density + .5f).toInt()
    private var attached = false
    private val view = TextView(context).apply {
        text = "关闭翻译"
        contentDescription = "关闭翻译并停止音频捕获"
        setTextColor(Color.WHITE)
        textSize = 12f
        gravity = Gravity.CENTER
        background = GradientDrawable().apply {
            setColor(0xAA252525.toInt())
            cornerRadius = dp(16).toFloat()
        }
        setOnClickListener { onStop() }
    }
    private val params = WindowManager.LayoutParams(
        dp(72), dp(44), WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
        PixelFormat.TRANSLUCENT
    ).apply {
        gravity = Gravity.TOP or Gravity.END
        x = dp(12)
        y = dp(100)
    }
    fun show() {
        if (!attached) { wm.addView(view, params); attached = true }
    }
    fun remove() {
        if (attached) { runCatching { wm.removeView(view) }; attached = false }
    }
}
''')
print("Applied isolated 1.3.0 direct audio and floating close candidate")
