package com.trandangkhoa.nas_client

import org.junit.Assert.assertEquals
import org.junit.Test

class BackupSearchTest {
    @Test fun vietnameseSearchIgnoresAccentsAndCase() {
        assertEquals("anh dang khoa", BackupSearch.fold("ẢNH Đặng Khoa"))
        assertEquals("%anh dang%", BackupSearch.pattern("  ẢNH Đặng  "))
    }
    @Test fun percentAndUnderscoreAreLiteralFileNameCharacters() {
        assertEquals("%100\\%\\_dep%", BackupSearch.pattern("100%_đẹp"))
        assertEquals("%a\\\\b%", BackupSearch.pattern("a\\b"))
    }
}
