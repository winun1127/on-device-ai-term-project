package com.example.demoapp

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

@RunWith(RobolectricTestRunner::class)
class MainActivityTest {
    private val context = ApplicationProvider.getApplicationContext<Application>()

    private fun View.texts(): List<String> =
        when (this) {
            is TextView -> listOf(text.toString())
            is ViewGroup -> (0 until childCount).flatMap { getChildAt(it).texts() }
            else -> emptyList()
        }

    @Test
    fun showsSavedRecordsAndTheSectionThatWasJustSaved() {
        RecordStore(context).add(Record.CalendarEvent("Dentist", "2025-06-05T10:00:00"))
        RecordStore(context).add(Record.Contact("Jane", "Doe", "010-1234-5678", null))
        val intent = Intent(context, MainActivity::class.java).putExtra(MainActivity.EXTRA_SECTION, "calendar")

        val activity = Robolectric.buildActivity(MainActivity::class.java, intent).setup().get()
        val texts = activity.window.decorView.texts()

        assertThat(texts).containsAtLeast("Saved: Calendar events", "• Dentist @ 2025-06-05T10:00:00", "• Jane Doe / 010-1234-5678")
        assertThat(texts).contains("Emails (0)")
    }

    @Test
    fun resetButtonClearsAllRecords() {
        RecordStore(context).add(Record.CalendarEvent("Dentist", "2025-06-05T10:00:00"))
        RecordStore(context).add(Record.Email("a@b.com", "Hi", null))
        val activity = Robolectric.buildActivity(MainActivity::class.java).setup().get()

        activity.findViewById<View>(R.id.reset_button).performClick()

        assertThat(RecordStore(context).all()).isEmpty()
        assertThat(activity.window.decorView.texts())
            .containsAtLeast("Calendar events (0)", "Emails (0)", "Contacts (0)")
    }

    @Test
    fun resetActionClearsAllRecords() {
        RecordStore(context).add(Record.Contact("Jane", "Doe", null, null))
        val intent = Intent(MainActivity.ACTION_RESET).setClass(context, MainActivity::class.java)

        val activity = Robolectric.buildActivity(MainActivity::class.java, intent).setup().get()

        assertThat(RecordStore(context).all()).isEmpty()
        assertThat(activity.window.decorView.texts()).contains("Contacts (0)")
    }
}
