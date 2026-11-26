package com.example.demoapp

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

/** Something a Mobile Actions function saved in the app. */
sealed interface Record {
    data class CalendarEvent(val title: String, val datetime: String) : Record

    data class Email(val to: String, val subject: String, val body: String?) : Record

    data class Contact(
        val firstName: String,
        val lastName: String,
        val phoneNumber: String?,
        val email: String?,
    ) : Record
}

/** App-private record log (one JSON array in SharedPreferences), oldest first. */
class RecordStore(context: Context) {
    private val prefs = context.getSharedPreferences("records", Context.MODE_PRIVATE)

    @Synchronized
    fun add(record: Record) {
        val array = load().put(record.toJson())
        prefs.edit().putString(KEY, array.toString()).commit()
    }

    @Synchronized
    fun all(): List<Record> {
        val array = load()
        return (0 until array.length()).map { array.getJSONObject(it).toRecord() }
    }

    @Synchronized
    fun clear() {
        prefs.edit().remove(KEY).commit()
    }

    private fun load() = JSONArray(prefs.getString(KEY, "[]"))

    private fun Record.toJson(): JSONObject =
        when (this) {
            is Record.CalendarEvent ->
                JSONObject().put("kind", "calendar").put("title", title).put("datetime", datetime)
            is Record.Email ->
                JSONObject().put("kind", "email").put("to", to).put("subject", subject).put("body", body)
            is Record.Contact ->
                JSONObject().put("kind", "contact").put("first_name", firstName).put("last_name", lastName)
                    .put("phone_number", phoneNumber).put("email", email)
        }

    private fun JSONObject.toRecord(): Record =
        when (val kind = getString("kind")) {
            "calendar" -> Record.CalendarEvent(getString("title"), getString("datetime"))
            "email" -> Record.Email(getString("to"), getString("subject"), optStringOrNull("body"))
            "contact" ->
                Record.Contact(
                    getString("first_name"),
                    getString("last_name"),
                    optStringOrNull("phone_number"),
                    optStringOrNull("email"),
                )
            else -> error("Unknown record kind: $kind")
        }

    private fun JSONObject.optStringOrNull(name: String): String? = if (isNull(name)) null else getString(name)

    private companion object {
        const val KEY = "records"
    }
}
