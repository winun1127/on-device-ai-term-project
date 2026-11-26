package com.example.demoapp

import androidx.test.core.app.ApplicationProvider
import com.google.common.truth.Truth.assertThat
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class RecordStoreTest {
    private fun newStore() = RecordStore(ApplicationProvider.getApplicationContext())

    @Test
    fun recordsAreKeptInOrderAndSurviveANewStoreInstance() {
        val store = newStore()
        store.add(Record.CalendarEvent(title = "Dentist", datetime = "2025-06-05T10:00:00"))
        store.add(Record.Email(to = "a@b.com", subject = "Hi", body = null))
        store.add(Record.Contact(firstName = "Café", lastName = "Kim", phoneNumber = "010-1234", email = null))
        store.add(Record.CalendarEvent(title = "Lunch", datetime = "2025-06-05T12:00:00"))

        val reopened = newStore()
        assertThat(reopened.all())
            .containsExactly(
                Record.CalendarEvent("Dentist", "2025-06-05T10:00:00"),
                Record.Email("a@b.com", "Hi", null),
                Record.Contact("Café", "Kim", "010-1234", null),
                Record.CalendarEvent("Lunch", "2025-06-05T12:00:00"),
            ).inOrder()
    }

    @Test
    fun clearRemovesEveryRecord() {
        val store = newStore()
        store.add(Record.CalendarEvent("Dentist", "2025-06-05T10:00:00"))
        store.add(Record.Email("a@b.com", "Hi", "body"))
        store.add(Record.Contact("A", "B", null, "a@b.com"))

        store.clear()

        assertThat(newStore().all()).isEmpty()
    }
}
