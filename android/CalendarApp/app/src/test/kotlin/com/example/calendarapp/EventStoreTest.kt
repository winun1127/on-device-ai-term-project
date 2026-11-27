package com.example.calendarapp

import androidx.test.core.app.ApplicationProvider
import com.google.common.truth.Truth.assertThat
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.time.LocalDate

@RunWith(RobolectricTestRunner::class)
class EventStoreTest {
    private fun store(today: String = "2026-12-01") =
        EventStore(ApplicationProvider.getApplicationContext()) { LocalDate.parse(today) }

    private val sampleOnDec1 =
        listOf(
            Event("a1c4e702", "Team standup", "2026-12-01T09:30:00"),
            Event("6e2b9f14", "Lunch with Jisoo", "2026-12-01T12:30:00"),
            Event("3f9a1c2e", "Meeting with Mina", "2026-12-02T14:00:00"),
            Event("b07d4e81", "Dentist", "2026-12-02T17:30:00"),
            Event("d58c3a96", "Movie night", "2026-12-03T19:00:00"),
        )

    @Test
    fun firstUseSeedsFiveSampleEventsAroundToday() {
        assertThat(store().all()).containsExactlyElementsIn(sampleOnDec1).inOrder()
    }

    @Test
    fun sampleDatesFollowTheDayOfFirstUse() {
        assertThat(store(today = "2027-03-10").all().map { it.datetime })
            .containsExactly(
                "2027-03-10T09:30:00",
                "2027-03-10T12:30:00",
                "2027-03-11T14:00:00",
                "2027-03-11T17:30:00",
                "2027-03-12T19:00:00",
            ).inOrder()
    }

    @Test
    fun onDateListsThatDaysEventsInTimeOrder() {
        val s = store()
        s.add("Early call", "2026-12-02T08:00:00")

        assertThat(s.onDate("2026-12-02").map { it.title })
            .containsExactly("Early call", "Meeting with Mina", "Dentist").inOrder()
        assertThat(s.onDate("2026-12-05")).isEmpty()
    }

    @Test
    fun addGivesAnEightHexIdAndSurvivesANewStoreInstance() {
        val added = store().add("Café with Jun", "2026-12-04T15:00:00")

        assertThat(added.eventId).matches("[0-9a-f]{8}")
        assertThat(store().all()).contains(added)
    }

    @Test
    fun updateChangesOnlyTheGivenFields() {
        val s = store()

        assertThat(s.update("3f9a1c2e", title = null, datetime = "2026-12-02T16:00:00"))
            .isEqualTo(Event("3f9a1c2e", "Meeting with Mina", "2026-12-02T16:00:00"))
        assertThat(s.update("b07d4e81", title = "Dentist checkup", datetime = null))
            .isEqualTo(Event("b07d4e81", "Dentist checkup", "2026-12-02T17:30:00"))
        assertThat(store().onDate("2026-12-02").map { it.title }).containsExactly("Meeting with Mina", "Dentist checkup")
    }

    @Test
    fun updateOrDeleteOfAnUnknownIdChangesNothing() {
        val s = store()

        assertThat(s.update("00000000", title = "X", datetime = null)).isNull()
        assertThat(s.delete("00000000")).isFalse()
        assertThat(s.all()).containsExactlyElementsIn(sampleOnDec1).inOrder()
    }

    @Test
    fun deleteRemovesTheEventAndAnEmptyCalendarStaysEmpty() {
        val s = store()
        sampleOnDec1.forEach { assertThat(s.delete(it.eventId)).isTrue() }

        assertThat(store().all()).isEmpty()
    }

    @Test
    fun resetRestoresTheSampleEventsForTheCurrentDay() {
        store().add("Extra", "2026-12-01T20:00:00")
        store().delete("3f9a1c2e")

        val later = store(today = "2026-12-05")
        later.reset()

        assertThat(later.all().map { it.eventId to it.datetime })
            .containsExactly(
                "a1c4e702" to "2026-12-05T09:30:00",
                "6e2b9f14" to "2026-12-05T12:30:00",
                "3f9a1c2e" to "2026-12-06T14:00:00",
                "b07d4e81" to "2026-12-06T17:30:00",
                "d58c3a96" to "2026-12-07T19:00:00",
            ).inOrder()
    }
}
