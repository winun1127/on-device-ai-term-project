package com.example.todoapp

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

    private fun View.texts(): List<String> =
        when (this) {
            is TextView -> listOf(text.toString())
            is ViewGroup -> (0 until childCount).flatMap { getChildAt(it).texts() }
            else -> emptyList()
        }

    private fun due(date: String) = MainActivity.dueLabel(date, LocalDate.now())

    @Test
    fun showsOpenTasksWithDueDatesAndCompletedTasksSeparately() {
        TaskStore(context).complete("5c2e9b70")

        val texts = Robolectric.buildActivity(MainActivity::class.java).setup().get().window.decorView.texts()

        assertThat(texts)
            .containsAtLeast(
                "4 open · 1 done",
                "To do (4)",
                "○", "Pay rent", due("2026-12-03"),
                "○", "Call the plumber",
                "Done (1)",
                "✓", "Buy milk", due("2026-12-01"),
            ).inOrder()
    }

    @Test
    fun labelsDueDatesAndKeepsMalformedValues() {
        val friday = LocalDate.parse("2026-11-27")
        assertThat(MainActivity.dueLabel("2026-11-27", friday)).isEqualTo("Today")
        assertThat(MainActivity.dueLabel("2026-11-28", friday)).isEqualTo("Tomorrow")
        assertThat(MainActivity.dueLabel("2026-12-03", friday)).isEqualTo("Dec 3")
        assertThat(MainActivity.dueLabel("next week", friday)).isEqualTo("next week")
        assertThat(MainActivity.isOverdue("2026-11-26", friday)).isTrue()
        assertThat(MainActivity.isOverdue("2026-11-27", friday)).isFalse()
        assertThat(MainActivity.isOverdue("next week", friday)).isFalse()
    }

    @Test
    fun resetButtonRestoresTheSampleTasks() {
        TaskStore(context).delete("e41a07d3")
        val activity = Robolectric.buildActivity(MainActivity::class.java).setup().get()

        activity.findViewById<View>(R.id.reset_button).performClick()

        assertThat(TaskStore(context).all()).isEqualTo(TaskStore.SAMPLE_TASKS)
        assertThat(activity.window.decorView.texts()).containsAtLeast("To do (5)", "Pay rent", due("2026-12-03")).inOrder()
    }

    @Test
    fun resetActionRestoresTheSampleTasks() {
        TaskStore(context).add("Extra", null)
        val intent = Intent(MainActivity.ACTION_RESET).setClass(context, MainActivity::class.java)

        val activity = Robolectric.buildActivity(MainActivity::class.java, intent).setup().get()

        assertThat(TaskStore(context).all()).isEqualTo(TaskStore.SAMPLE_TASKS)
        assertThat(activity.window.decorView.texts()).containsAtLeast("To do (5)", "Done (0)")
    }
}
