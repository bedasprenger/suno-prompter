package de.beda.sunoprompter

import android.util.Base64OutputStream
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.io.OutputStream
import java.net.HttpURLConnection
import java.net.URL

/** Der API-Schlüssel wird von Google abgelehnt. */
class KeyInvalid(msg: String) : Exception(msg)

/** Kein passendes Gemini-Modell erreichbar. */
class ModelUnavailable(msg: String) : Exception(msg)

/** Alle Modelle sind gerade überlastet oder das Kontingent ist erschöpft. */
class GeminiBusy(msg: String) : Exception(msg)

/** Fehlerantwort der Gemini-Schnittstelle. */
class GeminiHttpError(val code: Int, val apiMessage: String) : Exception("HTTP $code: $apiMessage")

data class PromptResult(
    val analyse: Map<String, String>,
    val titel: String,
    val style: String,
    val lyrics: String,
    val exclude: String,
    val hinweise: String,
    val modell: String,
)

/** Reine Hilfsfunktionen (ohne Android), damit sie sich testen lassen. */
object GeminiRules {
    const val AUTO = "auto"
    val FALLBACK_MODELS = listOf("gemini-3.8-flash", "gemini-3-flash", "gemini-2.5-flash")
    val RETRY_WAITS_S = listOf(5L, 15L)
    const val MAX_MODELS_ON_BUSY = 4

    fun isBusy(e: GeminiHttpError) = e.code >= 500 || e.code == 429

    fun isModelError(e: GeminiHttpError): Boolean {
        if (e.code !in 400..499) return false
        val t = e.apiMessage.lowercase()
        return e.code == 404 || ("model" in t && ("not found" in t || "not supported" in t || "no longer available" in t))
    }

    fun isKeyError(e: GeminiHttpError): Boolean {
        if (e.code !in 400..499) return false
        val t = e.apiMessage.lowercase()
        return e.code == 401 || e.code == 403 || "api key" in t || "api_key" in t
    }

    fun suggestedModel(text: String): String? =
        Regex("use\\s+models/([\\w.\\-]+)").find(text)?.groupValues?.get(1)?.trimEnd('.')

    private data class Rank(val family: Int, val stable: Boolean, val major: Int, val minor: Int, val latest: Boolean)

    private fun rank(name: String): Rank {
        val m = Regex("gemini-(\\d+)(?:\\.(\\d+))?").find(name)
        val major = m?.groupValues?.get(1)?.toIntOrNull() ?: 0
        val minor = m?.groupValues?.get(2)?.toIntOrNull() ?: 0
        val isFlash = Regex("-flash(-latest)?$|-flash-\\d").containsMatchIn(name) && "lite" !in name
        val family = if (isFlash) 0 else if ("-pro" in name) 1 else 2
        val stable = "preview" !in name && "exp" !in name
        return Rank(family, stable, major, minor, name.endsWith("-latest"))
    }

    /** Reihenfolge: stabile Flash-Modelle, dann Pro, dann Flash-Lite; jeweils neueste zuerst. */
    val MODEL_ORDER: Comparator<String> = compareBy<String> { rank(it).family }
        .thenByDescending { rank(it).stable }
        .thenByDescending { rank(it).major }
        .thenByDescending { rank(it).minor }
        .thenByDescending { rank(it).latest }

    private val USABLE = Regex("^gemini-[\\d.]+-(flash|pro)")
    private val UNSUITABLE = Regex("image|tts|audio|live|thinking|embedding|robotics|computer|customtools")

    fun filterAndSort(models: List<Pair<String, List<String>>>): List<String> = models
        .map { (name, actions) -> name.removePrefix("models/") to actions }
        .filter { (name, actions) ->
            (actions.isEmpty() || "generateContent" in actions) && USABLE.containsMatchIn(name) &&
                !UNSUITABLE.containsMatchIn(name)
        }
        .map { it.first }
        .sortedWith(MODEL_ORDER)

    fun mimeFor(fileName: String): String = when (fileName.substringAfterLast('.', "").lowercase()) {
        "wav" -> "audio/wav"
        "m4a", "mp4" -> "audio/mp4"
        "aac" -> "audio/aac"
        "ogg", "opus" -> "audio/ogg"
        "flac" -> "audio/flac"
        "aif", "aiff" -> "audio/aiff"
        else -> "audio/mp3"
    }
}

class Gemini(private val apiKey: String, private val say: (String) -> Unit = {}) {
    companion object {
        private const val BASE = "https://generativelanguage.googleapis.com"
        const val INLINE_LIMIT_BYTES = 15L * 1024 * 1024 // darüber wird die Datei-API genutzt
    }

    // ---------- HTTP ----------

    private fun open(url: String, method: String, readTimeoutMs: Int = 60_000): HttpURLConnection {
        val c = URL(url).openConnection() as HttpURLConnection
        c.requestMethod = method
        c.connectTimeout = 30_000
        c.readTimeout = readTimeoutMs
        c.setRequestProperty("x-goog-api-key", apiKey)
        return c
    }

    private fun readResponse(c: HttpURLConnection): String {
        val code = c.responseCode
        val stream = if (code in 200..299) c.inputStream else c.errorStream
        val text = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: ""
        if (code !in 200..299) {
            val msg = try {
                JSONObject(text).getJSONObject("error").optString("message", text)
            } catch (_: Exception) {
                text.ifEmpty { c.responseMessage ?: "" }
            }
            throw GeminiHttpError(code, msg)
        }
        return text
    }

    private fun getJson(path: String): JSONObject {
        val c = open("$BASE/$path", "GET")
        try {
            return JSONObject(readResponse(c))
        } finally {
            c.disconnect()
        }
    }

    private fun postJson(url: String, writeBody: (OutputStream) -> Unit): JSONObject {
        val c = open(url, "POST", readTimeoutMs = 300_000)
        try {
            c.doOutput = true
            c.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            c.setChunkedStreamingMode(64 * 1024)
            c.outputStream.use { writeBody(it) }
            return JSONObject(readResponse(c))
        } finally {
            c.disconnect()
        }
    }

    // ---------- Modelle ----------

    fun discoverModels(): List<String> {
        val all = mutableListOf<Pair<String, List<String>>>()
        var token = ""
        do {
            val json = getJson("v1beta/models?pageSize=1000" + if (token.isNotEmpty()) "&pageToken=$token" else "")
            val arr = json.optJSONArray("models") ?: JSONArray()
            for (i in 0 until arr.length()) {
                val m = arr.getJSONObject(i)
                val actions = m.optJSONArray("supportedGenerationMethods")
                val list = (0 until (actions?.length() ?: 0)).map { actions!!.getString(it) }
                all += m.optString("name") to list
            }
            token = json.optString("nextPageToken", "")
        } while (token.isNotEmpty())
        return GeminiRules.filterAndSort(all)
    }

    /**
     * Ruft Gemini auf, wiederholt bei Überlastung und weicht auf andere Modelle aus.
     * Gibt (Antwort, benutztes Modell) zurück. Gleiche Logik wie _generate im Windows-Programm.
     */
    fun generate(preferred: String, writeBody: (OutputStream) -> Unit): Pair<JSONObject, String> {
        val tried = mutableListOf<String>()
        val queue = ArrayDeque<String>()
        if (preferred.isNotEmpty() && preferred != GeminiRules.AUTO) queue.add(preferred)
        var discovered = false
        var lastErr: GeminiHttpError? = null
        var busyModels = 0
        while (true) {
            if (queue.isEmpty() && !discovered) {
                discovered = true
                try {
                    queue.addAll(discoverModels())
                } catch (e: GeminiHttpError) {
                    if (GeminiRules.isKeyError(e)) throw KeyInvalid(e.apiMessage)
                }
                queue.addAll(GeminiRules.FALLBACK_MODELS)
            }
            queue.removeAll { it in tried }
            if (queue.isEmpty() || busyModels >= GeminiRules.MAX_MODELS_ON_BUSY) break
            val model = queue.removeFirst()
            tried += model
            var busyAttempts = 0
            while (true) {
                try {
                    say("Frage $model …")
                    val url = "$BASE/v1beta/models/$model:generateContent"
                    return postJson(url, writeBody) to model
                } catch (e: GeminiHttpError) {
                    lastErr = e
                    if (GeminiRules.isBusy(e)) {
                        busyAttempts++
                        // Bei erschöpftem Kontingent (429) nur einmal kurz warten, dann wechseln
                        val limit = if (e.code == 429) 1 else GeminiRules.RETRY_WAITS_S.size
                        if (busyAttempts <= limit) {
                            val pause = GeminiRules.RETRY_WAITS_S[busyAttempts - 1]
                            say("$model ist gerade überlastet, neuer Versuch in $pause s …")
                            Thread.sleep(pause * 1000)
                            continue
                        }
                        busyModels++
                        say("$model bleibt überlastet, wechsle das Modell …")
                        if (!discovered) queue.clear() // erzwingt die Suche nach weiteren Modellen
                        break
                    }
                    if (GeminiRules.isKeyError(e) && !GeminiRules.isModelError(e)) throw KeyInvalid(e.apiMessage)
                    if (!GeminiRules.isModelError(e)) throw e
                    val hint = GeminiRules.suggestedModel(e.apiMessage)
                    if (hint != null && hint !in tried) queue.addFirst(hint)
                    break
                }
            }
        }
        val le = lastErr
        if (le != null && GeminiRules.isBusy(le)) {
            throw GeminiBusy(
                "Google Gemini ist gerade überlastet oder das Kontingent ist für den Moment aufgebraucht " +
                    "(probiert: ${tried.joinToString(", ")}). Das liegt an Google, nicht an deinem Schlüssel. " +
                    "Bitte in ein paar Minuten erneut versuchen."
            )
        }
        throw ModelUnavailable(
            "Kein passendes Gemini-Modell erreichbar (probiert: ${tried.joinToString(", ")}). Letzter Fehler: ${le?.message}"
        )
    }

    // ---------- Audio ----------

    /** Lädt große Dateien über die Datei-API hoch und gibt die Datei-URI zurück. */
    private fun uploadFile(file: File, mime: String): String {
        say("Lade Aufnahme zu Gemini hoch …")
        val start = open("$BASE/upload/v1beta/files", "POST")
        val uploadUrl: String
        try {
            start.doOutput = true
            start.setRequestProperty("X-Goog-Upload-Protocol", "resumable")
            start.setRequestProperty("X-Goog-Upload-Command", "start")
            start.setRequestProperty("X-Goog-Upload-Header-Content-Length", file.length().toString())
            start.setRequestProperty("X-Goog-Upload-Header-Content-Type", mime)
            start.setRequestProperty("Content-Type", "application/json")
            start.outputStream.use {
                it.write(JSONObject().put("file", JSONObject().put("display_name", file.name)).toString().toByteArray())
            }
            readResponse(start)
            uploadUrl = start.getHeaderField("X-Goog-Upload-URL")
                ?: throw IOException("Gemini hat keine Upload-Adresse geliefert.")
        } finally {
            start.disconnect()
        }
        val up = URL(uploadUrl).openConnection() as HttpURLConnection
        var info: JSONObject
        try {
            up.requestMethod = "POST"
            up.connectTimeout = 30_000
            up.readTimeout = 300_000
            up.doOutput = true
            up.setFixedLengthStreamingMode(file.length())
            up.setRequestProperty("X-Goog-Upload-Offset", "0")
            up.setRequestProperty("X-Goog-Upload-Command", "upload, finalize")
            up.outputStream.use { out -> file.inputStream().use { it.copyTo(out, 64 * 1024) } }
            info = JSONObject(readResponse(up)).getJSONObject("file")
        } finally {
            up.disconnect()
        }
        val name = info.getString("name")
        repeat(60) {
            when (info.optString("state")) {
                "ACTIVE" -> return info.getString("uri")
                "FAILED" -> throw IOException("Gemini konnte die Audiodatei nicht verarbeiten.")
            }
            say("Gemini verarbeitet die Aufnahme …")
            Thread.sleep(2000)
            info = getJson("v1beta/$name")
        }
        throw IOException("Gemini hat die Audiodatei nicht rechtzeitig verarbeitet.")
    }

    private fun writeJsonString(out: OutputStream, s: String) = out.write(JSONObject.quote(s).toByteArray(Charsets.UTF_8))

    fun analyze(
        model: String,
        audio: File,
        audioName: String,
        instruction: String,
        correction: Boolean = false,
    ): PromptResult {
        val mime = GeminiRules.mimeFor(audioName)
        val fileUri = if (audio.length() > INLINE_LIMIT_BYTES) uploadFile(audio, mime) else null
        val config = JSONObject()
            .put("responseMimeType", "application/json")
            .put("responseJsonSchema", JSONObject(Prompt.RESPONSE_SCHEMA))
            .put("temperature", if (correction) 0.4 else 0.8)
        val (response, used) = generate(model) { out ->
            out.write("{\"contents\":[{\"role\":\"user\",\"parts\":[".toByteArray())
            if (fileUri != null) {
                out.write("{\"fileData\":{\"mimeType\":\"$mime\",\"fileUri\":".toByteArray())
                writeJsonString(out, fileUri)
                out.write("}}".toByteArray())
            } else {
                out.write("{\"inlineData\":{\"mimeType\":\"$mime\",\"data\":\"".toByteArray())
                val b64 = Base64OutputStream(out, Base64.NO_WRAP or Base64.NO_CLOSE)
                audio.inputStream().use { it.copyTo(b64, 48 * 1024) }
                b64.close()
                out.write("\"}}".toByteArray())
            }
            out.write(",{\"text\":".toByteArray())
            writeJsonString(out, instruction)
            out.write("}]}],\"generationConfig\":".toByteArray())
            out.write(config.toString().toByteArray(Charsets.UTF_8))
            out.write("}".toByteArray())
        }
        val data = JSONObject(responseText(response))
        val a = data.optJSONObject("analyse") ?: JSONObject()
        val analyse = a.keys().asSequence().associateWith { a.opt(it)?.toString() ?: "" }
        return PromptResult(
            analyse = analyse,
            titel = data.optString("titel").take(Prompt.MAX_TITLE),
            style = (if (correction) data.optString("style") else Prompt.cleanStyle(data.optString("style")))
                .take(Prompt.MAX_STYLE),
            lyrics = data.optString("lyrics").take(Prompt.MAX_LYRICS),
            exclude = Prompt.ensureExclude(data.optString("exclude"), correction),
            hinweise = data.optString("hinweise"),
            modell = used,
        )
    }

    private fun responseText(response: JSONObject): String {
        val candidates = response.optJSONArray("candidates")
        if (candidates == null || candidates.length() == 0) {
            val reason = response.optJSONObject("promptFeedback")?.optString("blockReason") ?: "unbekannt"
            throw IOException("Gemini hat keine Antwort geliefert (Grund: $reason).")
        }
        val cand = candidates.getJSONObject(0)
        val parts = cand.optJSONObject("content")?.optJSONArray("parts") ?: JSONArray()
        val sb = StringBuilder()
        for (i in 0 until parts.length()) {
            val p = parts.getJSONObject(i)
            if (!p.optBoolean("thought", false)) sb.append(p.optString("text"))
        }
        if (sb.isBlank()) {
            throw IOException("Gemini hat eine leere Antwort geliefert (Grund: ${cand.optString("finishReason")}).")
        }
        return sb.toString()
    }

    /** Prüft Schlüssel und sucht ein funktionierendes Modell. Gibt dessen Namen zurück. */
    fun checkKey(model: String): String {
        try {
            getJson("v1beta/models?pageSize=1")
        } catch (e: GeminiHttpError) {
            if (GeminiRules.isKeyError(e)) throw KeyInvalid(e.apiMessage)
            throw e
        }
        val body = JSONObject()
            .put("contents", JSONArray().put(JSONObject().put("role", "user")
                .put("parts", JSONArray().put(JSONObject().put("text", "Antworte nur mit OK.")))))
            .toString().toByteArray(Charsets.UTF_8)
        return generate(model) { it.write(body) }.second
    }
}
