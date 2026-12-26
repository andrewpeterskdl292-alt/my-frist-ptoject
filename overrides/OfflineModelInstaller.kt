package com.example.thundersubtitles

import android.content.Context
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.security.MessageDigest
import java.util.zip.ZipInputStream

data class SpeechLanguage(val label:String,val tag:String,val modelFolder:String,val modelUrl:String="")
object ModelInstaller {
    val languages=listOf(SpeechLanguage("日语","ja","vosk-model-small-ja-0.22"))
    private val lock=Any()
    private const val ROOT="offline-model-v1"
    fun translationPath(context:Context)=File(context.filesDir, "$ROOT/nano")
    fun ensureModel(context:Context,language:SpeechLanguage,onProgress:(String)->Unit,onReady:(String)->Unit,onError:(String)->Unit) {
        Thread {
            try { synchronized(lock) { install(context,language,onProgress,onReady) } }
            catch(e:Exception){ onError(e.message ?: "内置模型准备失败") }
        }.apply { name="offline-model-installer";start() }
    }
    private fun hex(hash:ByteArray)=hash.joinToString(""){ "%02x".format(it.toInt() and 255) }
    private fun copyChecked(input:InputStream, dest:File, expectedSize:Long, expectedHash:String, update:(Long)->Unit) {
        dest.parentFile?.mkdirs()
        val md=MessageDigest.getInstance("SHA-256")
        var total=0L
        input.use { stream -> dest.outputStream().use { out ->
            val buffer=ByteArray(256*1024)
            while(true){val n=stream.read(buffer);if(n<0)break;total+=n
                if(total>expectedSize)throw IOException("模型超出长度")
                out.write(buffer,0,n);md.update(buffer,0,n);update(n.toLong())}
        }}
        if(total!=expectedSize||hex(md.digest())!=expectedHash)throw IOException("内置模型校验失败")
    }
    private fun install(context:Context,language:SpeechLanguage,progress:(String)->Unit,ready:(String)->Unit) {
        val assets=context.assets
        val manifestBytes=assets.open("offline/manifest.json").use{it.readBytes()}
        val fingerprint=hex(MessageDigest.getInstance("SHA-256").digest(manifestBytes))
        val manifest=JSONObject(String(manifestBytes,Charsets.UTF_8))
        val files=manifest.getJSONArray("files")
        val dest=File(context.filesDir,ROOT)
        val speech=File(dest,"speech/${language.modelFolder}")
        fun valid():Boolean {
            if(!File(dest,"ready").isFile||File(dest,"ready").readText()!=fingerprint)return false
            if(!File(speech,"am/final.mdl").isFile||!File(speech,"conf/model.conf").isFile)return false
            for(i in 0 until files.length()){
                val f=files.getJSONObject(i)
                if(f.getString("name")!="vosk-ja.zip"&&File(dest,f.getString("name")).length()!=f.getLong("size"))return false
            }
            return true
        }
        if(valid()){progress("内置模型已就绪，无需下载");ready(speech.absolutePath);return}
        if(context.filesDir.usableSpace<600_000_000L)throw IOException("手机存储空间不足，请至少保留600MB空闲空间。")
        val stage=File(context.filesDir,"$ROOT-stage")
        stage.deleteRecursively();if(!stage.mkdirs())throw IOException("无法创建内置模型目录")
        try {
            var all=0L;for(i in 0 until files.length())all+=files.getJSONObject(i).getLong("size")
            var copied=0L;var tick=-1L
            for(i in 0 until files.length()){
                val f=files.getJSONObject(i);val name=f.getString("name")
                if(name.contains("..")||name.startsWith("/"))throw IOException("非法模型路径")
                copyChecked(assets.open("offline/$name"),File(stage,name),f.getLong("size"),f.getString("sha256")) { n ->
                    copied+=n;val now=copied/5_000_000
                    if(now!=tick){tick=now;progress("正在从安装包解包模型：${copied/1_000_000}/${all/1_000_000} MB（不联网）")}
                }
            }
            val zip=File(stage,"vosk-ja.zip")
            val voiceRoot=File(stage,"speech").apply{mkdirs()}
            val base=voiceRoot.canonicalPath+File.separator
            ZipInputStream(zip.inputStream().buffered()).use { input ->
                var len=0L
                while(true){val e=input.nextEntry?:break;val f=File(voiceRoot,e.name)
                    if(!f.canonicalPath.startsWith(base))throw IOException("非法压缩包路径")
                    if(e.isDirectory)f.mkdirs() else{f.parentFile?.mkdirs()
                        f.outputStream().use { out ->
                            val b=ByteArray(256*1024);while(true){val n=input.read(b);if(n<0)break;len+=n;if(len>200_000_000L)throw IOException("语音模型异常");out.write(b,0,n)}
                        }}
                    input.closeEntry()
                }
            }
            zip.delete()
            val v=File(voiceRoot,language.modelFolder)
            if(!File(v,"am/final.mdl").isFile||!File(v,"conf/model.conf").isFile)throw IOException("语音模型不完整")
            File(stage,"ready").writeText(fingerprint)
            if(dest.exists()&&!dest.deleteRecursively())throw IOException("无法清理旧的未完成模型")
            if(!stage.renameTo(dest)||!valid())throw IOException("内置模型就绪检查失败")
            progress("内置语音、翻译模型已就绪，无需联网")
            ready(speech.absolutePath)
        } finally { if(stage.exists())stage.deleteRecursively() }
    }
}
