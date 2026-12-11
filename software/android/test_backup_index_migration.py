"""Execute the Android index's actual DDL against an existing v1 SQLite database."""
from pathlib import Path
import re
import sqlite3
import unittest

SOURCE = Path(__file__).parent / 'android/app/src/main/kotlin/com/trandangkhoa/nas_client/BackupIndex.kt'


class BackupIndexMigrationTests(unittest.TestCase):
    def test_recheck_checkpoint_preserves_history_and_ignores_only_old_receipts(self):
        source = SOURCE.read_text(encoding='utf-8')
        create = source.split('override fun onCreate', 1)[1].split('override fun onUpgrade', 1)[0]
        query = re.search(r'rawQuery\("(SELECT target FROM completed[^\"]+)"', source).group(1)
        with sqlite3.connect(':memory:') as db:
            for sql in re.findall(r'db.execSQL\("([^\"]+)"\)', create): db.execute(sql)
            db.executemany('INSERT INTO completed(version,finished,destination,target) VALUES (?,?,?,?)',
                           [('current', 100, 'nas-a', 'Photo/a.jpg'), ('other', 100, 'nas-b', 'Photo/b.jpg'), ('legacy', 100, None, None)])
            self.assertEqual(db.execute(query, ('current', 0)).fetchone(), ('Photo/a.jpg',))
            self.assertIsNone(db.execute(query, ('current', 200)).fetchone())
            self.assertIsNone(db.execute(query, ('legacy', 200)).fetchone())
            # Successful check/upload confirms only that source version; no delete/reset of history.
            db.execute('UPDATE completed SET finished=? WHERE version=?', (200, 'current'))
            self.assertEqual(db.execute(query, ('current', 200)).fetchone(), ('Photo/a.jpg',))
            self.assertEqual(db.execute(query, ('other', 0)).fetchone(), ('Photo/b.jpg',))
            self.assertEqual(db.execute('SELECT COUNT(*) FROM completed').fetchone(), (3,))

    def test_v3_to_v4_keeps_every_completion_and_adds_target_lookup(self):
        source = SOURCE.read_text(encoding='utf-8')
        create = source.split('override fun onCreate', 1)[1].split('override fun onUpgrade', 1)[0]
        with sqlite3.connect(':memory:') as db:
            for sql in re.findall(r'db.execSQL\("([^\"]+)"\)', create): db.execute(sql)
            db.execute('DROP INDEX completed_target')
            for n in range(700):
                db.execute('INSERT INTO completed(version,finished,destination,target,bytes,modified) VALUES (?,?,?,?,?,?)',
                           (str(n), n, 'nas', f'Photos/{n}.jpg', 1024, 1796400000123))
            sql = re.search(r'if \(old < 4\) db.execSQL\("([^\"]+)"\)', source).group(1)
            db.execute(sql)
            self.assertEqual(db.execute('SELECT COUNT(*),MIN(finished),MAX(finished) FROM completed').fetchone(), (700, 0, 699))
            predicate = re.search(r'"(SELECT 1 FROM completed[^\"]+)"', source).group(1)
            def saved(destination='nas', path='Photos/0.jpg', size=1024, modified=1796400000000):
                return db.execute(predicate, (destination, path, size, modified, 0)).fetchone() is not None
            self.assertTrue(saved())  # The oldest record, outside the 50-item history page.
            self.assertFalse(saved(destination='another-nas'))
            self.assertFalse(saved(path='Other/0.jpg'))
            self.assertFalse(saved(size=1025))
            self.assertFalse(saved(modified=1796400010000))

    def test_v4_to_v5_adds_portable_source_metadata_without_rewriting_history(self):
        source = SOURCE.read_text(encoding='utf-8')
        upgrade = source.split('override fun onUpgrade', 1)[1].split('fun target(', 1)[0]
        statements = re.findall(r'if \(old < 5\) \{(.*?)\n        }', upgrade, re.S)
        self.assertTrue(statements, 'v5 migration must be present')
        sql = re.findall(r'db.execSQL\("([^"]+)"\)', statements[0])
        self.assertEqual(len(sql), 2)
        with sqlite3.connect(':memory:') as db:
            db.execute("CREATE TABLE completed (version TEXT PRIMARY KEY, finished INTEGER NOT NULL, destination TEXT, name TEXT, target TEXT, bytes INTEGER, modified INTEGER, taken INTEGER, search TEXT NOT NULL DEFAULT '')")
            db.execute('INSERT INTO completed(version,finished,destination,name,target,bytes,modified,taken) VALUES (?,?,?,?,?,?,?,?)',
                       ('existing', 1700000000123, 'nas', 'IMG_1.jpg', 'Photos/IMG_1.jpg', 123, 1700000000000, 1699999999000))
            for statement in sql:
                db.execute(statement)
            row = db.execute('SELECT version,finished,name,target,source_folder,mime_type FROM completed').fetchone()
            self.assertEqual(row, ('existing', 1700000000123, 'IMG_1.jpg', 'Photos/IMG_1.jpg', '', ''))
            db.execute("UPDATE completed SET source_folder=?,mime_type=? WHERE version=?", ('DCIM/Camera', 'image/jpeg', 'existing'))
            self.assertEqual(db.execute('SELECT COUNT(*),MIN(finished),MAX(source_folder) FROM completed').fetchone(), (1, 1700000000123, 'DCIM/Camera'))

    def test_history_search_schema_handles_literal_wildcards_and_pages(self):
        source = SOURCE.read_text(encoding='utf-8')
        create = source.split('override fun onCreate', 1)[1].split('override fun onUpgrade', 1)[0]
        predicate = re.search(r'val predicate = "(.*?)"', source).group(1).replace('\\\\', '\\')
        with sqlite3.connect(':memory:') as db:
            for sql in re.findall(r'db.execSQL\("([^"]+)"\)', create): db.execute(sql)
            for n in range(130):
                db.execute('INSERT INTO completed(version,finished,destination,name,target,search) VALUES (?,?,?,?,?,?)',
                           (str(n), n, 'nas', f'photo-{n}.jpg', f'Photos/{n}.jpg', f'photo-{n}.jpg'))
            db.execute('INSERT INTO completed(version,finished,destination,name,target,search) VALUES (?,?,?,?,?,?)',
                       ('literal', 131, 'nas', '100%_dep.jpg', 'Photos/100%_dep.jpg', '100%_dep.jpg'))
            rows = db.execute('SELECT version FROM completed WHERE '+predicate+' ORDER BY finished DESC,version LIMIT 50 OFFSET ?',
                              ('nas', '130', '%photo%', '50')).fetchall()
            self.assertEqual(len(rows), 50)
            self.assertEqual(rows[0], ('79',))
            literal = db.execute('SELECT version FROM completed WHERE '+predicate, ('nas', '200', '%100\\%\\_dep%')).fetchall()
            self.assertEqual(literal, [('literal',)])

    def test_upgrade_preserves_completion_keys_and_timestamps(self):
        source = SOURCE.read_text(encoding='utf-8')
        upgrade = source.split('override fun onUpgrade', 1)[1].split('fun target(', 1)[0]
        columns = re.search(r'listOf\((.*?)\)', upgrade).group(1)
        columns = re.findall(r'"([^"]+)"', columns)
        self.assertTrue(columns, 'Migration must add history fields without replacing the v1 table')
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE completed (version TEXT PRIMARY KEY, finished INTEGER NOT NULL)')
            db.execute('INSERT INTO completed VALUES (?,?)', ('existing-completed-revision', 1700000000000))
            for column in columns:
                db.execute('ALTER TABLE completed ADD COLUMN ' + column)
            for sql in re.findall(r'db.execSQL\("([^"]+)"\)', upgrade):
                if '$column' not in sql:
                    db.execute(sql)
            self.assertEqual(db.execute('SELECT version,finished,target FROM completed').fetchall(), [('existing-completed-revision', 1700000000000, None)])
            # Enrich the preserved record, never reinsert it as a new completion.
            db.execute('UPDATE completed SET destination=?,target=? WHERE version=? AND target IS NULL', ('nas', 'Photos/legacy.jpg', 'existing-completed-revision'))
            self.assertEqual(db.execute('SELECT COUNT(*),finished,target FROM completed').fetchone(), (1, 1700000000000, 'Photos/legacy.jpg'))

    def test_new_database_has_queryable_history_schema(self):
        source = SOURCE.read_text(encoding='utf-8')
        create = source.split('override fun onCreate', 1)[1].split('override fun onUpgrade', 1)[0]
        with sqlite3.connect(':memory:') as db:
            for sql in re.findall(r'db.execSQL\("([^"]+)"\)', create):
                db.execute(sql)
            db.execute('SELECT name,target,bytes,modified,taken,finished FROM completed WHERE destination=? ORDER BY finished DESC LIMIT 50', ('nas',))
            self.assertEqual(db.execute('SELECT COUNT(*) FROM completed').fetchone(), (0,))


if __name__ == '__main__':
    unittest.main()
