package com.example.appfunctions.agent.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class DemoMockReplyTest {
    @Test
    fun updateCalendarEventReportsTheNewTime() {
        assertEquals(
            "Done. The event was moved to Tue, Dec 1 at 7:00 PM.",
            DemoMockReply.replyFor(
                "com.example.calendarapp.appfunctions.CalendarFunctions#update_calendar_event",
                mapOf("event_id" to "b07d4e81", "datetime" to "2026-12-01T19:00:00"),
            ),
        )
    }

    @Test
    fun completeTask() {
        assertEquals(
            "Done. The task was marked as complete.",
            DemoMockReply.replyFor("com.example.todoapp.appfunctions.TodoFunctions#complete_task", mapOf("task_id" to "x")),
        )
    }

    @Test
    fun createTaskWithDueDate() {
        assertEquals(
            "Done. \"Pay rent\" was added to your to-do list, due Thu, Dec 3.",
            DemoMockReply.replyFor("TodoFunctions#create_task", mapOf("title" to "Pay rent", "due_date" to "2026-12-03")),
        )
    }

    @Test
    fun otherFunctionsHaveNoReply() {
        assertNull(DemoMockReply.replyFor("ChatFunctions#sendMessage", emptyMap()))
    }
}
