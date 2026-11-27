@file:Suppress("FunctionName", "LocalVariableName", "ktlint")

package com.example.calendarapp.appfunctions

import android.app.PendingIntent
import androidx.appfunctions.AppFunctionDeclaration
import androidx.appfunctions.AppFunctionService
import androidx.appfunctions.AppFunctionServiceEntryPoint
import com.example.calendarapp.CalendarActions
import com.example.calendarapp.EventStore

/**
 * The 4 CalendarApp functions (ADR-0004). Function names, parameter names, KDoc descriptions and
 * required/optional parameters mirror the golden tools in contract/prompt_contract.json exactly
 * (checked by FunctionSchemaGoldenTest), hence the snake_case names. An unknown event_id fails
 * with AppFunctionElementNotFoundException (not in the KDoc, to keep the descriptions golden).
 *
 * The compiler generates the concrete `CalendarAppFunctionService` registered in the manifest.
 */
@AppFunctionServiceEntryPoint(
    serviceName = "CalendarAppFunctionService",
    appFunctionXmlFileName = "calendar_app_function_service",
)
abstract class CalendarFunctions : AppFunctionService() {
    private val actions by lazy { CalendarActions(this, EventStore(this)) }

    /**
     * Creates a new calendar event.
     *
     * @param title The title of the event.
     * @param datetime The date and time of the event in the format YYYY-MM-DDTHH:MM:SS.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun create_calendar_event(
        title: String,
        datetime: String,
    ): PendingIntent = actions.createCalendarEvent(title, datetime)

    /**
     * Lists the calendar events on a given day. A calendar event is an appointment at a set time; for to-do items use "list_tasks".
     *
     * @param date The day to list events for, in the format YYYY-MM-DD.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun list_calendar_events(date: String): String = actions.listCalendarEvents(date)

    /**
     * Changes the title or the date and time of a calendar event. Pass only the fields to change.
     * Required workflow: Call "list_calendar_events" first to obtain the event_id.
     *
     * @param event_id The 8-character ID of the event, obtained from list_calendar_events.
     * @param title The new title of the event.
     * @param datetime The new date and time of the event in the format YYYY-MM-DDTHH:MM:SS.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun update_calendar_event(
        event_id: String,
        title: String? = null,
        datetime: String? = null,
    ): PendingIntent = actions.updateCalendarEvent(event_id, title, datetime)

    /**
     * Deletes a calendar event.
     * Required workflow: Call "list_calendar_events" first to obtain the event_id.
     *
     * @param event_id The 8-character ID of the event, obtained from list_calendar_events.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun delete_calendar_event(event_id: String): PendingIntent = actions.deleteCalendarEvent(event_id)
}
