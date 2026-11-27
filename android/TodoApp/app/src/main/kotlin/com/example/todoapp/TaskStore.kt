package com.example.todoapp

import android.content.Context
import androidx.appfunctions.AppFunctionElementNotFoundException
import org.json.JSONArray
import org.json.JSONObject
import java.security.SecureRandom

/** A to-do task (GLOSSARY: 할 일). [id] is 8 lowercase hex characters; [dueDate] is YYYY-MM-DD. */
data class Task(val id: String, val title: String, val dueDate: String?, val completed: Boolean = false)

/**
 * App-private task list (one JSON array in SharedPreferences), oldest first. Starts with
 * [SAMPLE_TASKS]; [reset] goes back to them. Unknown IDs throw [AppFunctionElementNotFoundException].
 */
class TaskStore(context: Context) {
    private val prefs = context.getSharedPreferences("tasks", Context.MODE_PRIVATE)

    @Synchronized
    fun all(): List<Task> {
        val array = JSONArray(prefs.getString(KEY, null) ?: return SAMPLE_TASKS)
        return (0 until array.length()).map { array.getJSONObject(it).toTask() }
    }

    @Synchronized
    fun add(title: String, dueDate: String?): Task {
        val tasks = all()
        val task = Task(newId(tasks), title, dueDate)
        save(tasks + task)
        return task
    }

    @Synchronized
    fun update(id: String, title: String?, dueDate: String?) =
        change(id) { it.copy(title = title ?: it.title, dueDate = dueDate ?: it.dueDate) }

    @Synchronized
    fun complete(id: String) = change(id) { it.copy(completed = true) }

    @Synchronized
    fun delete(id: String) {
        val tasks = all()
        save(tasks - find(tasks, id))
    }

    @Synchronized
    fun reset() {
        prefs.edit().remove(KEY).commit()
    }

    private fun change(id: String, transform: (Task) -> Task) {
        val tasks = all()
        val task = find(tasks, id)
        save(tasks.map { if (it === task) transform(it) else it })
    }

    private fun find(tasks: List<Task>, id: String): Task =
        tasks.firstOrNull { it.id == id } ?: throw AppFunctionElementNotFoundException("No task with task_id \"$id\".")

    private fun newId(tasks: List<Task>): String {
        while (true) {
            val id = "%08x".format(random.nextInt())
            if (tasks.none { it.id == id }) return id
        }
    }

    private fun save(tasks: List<Task>) {
        val array = JSONArray()
        tasks.forEach { array.put(it.toJson()) }
        prefs.edit().putString(KEY, array.toString()).commit()
    }

    private fun Task.toJson(): JSONObject =
        JSONObject().put("id", id).put("title", title).put("due_date", dueDate ?: JSONObject.NULL).put("completed", completed)

    private fun JSONObject.toTask() =
        Task(getString("id"), getString("title"), if (isNull("due_date")) null else getString("due_date"), getBoolean("completed"))

    companion object {
        /** The fixed sample tasks of a first run. The first three are the golden list_tasks result (ticket 15). */
        val SAMPLE_TASKS =
            listOf(
                Task("5c2e9b70", "Buy milk", "2026-12-01"),
                Task("e41a07d3", "Pay rent", "2026-12-03"),
                Task("9d6f3a15", "Call the plumber", null),
                Task("b83d4c21", "Return the library books", "2026-12-05"),
                Task("07fa62e8", "Renew passport", null),
            )

        private const val KEY = "tasks"
        private val random = SecureRandom()
    }
}
