package com.example.todoapp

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

@RunWith(RobolectricTestRunner::class)
class TodoActionsTest {
    private val context = ApplicationProvider.getApplicationContext<Application>()
    private val store = TaskStore(context)
    private val actions = TodoActions(context, store)

    /** The `role: tool` content of the golden case complete_task_after_list (ticket 15). */
    private val goldenTasksResult: String by lazy {
        val contract = JSONObject(File(System.getProperty("promptContract")!!).readText())
        val cases = contract.getJSONArray("cases")
        val case = (0 until cases.length()).map { cases.getJSONObject(it) }.single { it.getString("id") == "complete_task_after_list" }
        val messages = case.getJSONArray("messages")
        (0 until messages.length()).map { messages.getJSONObject(it) }.single { it.getString("role") == "tool" }.getString("content")
    }

    private fun assertOpensTaskScreen(pi: PendingIntent) {
        assertThat(shadowOf(pi).isActivity).isTrue()
        assertThat(shadowOf(pi).savedIntent.component?.className).isEqualTo("com.example.todoapp.MainActivity")
    }

    @Test
    fun listTasksMatchesTheGoldenToolResultByteForByte() {
        actions.completeTask("b83d4c21")
        actions.deleteTask("07fa62e8")

        assertThat(actions.listTasks()).isEqualTo(goldenTasksResult)
    }

    @Test
    fun completedTaskIsLeftOutOfListTasks() {
        val pi = actions.completeTask("5c2e9b70")

        assertThat(actions.listTasks()).doesNotContain("5c2e9b70")
        assertThat(actions.listTasks()).contains("e41a07d3")
        assertOpensTaskScreen(pi)
    }

    @Test
    fun listTasksEscapesLikePythonJsonDumpsWithoutAsciiEscaping() {
        store.reset()
        listOf("5c2e9b70", "e41a07d3", "9d6f3a15", "b83d4c21", "07fa62e8").forEach(store::delete)
        val task = store.add("Say \"hi\" at Café\\Bar\n</b>", null)

        // json.dumps([{"task_id": id, "title": 'Say "hi" at Café\\Bar\n</b>', "due_date": None}], ensure_ascii=False)
        assertThat(actions.listTasks())
            .isEqualTo("[{\"task_id\": \"${task.id}\", \"title\": \"Say \\\"hi\\\" at Café\\\\Bar\\n</b>\", \"due_date\": null}]")
    }

    @Test
    fun createTaskAddsAnOpenTaskWithAShortIdAndOpensTheTaskScreen() {
        val pi = actions.createTask("Water the plants", "2026-12-10")

        val created = store.all().last()
        assertThat(created.id).matches("[0-9a-f]{8}")
        assertThat(created).isEqualTo(Task(created.id, "Water the plants", "2026-12-10"))
        assertThat(actions.listTasks())
            .endsWith(", {\"task_id\": \"${created.id}\", \"title\": \"Water the plants\", \"due_date\": \"2026-12-10\"}]")
        assertOpensTaskScreen(pi)
    }

    @Test
    fun createTaskWithoutDueDate() {
        actions.createTask("Fix the bike", null)

        assertThat(store.all().last().dueDate).isNull()
    }

    @Test
    fun updateTaskChangesOnlyThePassedFields() {
        actions.updateTask("e41a07d3", title = null, dueDate = "2026-12-04")
        val pi = actions.updateTask("9d6f3a15", title = "Call the electrician", dueDate = null)

        assertThat(store.all().take(3))
            .containsExactly(
                Task("5c2e9b70", "Buy milk", "2026-12-01"),
                Task("e41a07d3", "Pay rent", "2026-12-04"),
                Task("9d6f3a15", "Call the electrician", null),
            ).inOrder()
        assertOpensTaskScreen(pi)
    }

    @Test
    fun deleteTaskRemovesIt() {
        val pi = actions.deleteTask("9d6f3a15")

        assertThat(store.all().map { it.id }).doesNotContain("9d6f3a15")
        assertOpensTaskScreen(pi)
    }

    @Test
    fun unknownTaskIdIsAnElementNotFoundErrorAndChangesNothing() {
        val before = store.all()

        assertThrows(AppFunctionElementNotFoundException::class.java) { actions.updateTask("deadbeef", "x", null) }
        assertThrows(AppFunctionElementNotFoundException::class.java) { actions.completeTask("deadbeef") }
        assertThrows(AppFunctionElementNotFoundException::class.java) { actions.deleteTask("deadbeef") }

        assertThat(store.all()).isEqualTo(before)
    }
}
