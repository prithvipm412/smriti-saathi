package org.smritisaathi.app.reminders

/**
 * Small local Hindi word lists, used only as a fallback when `/api/interpret`
 * can't be reached (phone offline) — the backend is otherwise the single
 * source of truth for yes/no/distress interpretation, per API_CONTRACT.md.
 * Also used directly by fall detection (Part 3), where there's no
 * dose/check-in `prompt` context for `/api/interpret` to interpret against.
 */
object HindiKeywords {
    private val YES = listOf(
        "haan", "han", "ha ", "ji haan", "ले लिया", "ले ली", "ले लिया है", "liya",
        "kar liya", "ho gaya", "kha liya", "khaa liya", "pi liya", "theek", "theek hoon",
        "thik", "achha", "yes",
    )
    private val NO = listOf("nahi", "nahin", "na ", "abhi nahi", "baad mein", "no")
    private val DISTRESS = listOf(
        "bachao", "madad", "help", "dard", "gir gaya", "gir gayi", "gira", "chakkar",
        "saans nahi", "dum ghut", "accident", "khoon", "ambulance",
    )

    fun isDistress(text: String) = containsAny(text, DISTRESS)
    fun isYes(text: String) = containsAny(text, YES) && !containsAny(text, NO)
    fun isNo(text: String) = containsAny(text, NO)

    private fun containsAny(text: String, words: List<String>): Boolean {
        val normalized = " ${text.lowercase().trim()} "
        return words.any { normalized.contains(it) }
    }
}
