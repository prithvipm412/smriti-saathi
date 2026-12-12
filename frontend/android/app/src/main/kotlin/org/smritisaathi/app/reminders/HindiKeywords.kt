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

    private val MOOD_GOOD = listOf("achha", "accha", "acha", "badhiya", "bahut achha", "khush", "अच्छा", "बढ़िया", "खुश")
    private val MOOD_OKAY = listOf("theek", "thik", "thik thak", "theek thaak", "ठीक")
    private val MOOD_LOW = listOf("udaas", "udas", "dukhi", "bura", "kharab", "उदास", "दुखी", "खराब")

    fun isDistress(text: String) = containsAny(text, DISTRESS)

    private val HELP_REQUEST_WORDS = setOf("madad", "help", "मदद")
    private val HELP_FILLER = setOf(
        "haan", "han", "ha", "ji", "hmm", "chahiye", "chaahiye", "mujhe", "hai", "thodi", "zarurat", "jarurat", "ki", "please",
        "हाँ", "हां", "जी", "चाहिए", "मुझे", "है", "थोड़ी", "ज़रूरत", "जरूरत", "की",
    )

    /**
     * On the check-in help question ("कुछ मदद चाहिए?"), a reply made only of
     * help words plus fillers ("madad", "haan madad chahiye") answers YES:
     * it needs help. The server's distress lexicon contains "madad", so this
     * is checked before /api/interpret's verdict. Anything else, including
     * "madad karo", "bachao", "gir gayi", is left to the distress checks.
     */
    fun isPlainHelpRequest(text: String): Boolean {
        val words = text.lowercase().replace(Regex("[^\\p{L}\\p{M}\\s]"), " ").split(Regex("\\s+")).filter { it.isNotEmpty() }
        return words.any { it in HELP_REQUEST_WORDS } && words.all { it in HELP_REQUEST_WORDS || it in HELP_FILLER }
    }

    /** "good" / "okay" / "low", or null. Low wins over the others ("theek nahi, udaas"). */
    fun mood(text: String): String? = when {
        containsAny(text, MOOD_LOW) || (containsAny(text, MOOD_OKAY + MOOD_GOOD) && containsAny(text, NO)) -> "low"
        containsAny(text, MOOD_GOOD) -> "good"
        containsAny(text, MOOD_OKAY) -> "okay"
        else -> null
    }
    fun isYes(text: String) = containsAny(text, YES) && !containsAny(text, NO)
    fun isNo(text: String) = containsAny(text, NO)

    private fun containsAny(text: String, words: List<String>): Boolean {
        val normalized = " ${text.lowercase().trim()} "
        return words.any { normalized.contains(it) }
    }
}
