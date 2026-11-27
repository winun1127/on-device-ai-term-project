package com.example.todoapp

import com.google.common.truth.Truth.assertThat
import org.json.JSONObject
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * The AppFunctions XML that the compiler generates (and the platform indexes) must expose the 5
 * TodoApp tools of contract/prompt_contract.json with the same names, argument names, types,
 * required flags and descriptions, under IDs `<TodoFunctions class>#<name>`.
 */
@RunWith(RobolectricTestRunner::class)
class FunctionSchemaGoldenTest {
    private data class Param(val name: String, val type: Int, val required: Boolean, val description: String)

    private data class Function(val name: String, val description: String, val params: List<Param>)

    private val goldenTodoTools: List<Function> by lazy {
        val contract = JSONObject(File(System.getProperty("promptContract")!!).readText())
        val tools = contract.getJSONArray("tools")
        (0 until tools.length())
            .map { tools.getJSONObject(it).getJSONObject("function") }
            .filter { it.getString("name") in TODO_FUNCTIONS }
            .map { fn ->
                val parameters = fn.getJSONObject("parameters")
                val properties = parameters.getJSONObject("properties")
                val required = parameters.optJSONArray("required")
                val requiredNames = (0 until (required?.length() ?: 0)).map { required!!.getString(it) }
                Function(
                    name = fn.getString("name"),
                    description = fn.getString("description"),
                    params =
                        properties.keys().asSequence().map { name ->
                            val p = properties.getJSONObject(name)
                            Param(name, JSON_TYPE_TO_APPFUNCTION_TYPE.getValue(p.getString("type")), name in requiredNames, p.getString("description"))
                        }.toList(),
                )
            }
    }

    private val appFunctions: List<Element> by lazy {
        val stream = javaClass.classLoader!!.getResourceAsStream("assets/todo_app_function_service.xml")
        checkNotNull(stream) { "generated AppFunctions XML not on the test classpath" }
        DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(stream).documentElement.children("appfunction")
    }

    private val exposed: List<Function> by lazy {
        appFunctions.map { fn ->
            Function(
                name = fn.child("id").textContent.substringAfter('#'),
                description = fn.child("description").textContent,
                params =
                    fn.children("parameters").map { p ->
                        Param(
                            name = p.child("name").textContent,
                            type = p.child("dataTypeMetadata").child("type").textContent.toInt(),
                            required = p.child("isRequired").textContent.toBoolean(),
                            description = p.child("description").textContent,
                        )
                    },
            )
        }
    }

    @Test
    fun goldenFileHasTheFiveTodoTools() {
        assertThat(goldenTodoTools.map { it.name }).containsExactlyElementsIn(TODO_FUNCTIONS)
    }

    @Test
    fun exposedFunctionsMatchGoldenTodoTools() {
        assertThat(exposed).containsExactlyElementsIn(goldenTodoTools)
    }

    @Test
    fun functionIdsUseTheTodoFunctionsClass() {
        assertThat(appFunctions.map { it.child("id").textContent }).containsExactlyElementsIn(TODO_FUNCTIONS.map { "$FUNCTIONS_CLASS#$it" })
    }

    private fun Element.children(tag: String): List<Element> =
        (0 until childNodes.length).map { childNodes.item(it) }.filterIsInstance<Element>().filter { it.tagName == tag }

    private fun Element.child(tag: String): Element = children(tag).single()

    private companion object {
        /** Same as DemoMetadata.TODO_FUNCTIONS in the agent's tests (ticket 15). */
        const val FUNCTIONS_CLASS = "com.example.todoapp.appfunctions.TodoFunctions"

        val TODO_FUNCTIONS = listOf("create_task", "list_tasks", "update_task", "complete_task", "delete_task")

        /** AppFunctionDataTypeMetadata.TYPE_STRING = 8 (the golden tools only use strings). */
        val JSON_TYPE_TO_APPFUNCTION_TYPE = mapOf("string" to 8)
    }
}
