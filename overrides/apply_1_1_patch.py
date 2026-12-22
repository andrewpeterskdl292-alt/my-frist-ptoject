#!/usr/bin/env python3
"""Apply the 1.1.0 lightweight subtitle patch to the extracted Android project."""
from pathlib import Path
import sys

project = Path(sys.argv[1]).resolve()
if not (project / "app/src/main/java/com/example/thundersubtitles/SubtitleService.kt").is_file():
    raise SystemExit("Cannot find Android project under: " + str(project))

def replace_once(path: Path, old: str, new: str) -> None:
    data = path.read_text(encoding="utf-8")
    count = data.count(old)
    if count != 1:
        raise SystemExit(f"Expected exactly one match in {path}, found {count}")
    path.write_text(data.replace(old, new, 1), encoding="utf-8")

overlay = project / "app/src/main/java/com/example/thundersubtitles/SubtitleOverlay.kt"
overlay.write_text("""package com.example.thundersubtitles

import android.content.Context
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.view.Gravity
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.TextView

/**
 * Lightweight subtitle overlay:
 * - fully transparent (no panel, border, or status row)
 * - centered subtitle block near the bottom, with left-aligned text
 * - original language first, Simplified Chinese second
 */
class SubtitleOverlay(context: Context) {
    private val appContext = context.applicationContext
    private val windowManager =
        appContext.getSystemService(Context.WINDOW_SERVICE) as WindowManager

    private val container = LinearLayout(appContext).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.START
        setPadding(dp(24), 0, dp(24), dp(8))
        // No background: the video remains visible behind the subtitles.
        background = null
    }

    private val source = TextView(appContext).apply {
        textSize = 13f
        setTextColor(0xFFF4F4F4.toInt())
        typeface = Typeface.create("sans-serif", Typeface.NORMAL)
        gravity = Gravity.START
        includeFontPadding = false
        maxLines = 1
        ellipsize = android.text.TextUtils.TruncateAt.END
    }

    private val translated = TextView(appContext).apply {
        textSize = 14f
        setTextColor(0xFFFFE9A6.toInt())
        typeface = Typeface.create("sans-serif", Typeface.NORMAL)
        gravity = Gravity.START
        includeFontPadding = false
        maxLines = 1
        ellipsize = android.text.TextUtils.TruncateAt.END
    }

    private val params = WindowManager.LayoutParams(
        WindowManager.LayoutParams.MATCH_PARENT,
        WindowManager.LayoutParams.WRAP_CONTENT,
        WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
            WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
            WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
        PixelFormat.TRANSLUCENT
    ).apply {
        gravity = Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL
        y = dp(48)
        width = WindowManager.LayoutParams.MATCH_PARENT
    }

    private var attached = false

    init {
        container.addView(source, LinearLayout.LayoutParams(-1, -2))
        container.addView(
            translated,
            LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(2) }
        )
    }

    fun show() {
        if (!attached) {
            windowManager.addView(container, params)
            attached = true
        }
    }

    // Status messages are intentionally not shown over the video.
    fun setStatus(@Suppress("UNUSED_PARAMETER") value: String) = Unit

    fun setSource(value: String) {
        source.post { source.text = value }
    }

    fun setTranslation(value: String) {
        translated.post { translated.text = value }
    }

    fun remove() {
        if (attached) {
            runCatching { windowManager.removeView(container) }
            attached = false
        }
    }

    private fun dp(value: Int) =
        (value * appContext.resources.displayMetrics.density).toInt()
}
""", encoding="utf-8")

service = project / "app/src/main/java/com/example/thundersubtitles/SubtitleService.kt"
replace_once(service, '''    private var lastFinalSource: String = ""
    @Volatile private var running = false
''', '''    private var lastFinalSource: String = ""
    private var lastSubmittedText: String = ""
    private var pendingPartialText: String = ""
    private var partialTranslationRunnable: Runnable? = null
    @Volatile private var running = false
''')

replace_once(service, '''        var foundPlayback = false
        try {
''', '''        var foundPlayback = false
        var lastPartial = ""
        try {
''')

replace_once(service, '''                val isFinal = activeRecognizer.acceptWaveForm(buffer, count)
                if (isFinal) {
                    val text = JSONObject(activeRecognizer.result).optString("text").trim()
                    if (text.isNotBlank()) translateSentence(text)
                } else {
                    val partial = JSONObject(activeRecognizer.partialResult).optString("partial").trim()
                    if (partial.isNotBlank()) overlay?.setSource(partial)
                }
''', '''                val isFinal = activeRecognizer.acceptWaveForm(buffer, count)
                if (isFinal) {
                    val text = JSONObject(activeRecognizer.result).optString("text").trim()
                    if (text.isNotBlank()) {
                        // Serialize UI/translation work on the main thread so a pending
                        // partial translation cannot overwrite the final sentence.
                        mainHandler.post {
                            if (running) translateSentence(text)
                        }
                    }
                    lastPartial = ""
                } else {
                    val partial = JSONObject(activeRecognizer.partialResult)
                        .optString("partial").trim()
                    if (partial.isNotBlank() && partial != lastPartial) {
                        val startsNewUtterance = lastPartial.isEmpty()
                        lastPartial = partial
                        mainHandler.post {
                            if (running) {
                                if (startsNewUtterance) {
                                    // Clear the previous sentence's Chinese line and
                                    // invalidate any late translation callback.
                                    translationSequence++
                                    lastSubmittedText = ""
                                    lastFinalSource = ""
                                    overlay?.setTranslation("")
                                }
                                overlay?.setSource(partial)
                                schedulePartialTranslation(partial)
                            }
                        }
                    }
                }
''')

service_data = service.read_text(encoding="utf-8")
start_func = service_data.index("    private fun translateSentence(text: String) {")
end_func = service_data.index("\n    private fun rms(", start_func)
new_func = """    /**
     * Translate a stable Vosk partial after a short quiet period. This can show
     * a provisional Chinese line before Vosk's final end-of-utterance result.
     * The final result supersedes the provisional translation.
     */
    private fun schedulePartialTranslation(text: String) {
        val candidate = text.trim()
        pendingPartialText = candidate
        partialTranslationRunnable?.let(mainHandler::removeCallbacks)
        partialTranslationRunnable = null

        val minimumLength = if (languageTag == "ja" || languageTag == "ko") 4 else 5
        if (candidate.length < minimumLength || candidate == lastSubmittedText) return

        val task = Runnable {
            if (running &&
                pendingPartialText == candidate &&
                candidate != lastSubmittedText
            ) {
                translateText(candidate)
            }
        }
        partialTranslationRunnable = task
        mainHandler.postDelayed(task, 850L)
    }

    private fun translateSentence(text: String) {
        val finalText = text.trim()
        if (finalText.isBlank() || finalText == lastFinalSource) return

        partialTranslationRunnable?.let(mainHandler::removeCallbacks)
        partialTranslationRunnable = null
        pendingPartialText = ""
        lastFinalSource = finalText
        overlay?.setSource(finalText)

        if (finalText == lastSubmittedText) return
        translateText(finalText)
    }

    private fun translateText(text: String) {
        val activeTranslator = translator ?: return
        lastSubmittedText = text
        val requestId = ++translationSequence

        activeTranslator.translate(text)
            .addOnSuccessListener { translated ->
                if (running && requestId == translationSequence) {
                    overlay?.setTranslation(translated)
                }
            }
            .addOnFailureListener {
                // Keep the original line visible. A later partial/final sentence can retry.
            }
    }
"""
service_data = service_data[:start_func] + new_func + service_data[end_func:]
service.write_text(service_data, encoding="utf-8")

replace_once(service, '''        running = false
        runCatching { audioRecord?.stop() }
''', '''        running = false
        partialTranslationRunnable?.let(mainHandler::removeCallbacks)
        partialTranslationRunnable = null
        pendingPartialText = ""
        translationSequence++
        runCatching { audioRecord?.stop() }
''')

app_gradle = project / "app/build.gradle.kts"
replace_once(app_gradle, "versionCode = 2", "versionCode = 3")
replace_once(app_gradle, 'versionName = "0.2.0-free"', 'versionName = "1.1.0-lightweight-free"')

readme = project / "README.md"
data = readme.read_text(encoding="utf-8")
data = data.replace("# 迅雷实时中文字幕助手（免费本地版 MVP 0.2.0）",
                    "# 迅雷实时中文字幕助手（免费本地版 1.1.0 轻量观影版）")
data = data.replace("- 通过 Android 悬浮窗显示原文和中文字幕。",
                    "- 通过完全透明的 Android 悬浮窗显示原文和中文字幕；字幕块位于屏幕底部中间，文字左对齐，原文在上、中文在下，使用小号常规字体。")
data = data.replace("- 识别结果按语句停顿后再翻译，字幕延迟会随说话速度和停顿长度变化。",
                    "- 识别过程中先显示原文；部分识别文本短暂停稳后尝试提前翻译，完整句子识别完成后再用最终结果更新。提前翻译属于临时结果，可能被最终结果修正。")
data += """

## 1.1.0 更新说明

- 移除悬浮字幕黑色背景、边框和状态提示，只保留原文与中文两行。
- 字幕位于屏幕底部中间区域，文字左对齐；原文在上、中文在下。
- 字体调整为小号常规字重，长字幕单行省略，减少遮挡。
- 增加稳定的 Vosk 部分识别文本提前翻译机制，最终识别结果会覆盖临时翻译。
- 识别模型仍为 Vosk small，翻译仍为 ML Kit 端侧翻译；本次没有更换模型，因此不能保证影视对白准确率明显提升。复杂口语、背景音乐、音质和口音仍会影响结果。
"""
readme.write_text(data, encoding="utf-8")

(project / "BUILD_STATUS.txt").write_text(
    "Build status: 1.1.0 lightweight subtitle UI and partial-translation improvements applied.\n"
    "Changes: transparent overlay; bottom-center subtitle block with left-aligned text; "
    "original line first, Simplified Chinese second; smaller regular-weight text; "
    "stable partial results may be translated before the final utterance result.\n"
    "Recognition/translation engines remain Vosk small models and Google ML Kit on-device translation. "
    "This may reduce perceived delay during pauses but does not guarantee higher recognition or translation accuracy.\n"
    "APK build and vivo device validation: pending.\n"
    "No paid API, OpenAI API key, or self-hosted translation relay required.\n",
    encoding="utf-8"
)
print("Patch applied to", project)
