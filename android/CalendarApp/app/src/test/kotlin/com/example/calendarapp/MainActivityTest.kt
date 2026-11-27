package com.example.calendarapp

import android.app.Application
import android.content.Intent
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import androidx.test.core.app.ApplicationProvider
import com.google.common.truth.Truth.assertThat
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import java.time.LocalDate

@RunWith(RobolectricTestRunner::class)
class MainActivityTest {
    private val context = ApplicationProvider.getApplicationContext<Application>()
    private val store = EventStore(context)
    private val today = LocalDate.now()

    private fun View.texts(): List<String> =
        when (this) {
            is TextView -> listOf(text.toString())
            is ViewGroup -> (0 until childCount).flatMap { getChildAt(it).texts() }
            else -> emptyList()
        }

    private fun day(offset: Long) = MainActivity.dayLabel(today.plusDays(offset).toString(), today)

    private fun sampleLines() =
        listOf(
            day(0), "09:30", "Team standup", "12:30", "Lunch with Jisoo",
            day(1), "14:00", "Meeting with Mina", "17:30", "Dentist",
            day(2), "19:00", "Movie night",
        )

    /** The texts between the event count and the Reset button. */
    private fun MainActivity.eventTexts() = findViewById<View>(android.R.id.content).texts().drop(2).dropLast(1)

    @Test
    fun showsTheEventsInTimeOrder() {
        store.add("Early call", "${today}T08:00:00")

        val texts = Robolectric.buildActivity(MainActivity::class.java).setup().get().window.decorView.texts()

        assertThat(texts).containsAtLeastElementsIn(listOf(day(0), "08:00", "Early call") + sampleLines().drop(1)).inOrder()
        assertThat(texts).contains("6 events")
    }

    @Test
    fun labelsDaysAndTimesAndKeepsMalformedValues() {
        val friday = LocalDate.parse("2026-11-27")
        assertThat(MainActivity.dayLabel("2026-11-27", friday)).isEqualTo("Today · Fri, Nov 27")
        assertThat(MainActivity.dayLabel("2026-11-28", friday)).isEqualTo("Tomorrow · Sat, Nov 28")
        assertThat(MainActivity.dayLabel("2026-12-01", friday)).isEqualTo("Tue, Dec 1")
        assertThat(MainActivity.dayLabel("next friday", friday)).isEqualTo("next friday")
        assertThat(MainActivity.timeLabel("2026-11-28T14:00:00")).isEqualTo("14:00")
        assertThat(MainActivity.timeLabel("2026-11-28 3pm")).isEqualTo("")
    }

    @Test
    fun malformedDatetimeDoesNotCrashTheScreen() {
        store.add("Odd", "tomorrow 3pm")

        val texts = Robolectric.buildActivity(MainActivity::class.java).setup().get().window.decorView.texts()

        assertThat(texts).containsAtLeast("tomorrow 3pm", "Odd").inOrder()
    }

    @Test
    fun resetButtonRestoresTheSampleEvents() {
        store.add("Extra", "${today}T20:00:00")
        store.delete("3f9a1c2e")
        val activity = Robolectric.buildActivity(MainActivity::class.java).setup().get()

        activity.findViewById<View>(R.id.reset_button).performClick()

        assertThat(store.all().map { it.eventId })
            .containsExactly("a1c4e702", "6e2b9f14", "3f9a1c2e", "b07d4e81", "d58c3a96").inOrder()
        assertThat(activity.eventTexts()).isEqualTo(sampleLines())
    }

    @Test
    fun resetActionRestoresTheSampleEvents() {
        store.delete("b07d4e81")
        val intent = Intent(MainActivity.ACTION_RESET).setClass(context, MainActivity::class.java)

        val activity = Robolectric.buildActivity(MainActivity::class.java, intent).setup().get()

        assertThat(store.all().map { it.eventId }).contains("b07d4e81")
        assertThat(activity.eventTexts()).isEqualTo(sampleLines())
    }
}
