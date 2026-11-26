package com.example.demoapp

import com.google.common.truth.Truth.assertThat
import org.json.JSONObject
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * The AppFunctions XML that the compiler generates (and the platform indexes) must expose the 7
 * Mobile Actions tools of contract/prompt_contract.json with the same names, argument names,
 * types, required flags and descriptions.
 */
@RunWith(RobolectricTestRunner::class)
class FunctionSchemaGoldenTest {
    private data class Param(val name: String, val type: Int, val required: Boolean, val description: String)

    private data class Function(val name: String, val description: String, val params: List<Param>)

    private val goldenMobileActions: List<Function> by lazy {
        val contract = JSONObject(File(System.getProperty("promptContract")!!).readText())
        val tools = contract.getJSONArray("tools")
        (0 until tools.length())
            .map { tools.getJSONObject(it).getJSONObject("function") }
            .filter { it.getString("name") in MOBILE_ACTIONS }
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

    private val exposed: List<Function> by lazy {
        val stream = javaClass.classLoader!!.getResourceAsStream("assets/demo_app_function_service.xml")
        checkNotNull(stream) { "generated AppFunctions XML not on the test classpath" }
        val doc = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(stream)
        doc.documentElement.children("appfunction").map { fn ->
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
    fun goldenFileHasTheSevenMobileActionsTools() {
        assertThat(goldenMobileActions.map { it.name }).containsExactlyElementsIn(MOBILE_ACTIONS)
    }

    @Test
    fun exposedFunctionsMatchGoldenMobileActionsTools() {
        assertThat(exposed).containsExactlyElementsIn(goldenMobileActions)
    }

    @Test
    fun functionIdsUseTheDemoServiceClass() {
        val stream = javaClass.classLoader!!.getResourceAsStream("assets/demo_app_function_service.xml")!!
        val doc = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(stream)
        val ids = doc.documentElement.children("appfunction").map { it.child("id").textContent }
        assertThat(ids).containsExactlyElementsIn(MOBILE_ACTIONS.map { "$SERVICE_CLASS#$it" })
    }

    private fun Element.children(tag: String): List<Element> =
        (0 until childNodes.length).map { childNodes.item(it) }.filterIsInstance<Element>().filter { it.tagName == tag }

    private fun Element.child(tag: String): Element = children(tag).single()

    private companion object {
        const val SERVICE_CLASS = "com.example.demoapp.appfunctions.MobileActionsFunctions"

        val MOBILE_ACTIONS =
            listOf(
                "create_calendar_event",
                "send_email",
                "create_contact",
                "show_map",
                "turn_on_flashlight",
                "turn_off_flashlight",
                "open_wifi_settings",
            )

        /** AppFunctionDataTypeMetadata.TYPE_STRING = 8 (the golden tools only use strings). */
        val JSON_TYPE_TO_APPFUNCTION_TYPE = mapOf("string" to 8)
    }
}
