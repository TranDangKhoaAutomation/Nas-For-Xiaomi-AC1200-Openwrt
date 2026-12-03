package com.trandangkhoa.nas_client

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import org.json.JSONArray
import org.json.JSONObject

/** Completion is recorded only after upload, timestamp and atomic rename succeed. */
// SQLiteOpenHelper only implements AutoCloseable on newer Android versions.
// Explicit Closeable keeps Kotlin use() compatible with the minimum API 26.
internal class BackupIndex(c: Context) : SQLiteOpenHelper(c, "backup-index.db", null, 2), java.io.Closeable {
    init { setWriteAheadLoggingEnabled(true) }
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE completed (version TEXT PRIMARY KEY, finished INTEGER NOT NULL, destination TEXT, name TEXT, target TEXT, bytes INTEGER, modified INTEGER, taken INTEGER)")
        db.execSQL("CREATE INDEX completed_destination ON completed(destination, finished)")
    }
    override fun onUpgrade(db: SQLiteDatabase, old: Int, new: Int) {
        if (old < 2) {
            for (column in listOf("destination TEXT", "name TEXT", "target TEXT", "bytes INTEGER", "modified INTEGER", "taken INTEGER")) {
                db.execSQL("ALTER TABLE completed ADD COLUMN $column")
            }
            db.execSQL("CREATE INDEX completed_destination ON completed(destination, finished)")
        }
    }
    // null = not completed; empty = legacy record awaiting metadata enrichment.
    fun target(key: String): String? = readableDatabase.rawQuery("SELECT target FROM completed WHERE version=?", arrayOf(key)).use {
        if (!it.moveToFirst()) null else if (it.isNull(0)) "" else it.getString(0)
    }
    fun record(key: String, destination: String, name: String, target: String, size: Long, modified: Long, taken: Long, enrichOnly: Boolean = false) {
        val values = ContentValues().apply {
            put("destination", destination); put("name", name); put("target", target)
            put("bytes", size); put("modified", modified); put("taken", taken)
        }
        if (enrichOnly) {
            // Upgrade old rows in place; keep their original completion timestamp.
            writableDatabase.update("completed", values, "version=? AND target IS NULL", arrayOf(key))
        } else {
            values.put("version", key); values.put("finished", System.currentTimeMillis())
            check(writableDatabase.insertWithOnConflict("completed", null, values, SQLiteDatabase.CONFLICT_REPLACE) != -1L) { "Chưa ghi được chỉ mục sao lưu" }
        }
    }
    fun summary(destination: String): JSONObject {
        val count = readableDatabase.rawQuery("SELECT COUNT(*) FROM completed WHERE destination=?", arrayOf(destination)).use { it.moveToFirst(); it.getLong(0) }
        val items = JSONArray()
        readableDatabase.rawQuery("SELECT name,target,bytes,modified,taken,finished FROM completed WHERE destination=? ORDER BY finished DESC LIMIT 50", arrayOf(destination)).use {
            while (it.moveToNext()) items.put(JSONObject().put("name", it.getString(0)).put("path", it.getString(1))
                .put("size", it.getLong(2)).put("modified", it.getLong(3)).put("taken", it.getLong(4)).put("finished", it.getLong(5)))
        }
        return JSONObject().put("count", count).put("items", items)
    }
}
