package com.example.calendarapp

import com.google.common.truth.Truth.assertThat
import org.json.JSONObject
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * The AppFunctions XML that the compiler generates (and the platform indexes) must expose the 4
 * CalendarApp tools of contract/prompt_contract.json with the same names, argument names, types,
 * required flags and descriptions.
 */
@RunWith(RobolectricTestRunner::class)
class FunctionSchemaGoldenTest {
    private data class Param(val name: String, val type: Int, val required: Boolean, val description: String)

    private data class Function(val name: String, val description: String, val params: List<Param>)

    private val goldenCalendarTools: List<Function> by lazy {
        val contract = JSONObject(File(System.getProperty("promptContract")!!).readText())
        val tools = contract.getJSONArray("tools")
        (0 until tools.length())
            .map { tools.getJSONObject(it).getJSONObject("function") }
            .filter { it.getString("name") in CALENDAR_FUNCTIONS }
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

    private val generated: Element by lazy {
        val stream = javaClass.classLoader!!.getResourceAsStream("assets/calendar_app_function_service.xml")
        checkNotNull(stream) { "generated AppFunctions XML not on the test classpath" }
        DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(stream).documentElement
    }

    private val exposed: List<Function> by lazy {
        generated.children("appfunction").map { fn ->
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
    fun goldenFileHasTheFourCalendarTools() {
        assertThat(goldenCalendarTools.map { it.name }).containsExactlyElementsIn(CALENDAR_FUNCTIONS)
    }

    @Test
    fun exposedFunctionsMatchGoldenCalendarTools() {
        assertThat(exposed).containsExactlyElementsIn(goldenCalendarTools)
    }

    @Test
    fun functionIdsUseTheCalendarFunctionsClass() {
        val ids = generated.children("appfunction").map { it.child("id").textContent }
        assertThat(ids).containsExactlyElementsIn(CALENDAR_FUNCTIONS.map { "$SERVICE_CLASS#$it" })
    }

    private fun Element.children(tag: String): List<Element> =
        (0 until childNodes.length).map { childNodes.item(it) }.filterIsInstance<Element>().filter { it.tagName == tag }

    private fun Element.child(tag: String): Element = children(tag).single()

    private companion object {
        /** Matches DemoMetadata.CALENDAR_FUNCTIONS in the agent tests. */
        const val SERVICE_CLASS = "com.example.calendarapp.appfunctions.CalendarFunctions"

        val CALENDAR_FUNCTIONS =
            listOf("create_calendar_event", "list_calendar_events", "update_calendar_event", "delete_calendar_event")

        /** AppFunctionDataTypeMetadata.TYPE_STRING = 8 (the golden tools only use strings). */
        val JSON_TYPE_TO_APPFUNCTION_TYPE = mapOf("string" to 8)
    }
}
