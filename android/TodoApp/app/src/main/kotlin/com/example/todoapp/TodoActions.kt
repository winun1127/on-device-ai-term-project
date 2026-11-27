package com.example.todoapp

import android.app.PendingIntent
import android.content.Context
import android.content.Intent

/** Behaviour behind the 5 TodoApp AppFunctions (see appfunctions/TodoFunctions). */
class TodoActions(private val context: Context, private val store: TaskStore) {
    fun createTask(title: String, dueDate: String?): PendingIntent {
        store.add(title, dueDate)
        return taskScreen()
    }

    /**
     * The open tasks as the golden tool result string: Python `json.dumps(list, ensure_ascii=False)`
     * of `[{task_id, title, due_date}]`, with `"due_date": null` for a task without a due date.
     */
    fun listTasks(): String =
        store.all().filter { !it.completed }.joinToString(", ", "[", "]") {
            "{\"task_id\": ${quote(it.id)}, \"title\": ${quote(it.title)}, \"due_date\": ${it.dueDate?.let(::quote) ?: "null"}}"
        }

    fun updateTask(taskId: String, title: String?, dueDate: String?): PendingIntent {
        store.update(taskId, title, dueDate)
        return taskScreen()
    }

    fun completeTask(taskId: String): PendingIntent {
        store.complete(taskId)
        return taskScreen()
    }

    fun deleteTask(taskId: String): PendingIntent {
        store.delete(taskId)
        return taskScreen()
    }

    private fun taskScreen(): PendingIntent =
        PendingIntent.getActivity(
            context,
            0,
            Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

    private companion object {
        /** A JSON string literal as Python's json.dumps(ensure_ascii=False) writes it. */
        fun quote(s: String): String =
            buildString {
                append('"')
                for (c in s) {
                    when (c) {
                        '"' -> append("\\\"")
                        '\\' -> append("\\\\")
                        '\n' -> append("\\n")
                        '\r' -> append("\\r")
                        '\t' -> append("\\t")
                        '\b' -> append("\\b")
                        '\u000c' -> append("\\f")
                        else -> if (c < ' ') append("\\u%04x".format(c.code)) else append(c)
                    }
                }
                append('"')
            }
    }
}
