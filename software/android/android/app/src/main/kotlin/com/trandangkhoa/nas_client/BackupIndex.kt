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
internal class BackupIndex(c: Context) : SQLiteOpenHelper(c, "backup-index.db", null, 5), java.io.Closeable {
    init { setWriteAheadLoggingEnabled(true) }
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE completed (version TEXT PRIMARY KEY, finished INTEGER NOT NULL, destination TEXT, name TEXT, target TEXT, bytes INTEGER, modified INTEGER, taken INTEGER, search TEXT NOT NULL DEFAULT '', source_folder TEXT NOT NULL DEFAULT '', mime_type TEXT NOT NULL DEFAULT '')")
        db.execSQL("CREATE INDEX completed_destination ON completed(destination, finished)")
        db.execSQL("CREATE INDEX completed_target ON completed(destination, target)")
    }
    override fun onUpgrade(db: SQLiteDatabase, old: Int, new: Int) {
        if (old < 2) {
            for (column in listOf("destination TEXT", "name TEXT", "target TEXT", "bytes INTEGER", "modified INTEGER", "taken INTEGER")) {
                db.execSQL("ALTER TABLE completed ADD COLUMN $column")
            }
            db.execSQL("CREATE INDEX completed_destination ON completed(destination, finished)")
        }
        if (old < 3) {
            db.execSQL("ALTER TABLE completed ADD COLUMN search TEXT NOT NULL DEFAULT ''")
            db.rawQuery("SELECT version,name,target FROM completed", null).use { cursor ->
                while (cursor.moveToNext()) {
                    val values = ContentValues().apply { put("search", BackupSearch.fold((cursor.getString(1) ?: "") + "\n" + (cursor.getString(2) ?: ""))) }
                    db.update("completed", values, "version=?", arrayOf(cursor.getString(0)))
                }
            }
        }
        if (old < 4) db.execSQL("CREATE INDEX IF NOT EXISTS completed_target ON completed(destination, target)")
        if (old < 5) {
            db.execSQL("ALTER TABLE completed ADD COLUMN source_folder TEXT NOT NULL DEFAULT ''")
            db.execSQL("ALTER TABLE completed ADD COLUMN mime_type TEXT NOT NULL DEFAULT ''")
        }
    }
    // null = not completed; empty = legacy record awaiting metadata enrichment.
    fun target(key: String, verifiedAfter: Long = 0): String? = readableDatabase.rawQuery("SELECT target FROM completed WHERE version=? AND finished>=?", arrayOf(key, verifiedAfter.toString())).use {
        if (!it.moveToFirst()) null else if (it.isNull(0)) "" else it.getString(0)
    }
    fun matchesTarget(destination: String, path: String, size: Long, modified: Long, verifiedAfter: Long = 0): Boolean = readableDatabase.rawQuery(
        "SELECT 1 FROM completed WHERE destination=? AND target=? AND bytes=? AND ABS(modified-?)<=2000 AND finished>=? LIMIT 1",
        arrayOf(destination, path, size.toString(), modified.toString(), verifiedAfter.toString())
    ).use { it.moveToFirst() }
    fun needsPortableMetadata(key: String): Boolean = readableDatabase.rawQuery(
        "SELECT 1 FROM completed WHERE version=? AND (source_folder='' AND mime_type='') LIMIT 1", arrayOf(key)
    ).use { it.moveToFirst() }
    fun enrichPortableMetadata(key: String, sourceFolder: String, mimeType: String) {
        val values = ContentValues().apply { put("source_folder", sourceFolder); put("mime_type", mimeType) }
        writableDatabase.update("completed", values, "version=?", arrayOf(key))
    }
    fun record(key: String, destination: String, name: String, target: String, size: Long, modified: Long, taken: Long, enrichOnly: Boolean = false, verifiedAfter: Long = 0, sourceFolder: String = "", mimeType: String = "") {
        val values = ContentValues().apply {
            put("destination", destination); put("name", name); put("target", target)
            put("bytes", size); put("modified", modified); put("taken", taken)
            put("source_folder", sourceFolder); put("mime_type", mimeType)
            put("search", BackupSearch.fold(name + "\n" + target))
        }
        if (enrichOnly) {
            // Upgrade old rows in place; keep their original completion timestamp.
            writableDatabase.update("completed", values, "version=? AND target IS NULL", arrayOf(key))
        } else {
            values.put("version", key); values.put("finished", maxOf(System.currentTimeMillis(), verifiedAfter))
            check(writableDatabase.insertWithOnConflict("completed", null, values, SQLiteDatabase.CONFLICT_REPLACE) != -1L) { "Chưa ghi được chỉ mục sao lưu" }
        }
    }
    fun summary(destination: String, query: String = "", offset: Int = 0, snapshot: Long = System.currentTimeMillis()): JSONObject {
        val position = offset.coerceAtLeast(0)
        val bound = snapshot.coerceAtLeast(0).toString()
        val total = readableDatabase.rawQuery("SELECT COUNT(*) FROM completed WHERE destination=? AND finished<=?", arrayOf(destination, bound)).use { it.moveToFirst(); it.getLong(0) }
        val predicate = "destination=? AND finished<=? AND search LIKE ? ESCAPE '\\'"
        val params = arrayOf(destination, bound, BackupSearch.pattern(query))
        val count = readableDatabase.rawQuery("SELECT COUNT(*) FROM completed WHERE $predicate", params).use { it.moveToFirst(); it.getLong(0) }
        val items = JSONArray()
        readableDatabase.rawQuery("SELECT name,target,bytes,modified,taken,finished,version FROM completed WHERE $predicate ORDER BY finished DESC,version LIMIT 50 OFFSET ?", params + position.toString()).use {
            while (it.moveToNext()) items.put(JSONObject().put("name", it.getString(0) ?: "Mục sao lưu cũ").put("path", it.getString(1) ?: "")
                .put("size", it.getLong(2)).put("modified", it.getLong(3)).put("taken", it.getLong(4)).put("finished", it.getLong(5)).put("id", it.getString(6)))
        }
        val end = position.toLong() + items.length()
        return JSONObject().put("count", count).put("total", total).put("items", items)
            .put("next", if (end < count) end else -1).put("snapshot", snapshot)
    }
}
