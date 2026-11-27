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
    fun showsOpenTasksWithDueDatesAndCompletedTasksSeparately() {
        TaskStore(context).complete("5c2e9b70")

        val texts = Robolectric.buildActivity(MainActivity::class.java).setup().get().window.decorView.texts()

        assertThat(texts)
            .containsAtLeast(
                "To do (4)",
                "• Pay rent (due 2026-12-03)",
                "• Call the plumber",
                "Done (1)",
                "✓ Buy milk (due 2026-12-01)",
            ).inOrder()
    }

    @Test
    fun resetButtonRestoresTheSampleTasks() {
        TaskStore(context).delete("e41a07d3")
        val activity = Robolectric.buildActivity(MainActivity::class.java).setup().get()

        activity.findViewById<View>(R.id.reset_button).performClick()

        assertThat(TaskStore(context).all()).isEqualTo(TaskStore.SAMPLE_TASKS)
        assertThat(activity.window.decorView.texts()).containsAtLeast("To do (5)", "• Pay rent (due 2026-12-03)")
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
