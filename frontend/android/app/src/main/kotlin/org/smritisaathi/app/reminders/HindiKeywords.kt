package org.smritisaathi.app.reminders

/**
 * Small local word lists, used only as a fallback when `/api/interpret`
 * can't be reached (phone offline) — the backend is otherwise the single
 * source of truth for yes/no/distress interpretation, per API_CONTRACT.md.
 * Also used directly by fall detection (Part 3), where there's no
 * dose/check-in `prompt` context for `/api/interpret` to interpret against.
 *
 * Android's recognizer returns Hindi replies in Devanagari ("हां", "खा लिया"),
 * sometimes Roman, so every list has both. Matching is by whole words (a
 * phrase must appear as consecutive words), so "जी" never matches inside
 * "जीवन" and "ha" never inside "hai". Callers check distress first, and a
 * negative always wins over yes ("ठीक नहीं" is no).
 */
object HindiKeywords {
    private val YES = phrases(
        "haan", "han", "ha", "ji", "ji haan", "le liya", "le li", "liya", "le li hai",
        "kar liya", "ho gaya", "kha liya", "khaa liya", "kha li", "pi liya", "pi li",
        "theek", "theek hoon", "thik", "achha", "accha", "acha", "yes",
        "हां", "जी", "जी हां", "हम्म", "ले ली", "ले लिया", "ले ली है", "ले लिया है", "लिया",
        "खा लिया", "खा ली", "खा लिया है", "पी ली", "पी लिया", "कर लिया", "हो गया",
        "ठीक", "ठीक हूं", "ठीक है", "अच्छा", "अच्छी", "बढ़िया",
    )
    private val NO = phrases(
        "nahi", "nahin", "nai", "na", "mat", "abhi nahi", "baad mein", "no",
        "नहीं", "नही", "ना", "मत", "अभी नहीं", "बाद में",
    )
    /** Only distress by themselves when not negated: "मदद नहीं चाहिए" is "no help needed". */
    private val HELP_WORDS = phrases("madad", "help", "मदद")
    private val DISTRESS = phrases(
        "bachao", "dard", "gir gaya", "gir gayi", "gir gai", "gira", "giri", "chakkar",
        "saans nahi", "dum ghut", "accident", "khoon", "ambulance", "madad karo",
        "बचाओ", "बचाइए", "दर्द", "गिर गया", "गिर गई", "गिर गयी", "गिर", "चक्कर",
        "सांस नहीं", "दम घुट", "खून", "एम्बुलेंस", "मदद करो", "मदद कीजिए",
    )
    private val MOOD_GOOD = phrases("achha", "accha", "acha", "badhiya", "khush", "अच्छा", "अच्छी", "बढ़िया", "खुश", "बहुत अच्छा")
    private val MOOD_OKAY = phrases("theek", "thik", "theek thaak", "ठीक", "ठीक ठाक", "ठीक है")
    private val MOOD_LOW = phrases("udaas", "udas", "dukhi", "bura", "kharab", "उदास", "दुखी", "बुरा", "खराब", "अकेला", "अकेली")

    private val HELP_REQUEST_WORDS = setOf("madad", "help", "मदद")
    private val HELP_FILLER = setOf(
        "haan", "han", "ha", "ji", "hmm", "chahiye", "chaahiye", "mujhe", "hai", "thodi", "zarurat", "jarurat", "ki", "please",
        "हां", "जी", "चाहिए", "मुझे", "है", "थोड़ी", "ज़रूरत", "जरूरत", "की",
    )

    fun isDistress(text: String): Boolean {
        val words = words(text)
        if (matchesAny(words, DISTRESS)) return true
        return matchesAny(words, HELP_WORDS) && !matchesAny(words, NO)
    }

    private val SNOOZE = phrases(
        "baad mein", "baad me", "thodi der", "thodi der mein", "thodi der baad",
        "बाद में", "बाद मे", "थोड़ी देर", "थोड़ी देर में", "थोड़ी देर बाद",
    )

    /** "Later" for a dose: a snooze, not a refusal. Distress still wins (checked first by callers). */
    fun isSnooze(text: String) = matchesAny(words(text), SNOOZE)

    fun isNo(text: String) = matchesAny(words(text), NO)
    fun isYes(text: String): Boolean {
        val words = words(text)
        return matchesAny(words, YES) && !matchesAny(words, NO)
    }

    /** "good" / "okay" / "low", or null. Low wins, and a negated good/okay is low ("theek nahi"). */
    fun mood(text: String): String? {
        val words = words(text)
        val negated = matchesAny(words, NO)
        return when {
            matchesAny(words, MOOD_LOW) || (negated && matchesAny(words, MOOD_OKAY + MOOD_GOOD)) -> "low"
            matchesAny(words, MOOD_GOOD) -> "good"
            matchesAny(words, MOOD_OKAY) -> "okay"
            else -> null
        }
    }

    /**
     * On the check-in help question ("कुछ मदद चाहिए?"), a reply made only of
     * help words plus fillers ("madad", "हां मदद चाहिए") answers YES: it
     * needs help. The server's distress lexicon contains "madad", so this is
     * checked before /api/interpret's verdict. Anything else, including
     * "madad karo", "bachao", "गिर गई", is left to the distress checks.
     */
    fun isPlainHelpRequest(text: String): Boolean {
        val words = words(text)
        return words.any { it in HELP_REQUEST_WORDS } && words.all { it in HELP_REQUEST_WORDS || it in HELP_FILLER }
    }

    /** Lowercased words; punctuation dropped; chandrabindu folded into anusvara (हाँ == हां), nukta dropped. */
    internal fun words(text: String): List<String> =
        text.lowercase()
            .replace('ँ', 'ं').replace("़", "")
            .replace(Regex("[^\\p{L}\\p{M}\\s]"), " ")
            .split(Regex("\\s+")).filter { it.isNotEmpty() }

    private fun phrases(vararg values: String): List<List<String>> = values.map { words(it) }.distinct()

    private fun matchesAny(words: List<String>, phrases: List<List<String>>): Boolean =
        phrases.any { phrase -> phrase.isNotEmpty() && (0..words.size - phrase.size).any { i -> words.subList(i, i + phrase.size) == phrase } }
}
