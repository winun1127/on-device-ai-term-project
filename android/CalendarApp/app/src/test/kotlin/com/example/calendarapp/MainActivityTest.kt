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

    private fun sampleLines() =
        listOf(
            "• ${today}T09:30:00  Team standup",
            "• ${today}T12:30:00  Lunch with Jisoo",
            "• ${today.plusDays(1)}T14:00:00  Meeting with Mina",
            "• ${today.plusDays(1)}T17:30:00  Dentist",
            "• ${today.plusDays(2)}T19:00:00  Movie night",
        )

    @Test
    fun showsTheEventsInTimeOrder() {
        store.add("Early call", "${today}T08:00:00")

        val texts = Robolectric.buildActivity(MainActivity::class.java).setup().get().window.decorView.texts()

        assertThat(texts).containsAtLeastElementsIn(listOf("• ${today}T08:00:00  Early call") + sampleLines()).inOrder()
    }

    @Test
    fun resetButtonRestoresTheSampleEvents() {
        store.add("Extra", "${today}T20:00:00")
        store.delete("3f9a1c2e")
        val activity = Robolectric.buildActivity(MainActivity::class.java).setup().get()

        activity.findViewById<View>(R.id.reset_button).performClick()

        assertThat(store.all().map { it.eventId })
            .containsExactly("a1c4e702", "6e2b9f14", "3f9a1c2e", "b07d4e81", "d58c3a96").inOrder()
        assertThat(activity.window.decorView.texts().filter { it.startsWith("• ") }).isEqualTo(sampleLines())
    }

    @Test
    fun resetActionRestoresTheSampleEvents() {
        store.delete("b07d4e81")
        val intent = Intent(MainActivity.ACTION_RESET).setClass(context, MainActivity::class.java)

        val activity = Robolectric.buildActivity(MainActivity::class.java, intent).setup().get()

        assertThat(store.all().map { it.eventId }).contains("b07d4e81")
        assertThat(activity.window.decorView.texts().filter { it.startsWith("• ") }).isEqualTo(sampleLines())
    }
}
