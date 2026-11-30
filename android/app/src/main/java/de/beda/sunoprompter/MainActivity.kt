package de.beda.sunoprompter

import android.app.Activity
import android.app.AlertDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.OpenableColumns
import android.view.View
import android.view.inputmethod.InputMethodManager
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import java.io.File
import java.io.IOException

class MainActivity : Activity() {
    private lateinit var secrets: SecretStore
    private val prefs by lazy { getSharedPreferences("settings", Context.MODE_PRIVATE) }

    private lateinit var keyStatus: TextView
    private lateinit var fileName: TextView
    private lateinit var genre: Spinner
    private lateinit var substyle: Spinner
    private lateinit var customStyle: EditText
    private lateinit var tempo: EditText
    private lateinit var feel: Spinner
    private lateinit var instrumental: CheckBox
    private lateinit var language: Spinner
    private lateinit var extra: EditText
    private lateinit var analyzeBtn: Button
    private lateinit var progress: ProgressBar
    private lateinit var status: TextView
    private lateinit var analysis: TextView
    private lateinit var fieldTitle: EditText
    private lateinit var fieldStyle: EditText
    private lateinit var fieldLyrics: EditText
    private lateinit var fieldExclude: EditText
    private lateinit var hints: TextView
    private lateinit var modeInfo: TextView
    private lateinit var keyCard: View
    private lateinit var keyInput: EditText

    private val genres = Styles.GENRES.keys.toList()
    private var busy = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        secrets = SecretStore(this)

        keyStatus = findViewById(R.id.key_status)
        fileName = findViewById(R.id.file_name)
        genre = findViewById(R.id.genre)
        substyle = findViewById(R.id.substyle)
        customStyle = findViewById(R.id.custom_style)
        tempo = findViewById(R.id.tempo)
        feel = findViewById(R.id.feel)
        instrumental = findViewById(R.id.instrumental)
        language = findViewById(R.id.language)
        extra = findViewById(R.id.extra)
        analyzeBtn = findViewById(R.id.btn_analyze)
        progress = findViewById(R.id.progress)
        status = findViewById(R.id.status)
        analysis = findViewById(R.id.analysis)
        fieldTitle = findViewById(R.id.field_title)
        fieldStyle = findViewById(R.id.field_style)
        fieldLyrics = findViewById(R.id.field_lyrics)
        fieldExclude = findViewById(R.id.field_exclude)
        hints = findViewById(R.id.hints)
        modeInfo = findViewById(R.id.mode_info)
        keyCard = findViewById(R.id.key_card)
        keyInput = findViewById(R.id.key_input)
        setupKeyCard()

        setupSpinners()
        restoreState()

        findViewById<Button>(R.id.btn_key).setOnClickListener { askForKey() }
        findViewById<Button>(R.id.btn_pick).setOnClickListener { pickAudio() }
        analyzeBtn.setOnClickListener { analyze() }
        findViewById<Button>(R.id.btn_suno).setOnClickListener { openSuno() }
        instrumental.setOnCheckedChangeListener { _, checked -> language.isEnabled = !checked }
        language.isEnabled = !instrumental.isChecked

        bindCopy(R.id.copy_title, fieldTitle, "Titel")
        bindCopy(R.id.copy_style, fieldStyle, "Style")
        bindCopy(R.id.copy_lyrics, fieldLyrics, "Lyrics")
        bindCopy(R.id.copy_exclude, fieldExclude, "Ausschließen")

        updateKeyStatus()
        handleShareIntent(intent)
        if (savedInstanceState == null && secrets.getGeminiKey() == null) askForKey()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleShareIntent(intent)
    }

    override fun onPause() {
        super.onPause()
        saveState()
    }

    // ---------- Auswahlfelder ----------

    private fun adapter(items: List<String>) =
        ArrayAdapter(this, android.R.layout.simple_spinner_item, items).apply {
            setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
        }

    private fun setupSpinners() {
        genre.adapter = adapter(genres)
        feel.adapter = adapter(Styles.TEMPO_FEELS)
        language.adapter = adapter(Styles.LANGUAGES)
        genre.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(p: AdapterView<*>?, v: View?, pos: Int, id: Long) {
                val wanted = prefs.getString("substyle", null)
                val subs = Styles.substyles(genres[pos])
                substyle.adapter = adapter(subs)
                val idx = subs.indexOf(wanted)
                if (idx >= 0) substyle.setSelection(idx)
                substyle.isEnabled = genres[pos] != Styles.CUSTOM
                updateMode(genres[pos])
            }

            override fun onNothingSelected(p: AdapterView<*>?) {}
        }
    }

    /** Zeigt den Hinweis zum Korrektur-Modus und passt Tempo-Gefühl und Ausschlüsse an. */
    private fun updateMode(g: String) {
        val correction = Styles.isCorrection(g)
        modeInfo.visibility = if (correction) View.VISIBLE else View.GONE
        feel.isEnabled = !correction
        val current = fieldExclude.text.toString()
        if (current.isEmpty() || current == Prompt.DEFAULT_EXCLUDE || current == Prompt.CORRECTION_EXCLUDE) {
            fieldExclude.setText(if (correction) Prompt.CORRECTION_EXCLUDE else Prompt.DEFAULT_EXCLUDE)
        }
    }

    private fun select(spinner: Spinner, items: List<String>, value: String?) {
        val idx = items.indexOf(value)
        if (idx >= 0) spinner.setSelection(idx)
    }

    // ---------- Zustand speichern (Android beendet die App oft im Hintergrund) ----------

    private fun saveState() {
        prefs.edit()
            .putString("genre", genre.selectedItem as? String)
            .putString("substyle", substyle.selectedItem as? String)
            .putString("feel", feel.selectedItem as? String)
            .putString("language", language.selectedItem as? String)
            .putBoolean("instrumental", instrumental.isChecked)
            .putString("custom", customStyle.text.toString())
            .putString("tempo", tempo.text.toString())
            .putString("extra", extra.text.toString())
            .putString("r_title", fieldTitle.text.toString())
            .putString("r_style", fieldStyle.text.toString())
            .putString("r_lyrics", fieldLyrics.text.toString())
            .putString("r_exclude", fieldExclude.text.toString())
            .putString("r_hints", hints.text.toString())
            .putString("r_analysis", analysis.text.toString())
            .apply()
    }

    private fun restoreState() {
        select(genre, genres, prefs.getString("genre", "Funk"))
        select(feel, Styles.TEMPO_FEELS, prefs.getString("feel", null))
        select(language, Styles.LANGUAGES, prefs.getString("language", "Deutsch"))
        instrumental.isChecked = prefs.getBoolean("instrumental", true)
        customStyle.setText(prefs.getString("custom", ""))
        tempo.setText(prefs.getString("tempo", ""))
        extra.setText(prefs.getString("extra", ""))
        fieldTitle.setText(prefs.getString("r_title", ""))
        fieldStyle.setText(prefs.getString("r_style", ""))
        fieldLyrics.setText(prefs.getString("r_lyrics", ""))
        fieldExclude.setText(prefs.getString("r_exclude", ""))
        hints.text = prefs.getString("r_hints", "")
        analysis.text = prefs.getString("r_analysis", "")
        val name = prefs.getString("audio_name", null)
        if (name != null && audioFile().exists()) fileName.text = name
    }

    // ---------- Gemini-Schlüssel ----------

    private fun updateKeyStatus() {
        keyStatus.text = if (secrets.getGeminiKey() != null) "Gemini-Schlüssel gespeichert ✓" else "Gemini-Schlüssel fehlt"
    }

    /** Zeigt das Eingabefeld für den Schlüssel direkt oben in der Seite (zuverlässiger als ein Dialog). */
    private fun askForKey() {
        keyCard.visibility = View.VISIBLE
        keyInput.setText("")
        findViewById<ScrollView>(R.id.scroll).smoothScrollTo(0, 0)
        keyInput.requestFocus()
        keyInput.post {
            (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager)
                .showSoftInput(keyInput, InputMethodManager.SHOW_IMPLICIT)
        }
    }

    private fun setupKeyCard() {
        findViewById<Button>(R.id.key_paste).setOnClickListener {
            val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            val text = cm.primaryClip?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.coerceToText(this)?.toString()
            if (text.isNullOrBlank()) {
                Toast.makeText(this, "Die Zwischenablage ist leer. Bitte den Schlüssel zuerst kopieren.", Toast.LENGTH_LONG).show()
            } else {
                keyInput.setText(text.trim())
                keyInput.setSelection(keyInput.text.length)
            }
        }
        findViewById<Button>(R.id.key_save).setOnClickListener {
            val key = keyInput.text.toString().trim().replace(Regex("\\s"), "")
            if (key.isEmpty()) {
                Toast.makeText(this, "Bitte zuerst den Schlüssel einfügen.", Toast.LENGTH_LONG).show()
                return@setOnClickListener
            }
            try {
                secrets.setGeminiKey(key)
            } catch (e: Exception) {
                showMessage("Speichern fehlgeschlagen", "Der Schlüssel konnte nicht gespeichert werden.\n\n${e.javaClass.simpleName}: ${e.message}")
                return@setOnClickListener
            }
            keyInput.setText("")
            hideKeyboard()
            keyCard.visibility = View.GONE
            updateKeyStatus()
            checkKey(key)
        }
        findViewById<Button>(R.id.key_get).setOnClickListener { openUrl("https://aistudio.google.com/apikey") }
        findViewById<Button>(R.id.key_cancel).setOnClickListener {
            hideKeyboard()
            keyCard.visibility = View.GONE
        }
    }

    private fun hideKeyboard() {
        (getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager)
            .hideSoftInputFromWindow(keyInput.windowToken, 0)
    }

    private fun currentModel(): String {
        val m = prefs.getString("model", GeminiRules.AUTO) ?: GeminiRules.AUTO
        return if (m == "gemini-2.5-flash") GeminiRules.AUTO else m
    }

    private fun checkKey(key: String) {
        runInBackground("Prüfe den Schlüssel …", {
            Gemini(key, ::progressFromBackground).checkKey(currentModel())
        }) { model ->
            prefs.edit().putString("model", model).apply()
            setStatus("Schlüssel funktioniert ($model).")
        }
    }

    // ---------- Aufnahme ----------

    private fun audioFile(): File {
        val ext = prefs.getString("audio_ext", "mp3") ?: "mp3"
        return File(filesDir, "aufnahme.$ext")
    }

    private fun pickAudio() {
        val i = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "audio/*"
        }
        startActivityForResult(i, REQ_PICK)
    }

    @Deprecated("Activity-API")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == REQ_PICK && resultCode == RESULT_OK) data?.data?.let { importAudio(it) }
    }

    private fun handleShareIntent(intent: Intent?) {
        if (intent?.action != Intent.ACTION_SEND) return
        val uri: Uri? = if (Build.VERSION.SDK_INT >= 33) {
            intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
        } else {
            @Suppress("DEPRECATION")
            intent.getParcelableExtra(Intent.EXTRA_STREAM)
        }
        if (uri != null) importAudio(uri)
        intent.action = null
    }

    private fun displayName(uri: Uri): String {
        contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
            if (c.moveToFirst()) c.getString(0)?.let { return it }
        }
        return uri.lastPathSegment ?: "aufnahme.mp3"
    }

    /** Kopiert die Aufnahme in den App-Speicher, damit sie auch nach einem Neustart verfügbar bleibt. */
    private fun importAudio(uri: Uri) {
        val name = try { displayName(uri) } catch (_: Exception) { "aufnahme.mp3" }
        var ext = name.substringAfterLast('.', "").lowercase()
        if (ext.isEmpty() || ext.length > 5) {
            ext = when (contentResolver.getType(uri)) {
                "audio/wav", "audio/x-wav", "audio/wave" -> "wav"
                "audio/mp4", "audio/m4a", "audio/x-m4a" -> "m4a"
                else -> "mp3"
            }
        }
        runInBackground("Lese die Aufnahme …", {
            filesDir.listFiles()?.filter { it.name.startsWith("aufnahme.") }?.forEach { it.delete() }
            val target = File(filesDir, "aufnahme.$ext")
            val input = contentResolver.openInputStream(uri) ?: throw IOException("Datei lässt sich nicht öffnen.")
            input.use { inp -> target.outputStream().use { inp.copyTo(it) } }
            target.length()
        }) { size ->
            prefs.edit().putString("audio_name", name).putString("audio_ext", ext).apply()
            fileName.text = "$name (${"%.1f".format(size / 1024.0 / 1024.0)} MB)"
            setStatus("Aufnahme bereit.")
        }
    }

    // ---------- Analyse ----------

    private fun analyze() {
        val key = secrets.getGeminiKey()
        if (key == null) {
            askForKey()
            return
        }
        val audio = audioFile()
        val audioName = prefs.getString("audio_name", null)
        if (audioName == null || !audio.exists()) {
            showMessage("Aufnahme fehlt", "Bitte zuerst eine MP3- oder WAV-Datei wählen.")
            return
        }
        val tempoText = tempo.text.toString().trim()
        val tempoBpm = if (tempoText.isEmpty()) null else tempoText.toIntOrNull()
        if (tempoText.isNotEmpty() && tempoBpm == null) {
            showMessage("Tempo", "Bitte eine Zahl (BPM) eingeben oder das Feld leer lassen.")
            return
        }
        saveState()
        val g = genre.selectedItem as String
        val s = (substyle.selectedItem as? String) ?: ""
        val styleName = if (g == Styles.CUSTOM) "" else "$g – $s"
        if (g == Styles.CUSTOM && customStyle.text.isBlank()) {
            showMessage("Eigener Stil", "Bitte im Feld „Eigener Stil“ beschreiben, welche Begleitung du möchtest.")
            return
        }
        val correction = Styles.isCorrection(g)
        val instruction = if (correction) Prompt.buildCorrectionInstruction(
            styleName = styleName,
            styleHint = Styles.hint(g, s),
            instrumental = instrumental.isChecked,
            language = language.selectedItem as String,
            extra = extra.text.toString(),
            tempoBpm = tempoBpm,
        ) else Prompt.buildInstruction(
            styleName = styleName,
            styleHint = Styles.hint(g, s),
            customStyle = customStyle.text.toString(),
            instrumental = instrumental.isChecked,
            language = language.selectedItem as String,
            extra = extra.text.toString(),
            tempoBpm = tempoBpm,
            tempoFeel = feel.selectedItem as String,
        )
        val model = currentModel()
        runInBackground("Gemini hört zu und analysiert … (kann 20 bis 60 Sekunden dauern)", {
            Gemini(key, ::progressFromBackground).analyze(model, audio, audioName, instruction, correction)
        }) { res -> showResult(res) }
    }

    private fun showResult(res: PromptResult) {
        val a = res.analyse
        val sb = StringBuilder()
        sb.append("Tonart ${a["tonart"] ?: "?"} · ${a["tempo_bpm"] ?: "?"} BPM · ${a["taktart"] ?: "?"} · ${a["stimmung"] ?: ""}")
        sb.append("\nForm: ${a["form"] ?: ""}")
        a["harmonik"]?.takeIf { it.isNotBlank() }?.let { sb.append("\nHarmonik: $it") }
        analysis.text = sb.toString()
        fieldTitle.setText(res.titel)
        fieldStyle.setText(res.style)
        fieldLyrics.setText(res.lyrics)
        fieldExclude.setText(res.exclude)
        hints.text = res.hinweise
        prefs.edit().putString("model", res.modell).apply()
        saveState()
        setStatus("Fertig (${res.modell}). Felder lassen sich vor dem Kopieren noch anpassen. " +
            "Für eine neue Variante einfach Stil ändern und nochmal erzeugen.")
    }

    // ---------- Kopieren / Suno ----------

    private fun bindCopy(buttonId: Int, field: EditText, label: String) {
        findViewById<Button>(buttonId).setOnClickListener {
            val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            cm.setPrimaryClip(ClipData.newPlainText(label, field.text.toString()))
            // Ab Android 13 zeigt das System selbst eine Bestätigung
            if (Build.VERSION.SDK_INT < 33) Toast.makeText(this, "$label kopiert", Toast.LENGTH_SHORT).show()
        }
    }

    private fun openSuno() {
        val launch = packageManager.getLaunchIntentForPackage("com.suno.android")
        if (launch != null) startActivity(launch) else openUrl("https://suno.com/create")
    }

    private fun openUrl(url: String) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
        } catch (_: Exception) {
            showMessage("Link", url)
        }
    }

    // ---------- Hintergrundarbeit und Meldungen ----------

    private fun setStatus(text: String) {
        status.text = text
    }

    private fun progressFromBackground(text: String) = runOnUiThread { setStatus(text) }

    private fun <T> runInBackground(startText: String, work: () -> T, onDone: (T) -> Unit) {
        if (busy) return
        busy = true
        analyzeBtn.isEnabled = false
        progress.visibility = View.VISIBLE
        setStatus(startText)
        Thread {
            val result = runCatching(work)
            runOnUiThread {
                busy = false
                analyzeBtn.isEnabled = true
                progress.visibility = View.GONE
                if (isFinishing || isDestroyed) return@runOnUiThread
                result.onSuccess(onDone).onFailure { showError(it) }
            }
        }.start()
    }

    private fun showError(e: Throwable) {
        setStatus("Fehlgeschlagen.")
        when (e) {
            is KeyInvalid -> AlertDialog.Builder(this)
                .setTitle("Gemini")
                .setMessage("Google hat den gespeicherten Schlüssel abgelehnt. Bitte einen neuen eintragen.\n\n${e.message}")
                .setPositiveButton("Schlüssel eingeben") { _, _ -> askForKey() }
                .setNegativeButton("Schließen", null)
                .show()
            is GeminiBusy -> showMessage("Gemini ist ausgelastet", e.message ?: "")
            is ModelUnavailable -> showMessage("Gemini", e.message ?: "")
            is GeminiHttpError -> showMessage("Gemini-Fehler", e.message ?: "")
            is java.net.UnknownHostException, is java.net.SocketTimeoutException, is java.net.ConnectException ->
                showMessage("Keine Verbindung", "Gemini ist nicht erreichbar. Bitte Internetverbindung prüfen.\n\n${e.message}")
            else -> showMessage("Fehler", "${e.javaClass.simpleName}: ${e.message}")
        }
    }

    private fun showMessage(title: String, text: String) {
        AlertDialog.Builder(this).setTitle(title).setMessage(text).setPositiveButton("OK", null).show()
    }

    companion object {
        private const val REQ_PICK = 1
    }
}
