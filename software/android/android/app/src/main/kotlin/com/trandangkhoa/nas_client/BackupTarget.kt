package com.trandangkhoa.nas_client

/** Keeps original media names and source folders while making SMB paths safe. */
internal object BackupTarget {
    fun safeName(name: String): String = cleanComponent(name, "media")

    fun safeFolder(relativeFolder: String): String = relativeFolder.replace('\\', '/')
        .split('/')
        .mapNotNull { component -> component.takeIf { it.isNotEmpty() && it != "." && it != ".." }?.let { cleanComponent(it, "") } }
        .filter { it.isNotEmpty() }
        .joinToString("/")

    fun path(base: String, relativeFolder: String, originalName: String): String =
        listOf(base.trim('/'), safeFolder(relativeFolder), safeName(originalName))
            .filter { it.isNotEmpty() }
            .joinToString("/")

    fun legacyFallback(indexedTarget: String?, generatedLegacy: String): String =
        indexedTarget?.takeIf { it.isNotEmpty() } ?: generatedLegacy

    private fun cleanComponent(value: String, fallback: String): String = value
        .replace(Regex("[<>:\"/\\\\|?*\\u0000-\\u001f]"), "_")
        .trim('.', ' ')
        .take(255)
        .ifEmpty { fallback }
}
