package com.koubry.pistomporange

import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import java.io.File

/** Files the app hands to the phone (terminal sessions, preset exports): written to the cache, then the share sheet. */
object Share {
    fun file(ctx: Context, name: String): File =
        File(File(ctx.cacheDir, "exports").apply { mkdirs() }, name.replace(Regex("[^A-Za-z0-9._ -]"), "_"))

    /** Android's share sheet for [f]: save to Files or Drive, mail it, send it to a computer. */
    fun send(ctx: Context, f: File, mime: String, title: String) {
        val uri = FileProvider.getUriForFile(ctx, ctx.packageName + ".updates", f)
        val send = Intent(Intent.ACTION_SEND).setType(mime).putExtra(Intent.EXTRA_STREAM, uri)
            .putExtra(Intent.EXTRA_SUBJECT, f.name).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        ctx.startActivity(Intent.createChooser(send, title).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION))
    }
}
