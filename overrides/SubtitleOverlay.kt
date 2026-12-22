package com.example.thundersubtitles

import android.content.Context
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.view.Gravity
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView

/** Transparent, compact subtitle overlay anchored at bottom-center. */
class SubtitleOverlay(context: Context) {
    private val appContext = context.applicationContext
    private val windowManager =
        appContext.getSystemService(Context.WINDOW_SERVICE) as WindowManager

    // The full-screen transparent root lets us center a compact text block.
    private val root = FrameLayout(appContext)
    private val textBlock = LinearLayout(appContext).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.START
        setPadding(dp(2), 0, dp(2), 0)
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
        maxWidth = (appContext.resources.displayMetrics.widthPixels * 0.88f).toInt()
    }

    private val translated = TextView(appContext).apply {
        textSize = 14f
        setTextColor(0xFFFFE9A6.toInt())
        typeface = Typeface.create("sans-serif", Typeface.NORMAL)
        gravity = Gravity.START
        includeFontPadding = false
        maxLines = 1
        ellipsize = android.text.TextUtils.TruncateAt.END
        maxWidth = (appContext.resources.displayMetrics.widthPixels * 0.88f).toInt()
    }

    private val params = WindowManager.LayoutParams(
        WindowManager.LayoutParams.MATCH_PARENT,
        WindowManager.LayoutParams.MATCH_PARENT,
        WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
            WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
            WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
        PixelFormat.TRANSLUCENT
    ).apply {
        gravity = Gravity.TOP or Gravity.START
    }

    private var attached = false

    init {
        textBlock.addView(source, LinearLayout.LayoutParams(-2, -2))
        textBlock.addView(
            translated,
            LinearLayout.LayoutParams(-2, -2).apply { topMargin = dp(2) }
        )
        root.addView(
            textBlock,
            FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL).apply {
                bottomMargin = dp(48)
            }
        )
    }

    fun show() {
        if (!attached) {
            windowManager.addView(root, params)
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
            runCatching { windowManager.removeView(root) }
            attached = false
        }
    }

    private fun dp(value: Int) =
        (value * appContext.resources.displayMetrics.density).toInt()
}
