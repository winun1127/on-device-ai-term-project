@file:Suppress("FunctionName", "LocalVariableName", "ktlint")

package com.example.todoapp.appfunctions

import android.app.PendingIntent
import androidx.appfunctions.AppFunctionDeclaration
import androidx.appfunctions.AppFunctionService
import androidx.appfunctions.AppFunctionServiceEntryPoint
import com.example.todoapp.TaskStore
import com.example.todoapp.TodoActions

/**
 * The 5 TodoApp functions (ADR-0004). Function names, parameter names, KDoc descriptions and
 * required/optional parameters mirror the golden tools in contract/prompt_contract.json exactly
 * (checked by FunctionSchemaGoldenTest), hence the snake_case names. An unknown task_id fails with
 * AppFunctionElementNotFoundException.
 *
 * The compiler generates the concrete `TodoAppFunctionService` registered in the manifest.
 */
@AppFunctionServiceEntryPoint(
    serviceName = "TodoAppFunctionService",
    appFunctionXmlFileName = "todo_app_function_service",
)
abstract class TodoFunctions : AppFunctionService() {
    private val actions by lazy { TodoActions(this, TaskStore(this)) }

    /**
     * Creates a to-do task: something to get done, with an optional due date but no time of day. For an appointment at a set time use "create_calendar_event".
     *
     * @param title The title of the task.
     * @param due_date The date the task is due, in the format YYYY-MM-DD.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun create_task(
        title: String,
        due_date: String? = null,
    ): PendingIntent = actions.createTask(title, due_date)

    /**
     * Lists the to-do tasks that are not completed yet.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun list_tasks(): String = actions.listTasks()

    /**
     * Changes the title or the due date of a to-do task. Pass only the fields to change.
     * Required workflow: Call "list_tasks" first to obtain the task_id.
     *
     * @param task_id The 8-character ID of the task, obtained from list_tasks.
     * @param title The new title of the task.
     * @param due_date The new due date of the task, in the format YYYY-MM-DD.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun update_task(
        task_id: String,
        title: String? = null,
        due_date: String? = null,
    ): PendingIntent = actions.updateTask(task_id, title, due_date)

    /**
     * Marks a to-do task as done.
     * Required workflow: Call "list_tasks" first to obtain the task_id.
     *
     * @param task_id The 8-character ID of the task, obtained from list_tasks.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun complete_task(task_id: String): PendingIntent = actions.completeTask(task_id)

    /**
     * Deletes a to-do task.
     * Required workflow: Call "list_tasks" first to obtain the task_id.
     *
     * @param task_id The 8-character ID of the task, obtained from list_tasks.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun delete_task(task_id: String): PendingIntent = actions.deleteTask(task_id)
}
