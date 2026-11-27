package com.example.todoapp

import androidx.test.core.app.ApplicationProvider
import com.google.common.truth.Truth.assertThat
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class TaskStoreTest {
    private fun newStore() = TaskStore(ApplicationProvider.getApplicationContext())

    private val sampleTasks =
        listOf(
            Task("5c2e9b70", "Buy milk", "2026-12-01"),
            Task("e41a07d3", "Pay rent", "2026-12-03"),
            Task("9d6f3a15", "Call the plumber", null),
            Task("b83d4c21", "Return the library books", "2026-12-05"),
            Task("07fa62e8", "Renew passport", null),
        )

    @Test
    fun firstRunHasTheFiveSampleTasksWithAndWithoutDueDates() {
        assertThat(newStore().all()).containsExactlyElementsIn(sampleTasks).inOrder()
    }

    @Test
    fun changesSurviveANewStoreInstance() {
        val store = newStore()
        store.complete("5c2e9b70")
        store.delete("07fa62e8")
        val added = store.add("Water the plants", "2026-12-10")

        assertThat(newStore().all())
            .containsExactly(
                Task("5c2e9b70", "Buy milk", "2026-12-01", completed = true),
                Task("e41a07d3", "Pay rent", "2026-12-03"),
                Task("9d6f3a15", "Call the plumber", null),
                Task("b83d4c21", "Return the library books", "2026-12-05"),
                Task(added.id, "Water the plants", "2026-12-10"),
            ).inOrder()
    }

    @Test
    fun resetRestoresTheSampleTasks() {
        val store = newStore()
        store.complete("e41a07d3")
        store.delete("9d6f3a15")
        store.add("Extra", null)

        store.reset()

        assertThat(newStore().all()).containsExactlyElementsIn(sampleTasks).inOrder()
    }
}
