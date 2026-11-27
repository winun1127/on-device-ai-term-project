package com.example.calendarapp

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.appfunctions.AppFunctionElementNotFoundException

/** Behaviour behind the 4 CalendarApp AppFunctions (see appfunctions/CalendarFunctions). */
class CalendarActions(private val context: Context, private val store: EventStore) {
    fun createCalendarEvent(title: String, datetime: String): PendingIntent {
        store.add(title, datetime)
        return eventList()
    }

    /**
     * The events on [date] as the golden tool result of ticket 15: Python
     * `json.dumps([{event_id, title, datetime}, ...], ensure_ascii=False)`.
     */
    fun listCalendarEvents(date: String): String =
        store.onDate(date).joinToString(", ", "[", "]") {
            """{"event_id": ${pyJson(it.eventId)}, "title": ${pyJson(it.title)}, "datetime": ${pyJson(it.datetime)}}"""
        }

    fun updateCalendarEvent(eventId: String, title: String?, datetime: String?): PendingIntent {
        store.update(eventId, title, datetime) ?: throw unknown(eventId)
        return eventList()
    }

    fun deleteCalendarEvent(eventId: String): PendingIntent {
        if (!store.delete(eventId)) throw unknown(eventId)
        return eventList()
    }

    private fun unknown(eventId: String) =
        AppFunctionElementNotFoundException(
            "No calendar event with event_id $eventId. Call list_calendar_events to find the correct ID.",
        )

    private fun eventList(): PendingIntent =
        PendingIntent.getActivity(
            context,
            0,
            Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

    private companion object {
        /** A JSON string literal as Python's json.dumps(ensure_ascii=False) writes it. */
        fun pyJson(s: String): String =
            buildString {
                append('"')
                for (c in s) {
                    when (c) {
                        '"' -> append("\\\"")
                        '\\' -> append("\\\\")
                        '\n' -> append("\\n")
                        '\r' -> append("\\r")
                        '\t' -> append("\\t")
                        '\b' -> append("\\b")
                        '\u000c' -> append("\\f")
                        else -> if (c < ' ') append("\\u%04x".format(c.code)) else append(c)
                    }
                }
                append('"')
            }
    }
}
