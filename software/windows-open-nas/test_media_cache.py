import unittest

from media_cache import PreviewCache


class PreviewCacheTests(unittest.TestCase):
    def key(self, scope='session-a', share='Photos', path='2026/a.jpg', size=3, modified='1'):
        return (scope, share, path.casefold(), size, modified)

    def test_exact_bytes_and_lru_byte_bound(self):
        cache = PreviewCache(max_bytes=7, max_item_bytes=4)
        first, second, third = self.key(path='a'), self.key(path='b'), self.key(path='c')
        self.assertTrue(cache.put(first, b'1234'))
        self.assertTrue(cache.put(second, b'56'))
        self.assertEqual(cache.byte_count, 6)
        self.assertEqual(cache.get(first), b'1234')
        self.assertTrue(cache.put(third, b'789'))
        self.assertIsNone(cache.get(second), 'least recently used entry is evicted first')
        self.assertEqual(cache.get(first), b'1234')
        self.assertEqual(cache.get(third), b'789')
        self.assertEqual(cache.byte_count, 7)

    def test_item_cap_and_empty_values_are_not_cached(self):
        cache = PreviewCache(max_bytes=8, max_item_bytes=4)
        key = self.key()
        self.assertFalse(cache.put(key, b''))
        self.assertFalse(cache.put(key, b'12345'))
        self.assertIsNone(cache.get(key))
        self.assertEqual(cache.byte_count, 0)

    def test_identity_and_file_version_are_part_of_key(self):
        cache = PreviewCache()
        key = self.key()
        self.assertTrue(cache.put(key, b'photo'))
        self.assertIsNone(cache.get(self.key(scope='session-b')))
        self.assertIsNone(cache.get(self.key(size=4)))
        self.assertIsNone(cache.get(self.key(modified='2')))
        self.assertIsNone(cache.get(self.key(share='Videos')))

    def test_path_invalidation_removes_path_and_descendants_only_in_scope(self):
        cache = PreviewCache()
        parent = self.key(path='Album')
        child = self.key(path='album\\nested\\a.jpg')
        other = self.key(path='Other\\b.jpg')
        other_scope = self.key(scope='session-b', path='Album\\c.jpg')
        for key in (parent, child, other, other_scope):
            cache.put(key, b'x')
        cache.invalidate_path('session-a', 'Photos', 'ALBUM')
        self.assertIsNone(cache.get(parent))
        self.assertIsNone(cache.get(child))
        self.assertEqual(cache.get(other), b'x')
        self.assertEqual(cache.get(other_scope), b'x')

    def test_clear_drops_all_bytes(self):
        cache = PreviewCache()
        cache.put(self.key(), b'bytes')
        cache.clear()
        self.assertEqual(cache.byte_count, 0)
        self.assertIsNone(cache.get(self.key()))


if __name__ == '__main__':
    unittest.main()
