package com.example.thundersubtitles

import android.app.Activity
import android.app.Instrumentation
import android.os.Bundle
import org.vosk.Model
import org.vosk.Recognizer
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

// Compiled ONLY into the disposable x86_64 emulator test APK, never the user APK.
class OfflineSmoke : Instrumentation() {
    override fun onCreate(args: Bundle?) { super.onCreate(args); start() }
    override fun onStart() {
        val result = Bundle()
        try {
            val latch = CountDownLatch(1)
            var path: String? = null
            var error: String? = null
            val ctx = targetContext
            ModelInstaller.ensureModel(ctx, ModelInstaller.languages.first(),
                { android.util.Log.i("OfflineSmoke", it) },
                { path = it; latch.countDown() },
                { error = it; latch.countDown() })
            check(latch.await(180, TimeUnit.SECONDS)) { "Installer timed out" }
            check(error == null && path != null) { "Installer failed: $error" }
            val model = Model(path!!)
            try {
                val rec = Recognizer(model, 16000f)
                try {
                    NanoTranslator(ModelInstaller.translationPath(ctx).toPath()).use { tr ->
                        val cases = listOf(
                            "すみません、これはいくらですか。" to "不好意思，请问多少钱？",
                            "明日は来なくても大丈夫です。" to "明天不来也没关系。",
                            "この薬は一日に二回飲んでください。" to "请一天服用两次这种药。"
                        )
                        for ((ja, expected) in cases) {
                            val got = tr.translate(ja)
                            check(got == expected || (ja == "すみません、これはいくらですか。" && got == "不好意思，请问多少钱呢？")) { "Translation mismatch: $got vs $expected" }
                        }
                    }
                } finally { rec.close() }
            } finally { model.close() }
            result.putString("stream", "\nANDROID_OFFLINE_SMOKE_PASS: unpack, Vosk, ONNX, 3 accepted translations\n")
            finish(Activity.RESULT_OK, result)
        } catch (e: Throwable) {
            val info = generateSequence(e) { it.cause }.take(5).joinToString(" <- ") { it.toString() }
            android.util.Log.e("OfflineSmoke", "failure", e)
            result.putString("stream", "\nANDROID_OFFLINE_SMOKE_FAIL: $info\n")
            finish(Activity.RESULT_CANCELED, result)
        }
    }
}
