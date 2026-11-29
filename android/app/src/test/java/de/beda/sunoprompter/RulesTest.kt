package de.beda.sunoprompter

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class RulesTest {
    @Test
    fun styleNeverMentionsPianoOrSolo() {
        val cleaned = Prompt.cleanStyle("funk, no piano, slap bass, guitar solo, tight drums, Keys pads")
        assertEquals("funk, slap bass, tight drums", cleaned)
    }

    @Test
    fun excludeAlwaysContainsDefaults() {
        val ex = Prompt.ensureExclude("vocals, Piano")
        for (must in listOf("keys", "solo", "lead melody", "lead instrument", "vocals")) {
            assertTrue(must, ex.split(", ").any { it.equals(must, true) })
        }
        assertEquals(1, ex.split(", ").count { it.equals("piano", true) })
    }

    @Test
    fun instructionContainsAccompanimentRules() {
        val text = Prompt.buildInstruction("Funk – 70s Funk", "slap bass", "", true, "Deutsch", "", 96, "Half-Time")
        assertTrue(text.contains("KEIN Klavier"))
        assertTrue(text.contains("96 BPM"))
        assertTrue(text.contains("Half-Time"))
        assertTrue(text.contains("Funk – 70s Funk"))
        assertTrue(text.contains(Prompt.DEFAULT_EXCLUDE))
        assertFalse(text.contains("Zusätzliche Wünsche"))
    }

    @Test
    fun correctionKeepsPianoAndFixesTiming() {
        assertTrue(Styles.isCorrection(Styles.CORRECTION))
        assertTrue(Styles.substyles(Styles.CORRECTION).size >= 2)
        val text = Prompt.buildCorrectionInstruction(
            "${Styles.CORRECTION} – Nur Klavier, taktgenau", "solo acoustic piano only", true, "Deutsch", "", 88,
        )
        assertTrue(text.contains("88 BPM"))
        assertTrue(text.contains("Takt und Metrum"))
        assertTrue(text.contains("Klavier ist hier das Hauptinstrument"))
        assertFalse(text.contains("KEIN Klavier"))
        assertTrue(text.contains(Prompt.CORRECTION_EXCLUDE))
        val ex = Prompt.ensureExclude("drums, piano, Keys", correction = true).split(", ").map { it.lowercase() }
        assertFalse(ex.contains("piano"))
        assertFalse(ex.contains("keys"))
        assertTrue(ex.contains("drums"))
        assertTrue(ex.contains("rubato"))
    }

    @Test
    fun modelsSortedFlashFirstNewestFirst() {
        val sorted = GeminiRules.filterAndSort(
            listOf(
                "models/gemini-2.5-flash" to listOf("generateContent"),
                "models/gemini-3.8-pro" to listOf("generateContent"),
                "models/gemini-3.8-flash" to listOf("generateContent"),
                "models/gemini-3.8-flash-lite" to listOf("generateContent"),
                "models/gemini-3.9-flash-preview" to listOf("generateContent"),
                "models/gemini-3.8-flash-tts" to listOf("generateContent"),
                "models/text-embedding-004" to listOf("embedContent"),
            )
        )
        assertEquals(
            listOf("gemini-3.8-flash", "gemini-2.5-flash", "gemini-3.8-pro", "gemini-3.8-flash-lite", "gemini-3.9-flash-preview"),
            sorted,
        )
    }

    @Test
    fun errorClassification() {
        assertTrue(GeminiRules.isBusy(GeminiHttpError(503, "overloaded")))
        assertTrue(GeminiRules.isBusy(GeminiHttpError(429, "quota")))
        assertTrue(GeminiRules.isKeyError(GeminiHttpError(400, "API key not valid. Please pass a valid API key.")))
        assertTrue(GeminiRules.isModelError(GeminiHttpError(404, "models/x is not found")))
        assertEquals("gemini-3.8-flash", GeminiRules.suggestedModel("is no longer available, use models/gemini-3.8-flash."))
    }

    @Test
    fun everyGenreHasSubstyles() {
        for (g in Styles.GENRES.keys) assertTrue(g, Styles.substyles(g).isNotEmpty())
        assertEquals("audio/wav", GeminiRules.mimeFor("Take 1.WAV"))
        assertEquals("audio/mp3", GeminiRules.mimeFor("song.mp3"))
    }
}
