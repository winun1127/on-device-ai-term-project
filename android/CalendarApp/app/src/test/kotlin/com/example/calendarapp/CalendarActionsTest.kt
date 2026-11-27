package com.example.calendarapp

import android.app.Application
import android.app.PendingIntent
import androidx.appfunctions.AppFunctionElementNotFoundException
import androidx.test.core.app.ApplicationProvider
import com.google.common.truth.Truth.assertThat
import org.json.JSONObject
import org.junit.Assert.assertThrows
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import java.io.File
import java.time.LocalDate

@RunWith(RobolectricTestRunner::class)
class CalendarActionsTest {
    private val context = ApplicationProvider.getApplicationContext<Application>()
    private val store = EventStore(context) { LocalDate.parse("2026-12-01") }
    private val actions = CalendarActions(context, store)

    private fun assertOpensTheEventList(pi: PendingIntent) {
        assertThat(shadowOf(pi).isActivity).isTrue()
        assertThat(shadowOf(pi).savedIntent.component?.className).isEqualTo("com.example.calendarapp.MainActivity")
    }

    /** The `role: tool` message of the golden case: what the model saw after list_calendar_events. */
    private val goldenToolResult: String by lazy {
        val cases = JSONObject(File(System.getProperty("promptContract")!!).readText()).getJSONArray("cases")
        val case = (0 until cases.length()).map { cases.getJSONObject(it) }
            .single { it.getString("id") == "update_calendar_event_after_list" }
        val messages = case.getJSONArray("messages")
        (0 until messages.length()).map { messages.getJSONObject(it) }
            .single { it.getString("role") == "tool" }.getString("content")
    }

    @Test
    fun listOfTheGoldenDayIsByteForByteTheGoldenToolResult() {
        assertThat(actions.listCalendarEvents("2026-12-02")).isEqualTo(goldenToolResult)
    }

    @Test
    fun listOfAnEmptyDayIsAnEmptyJsonArray() {
        assertThat(actions.listCalendarEvents("2026-12-20")).isEqualTo("[]")
    }

    @Test
    fun listEscapesTitlesTheWayPythonJsonDumpsDoes() {
        // json.dumps([...], ensure_ascii=False): non-ASCII and "/" stay raw, controls are escaped.
        store.add("Café \"Mina\" a\\b/c\nd\te\u0001", "2026-12-04T10:00:00")

        val listed = actions.listCalendarEvents("2026-12-04")

        assertThat(listed).matches(
            Regex.escape("""[{"event_id": """") + "[0-9a-f]{8}" +
                Regex.escape("""", "title": "Café \"Mina\" a\\b/c\nd\te\u0001", "datetime": "2026-12-04T10:00:00"}]"""),
        )
    }

    @Test
    fun createAddsTheEventAndOpensTheEventList() {
        val pi = actions.createCalendarEvent("Team dinner", "2026-12-03T19:30:00")

        assertThat(store.onDate("2026-12-03").map { it.title to it.datetime })
            .contains("Team dinner" to "2026-12-03T19:30:00")
        assertOpensTheEventList(pi)
    }

    @Test
    fun updateChangesTheGivenFieldsAndOpensTheEventList() {
        val pi = actions.updateCalendarEvent("3f9a1c2e", title = null, datetime = "2026-12-02T16:00:00")

        assertThat(actions.listCalendarEvents("2026-12-02")).isEqualTo(
            """[{"event_id": "3f9a1c2e", "title": "Meeting with Mina", "datetime": "2026-12-02T16:00:00"}, """ +
                """{"event_id": "b07d4e81", "title": "Dentist", "datetime": "2026-12-02T17:30:00"}]""",
        )
        assertOpensTheEventList(pi)
    }

    @Test
    fun deleteRemovesTheEventAndOpensTheEventList() {
        val pi = actions.deleteCalendarEvent("b07d4e81")

        assertThat(actions.listCalendarEvents("2026-12-02")).isEqualTo(
            """[{"event_id": "3f9a1c2e", "title": "Meeting with Mina", "datetime": "2026-12-02T14:00:00"}]""",
        )
        assertOpensTheEventList(pi)
    }

    @Test
    fun unknownEventIdFailsWithAnAppFunctionErrorAndChangesNothing() {
        val before = store.all()

        assertThrows(AppFunctionElementNotFoundException::class.java) {
            actions.updateCalendarEvent("deadbeef", title = "X", datetime = null)
        }
        assertThrows(AppFunctionElementNotFoundException::class.java) { actions.deleteCalendarEvent("deadbeef") }
        assertThat(store.all()).isEqualTo(before)
    }
}
