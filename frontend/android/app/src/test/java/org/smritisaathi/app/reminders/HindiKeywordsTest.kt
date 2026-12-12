package org.smritisaathi.app.reminders

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class HindiKeywordsTest {
    @Test fun devanagariYes() {
        for (t in listOf("हां", "हाँ", "जी", "जी हां", "ले ली", "मैंने दवाई ले ली है", "खा लिया", "हाँ, खा लिया", "ठीक", "अच्छा", "haan", "kha liya")) {
            assertTrue(t, HindiKeywords.isYes(t))
            assertFalse(t, HindiKeywords.isDistress(t))
        }
    }

    @Test fun negativesWin() {
        for (t in listOf("नहीं", "नहीं, अभी नहीं", "ठीक नहीं", "बाद में", "नहीं खाया", "nahi")) {
            assertTrue(t, HindiKeywords.isNo(t))
            assertFalse(t, HindiKeywords.isYes(t))
        }
    }

    @Test fun distress() {
        for (t in listOf("बचाओ", "मुझे बचाओ", "मैं गिर गई", "बहुत दर्द हो रहा है", "मदद", "मदद करो", "हां, बचाओ", "सांस नहीं आ रही", "bachao")) {
            assertTrue(t, HindiKeywords.isDistress(t))
        }
        // A negated help request is not distress.
        assertFalse(HindiKeywords.isDistress("मदद नहीं चाहिए"))
        assertFalse(HindiKeywords.isDistress("नहीं, कोई मदद नहीं"))
    }

    @Test fun wholeWordsOnly() {
        assertFalse(HindiKeywords.isYes("जीवन"))
        assertFalse(HindiKeywords.isYes("hai"))
        assertFalse(HindiKeywords.isNo("नाम"))
    }

    @Test fun mood() {
        assertEquals("good", HindiKeywords.mood("अच्छा है"))
        assertEquals("okay", HindiKeywords.mood("ठीक है"))
        assertEquals("low", HindiKeywords.mood("उदास"))
        assertEquals("low", HindiKeywords.mood("ठीक नहीं"))
        assertEquals(null, HindiKeywords.mood("पता नहीं क्या"))
    }

    @Test fun plainHelpRequest() {
        for (t in listOf("मदद", "madad", "हां मदद चाहिए", "मुझे मदद चाहिए")) assertTrue(t, HindiKeywords.isPlainHelpRequest(t))
        for (t in listOf("मदद करो", "बचाओ", "मदद नहीं चाहिए", "नहीं")) assertFalse(t, HindiKeywords.isPlainHelpRequest(t))
    }
}

class HindiKeywordsSnoozeTest {
    @Test fun snooze() {
        for (t in listOf("बाद में", "अभी नहीं, बाद में", "baad mein", "थोड़ी देर में")) assertTrue(t, HindiKeywords.isSnooze(t))
        for (t in listOf("नहीं", "हां ले ली", "मदद")) assertFalse(t, HindiKeywords.isSnooze(t))
    }
}
