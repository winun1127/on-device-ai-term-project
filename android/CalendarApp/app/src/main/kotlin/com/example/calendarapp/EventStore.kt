package com.example.calendarapp

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.time.LocalDate
import kotlin.random.Random

/** A calendar event: an appointment at a set time (GLOSSARY: 일정). */
data class Event(val eventId: String, val title: String, val datetime: String)

/**
 * App-private calendar (one JSON array in SharedPreferences). The first use fills it with the
 * sample events placed around [today]; [reset] puts the sample events back.
 */
class EventStore(context: Context, private val today: () -> LocalDate = LocalDate::now) {
    private val prefs = context.getSharedPreferences("events", Context.MODE_PRIVATE)

    /** All events in time order. */
    @Synchronized
    fun all(): List<Event> = load().sortedBy { it.datetime }

    /** The events on [date] (`YYYY-MM-DD`) in time order. */
    fun onDate(date: String): List<Event> = all().filter { it.datetime.startsWith("${date}T") }

    @Synchronized
    fun add(title: String, datetime: String): Event {
        val events = load()
        var id: String
        do {
            id = "%08x".format(Random.nextInt())
        } while (events.any { it.eventId == id })
        val event = Event(id, title, datetime)
        save(events + event)
        return event
    }

    /** Changes the non-null fields; returns the updated event, or null if [eventId] is unknown. */
    @Synchronized
    fun update(eventId: String, title: String?, datetime: String?): Event? {
        val events = load()
        val old = events.find { it.eventId == eventId } ?: return null
        val new = old.copy(title = title ?: old.title, datetime = datetime ?: old.datetime)
        save(events.map { if (it === old) new else it })
        return new
    }

    /** Returns false if [eventId] is unknown. */
    @Synchronized
    fun delete(eventId: String): Boolean {
        val events = load()
        if (events.none { it.eventId == eventId }) return false
        save(events.filter { it.eventId != eventId })
        return true
    }

    @Synchronized
    fun reset() {
        save(samples())
    }

    private fun samples(): List<Event> {
        val day = today()
        return SAMPLES.map { (id, title, offset, time) -> Event(id, title, "${day.plusDays(offset)}T$time") }
    }

    private fun load(): List<Event> {
        val json = prefs.getString(KEY, null) ?: return samples().also(::save)
        val array = JSONArray(json)
        return (0 until array.length()).map {
            val o = array.getJSONObject(it)
            Event(o.getString("event_id"), o.getString("title"), o.getString("datetime"))
        }
    }

    private fun save(events: List<Event>) {
        val array = JSONArray()
        events.forEach {
            array.put(JSONObject().put("event_id", it.eventId).put("title", it.title).put("datetime", it.datetime))
        }
        prefs.edit().putString(KEY, array.toString()).commit()
    }

    private data class Sample(val id: String, val title: String, val dayOffset: Long, val time: String)

    private companion object {
        const val KEY = "events"

        /** Fixed IDs; tomorrow's two events are the golden tool result of ticket 15. */
        val SAMPLES =
            listOf(
                Sample("a1c4e702", "Team standup", 0, "09:30:00"),
                Sample("6e2b9f14", "Lunch with Jisoo", 0, "12:30:00"),
                Sample("3f9a1c2e", "Meeting with Mina", 1, "14:00:00"),
                Sample("b07d4e81", "Dentist", 1, "17:30:00"),
                Sample("d58c3a96", "Movie night", 2, "19:00:00"),
            )
    }
}
