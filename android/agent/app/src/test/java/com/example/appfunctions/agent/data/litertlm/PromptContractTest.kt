package com.example.appfunctions.agent.data.litertlm

import androidx.appfunctions.metadata.AppFunctionArrayTypeMetadata
import androidx.appfunctions.metadata.AppFunctionComponentsMetadata
import androidx.appfunctions.metadata.AppFunctionDataTypeMetadata
import androidx.appfunctions.metadata.AppFunctionMetadata
import androidx.appfunctions.metadata.AppFunctionObjectTypeMetadata
import androidx.appfunctions.metadata.AppFunctionParameterMetadata
import androidx.appfunctions.metadata.AppFunctionResponseMetadata
import androidx.appfunctions.metadata.AppFunctionStringTypeMetadata
import org.junit.Assert.assertEquals
import org.junit.Test

/** The 10 demo functions as their apps declare them, built by hand for the tests. */
object DemoMetadata {
    const val CHATAPP = "com.example.chatapp"
    const val CHATAPP_SERVICE = "com.example.chatapp.appfunctions.BaseChatAppFunctionService"
    const val DEMO = "com.example.demoapp"

    private val string = AppFunctionStringTypeMetadata(isNullable = false)

    private fun param(
        name: String,
        description: String,
        isRequired: Boolean = true,
        type: AppFunctionDataTypeMetadata = string,
    ) = AppFunctionParameterMetadata(name = name, isRequired = isRequired, dataType = type, description = description)

    fun function(
        packageName: String,
        id: String,
        description: String,
        vararg parameters: AppFunctionParameterMetadata,
    ) = AppFunctionMetadata(
        id = id,
        packageName = packageName,
        isEnabled = true,
        schema = null,
        parameters = parameters.toList(),
        response = AppFunctionResponseMetadata(valueType = string, description = ""),
        components = AppFunctionComponentsMetadata(emptyMap()),
        description = description,
    )

    private fun demo(
        name: String,
        description: String,
        vararg parameters: AppFunctionParameterMetadata,
    ) = function(DEMO, "com.example.demoapp.appfunctions.MobileActionsFunctions#$name", description, *parameters)

    private fun chatApp(
        name: String,
        description: String,
        vararg parameters: AppFunctionParameterMetadata,
    ) = function(CHATAPP, "$CHATAPP_SERVICE#$name", description, *parameters)

    private const val ENDPOINT = "The unique identifier for the recipient or group obtained from searchContacts."

    val all: List<AppFunctionMetadata> =
        listOf(
            demo(
                "create_calendar_event",
                "Creates a new calendar event.",
                param("title", "The title of the event."),
                param("datetime", "The date and time of the event in the format YYYY-MM-DDTHH:MM:SS."),
            ),
            demo(
                "send_email",
                "Sends an email.",
                param("to", "The email address of the recipient."),
                param("subject", "The subject of the email."),
                param("body", "The body of the email.", isRequired = false),
            ),
            demo(
                "create_contact",
                "Creates a contact in the phone's contact list.",
                param("first_name", "The first name of the contact."),
                param("last_name", "The last name of the contact."),
                param("phone_number", "The phone number of the contact.", isRequired = false),
                param("email", "The email address of the contact.", isRequired = false),
            ),
            demo(
                "show_map",
                "Shows a location on the map.",
                param("query", "The location to search for. May be the name of a place, a business, or an address."),
            ),
            demo("turn_on_flashlight", "Turns the flashlight on."),
            demo("turn_off_flashlight", "Turns the flashlight off."),
            demo("open_wifi_settings", "Opens the Wi-Fi settings."),
            chatApp(
                "searchContacts",
                "Search for message recipients or chat groups by name or email.\n" +
                    "Required workflow: Call this before \"send\" or \"makeCall\" to obtain a valid endpointValue (unique ID).",
                param(
                    "query",
                    "Search string for contact name, email, or group name. Throws [AppFunctionInvalidArgumentException] if empty.",
                ),
                param(
                    "contactType",
                    "Filter results by entity type. Accepts \"INDIVIDUAL\", \"GROUP\", or \"ANY\".",
                    type = AppFunctionStringTypeMetadata(isNullable = false, enumValues = setOf("INDIVIDUAL", "GROUP", "ANY")),
                ),
            ),
            chatApp(
                "sendMessage",
                "Send a text message with optional image attachments to an individual contact or group.\n" +
                    "Required workflow: Call \"searchContacts\" first to obtain a valid endpointValue.",
                param("endpointValue", ENDPOINT),
                param("messageBody", "The text content of the message to send. Cannot be empty or blank."),
                // As listed on the device: a list of android.net.Uri objects.
                param(
                    "imageUris",
                    "Optional list of image URIs to attach to the message.",
                    isRequired = false,
                    type =
                        AppFunctionArrayTypeMetadata(
                            itemType =
                                AppFunctionObjectTypeMetadata(
                                    properties = mapOf("uri" to string),
                                    required = listOf("uri"),
                                    qualifiedName = "android.net.Uri",
                                    isNullable = false,
                                ),
                            isNullable = true,
                        ),
                ),
            ),
            chatApp(
                "makeCall",
                "Initiate a voice call with an individual contact or group.\n" +
                    "Required workflow: Call \"searchContacts\" first to obtain a valid endpointValue.",
                param("endpointValue", ENDPOINT),
            ),
        )
}

class PromptContractTest {
    @Test
    fun tools_packagedResource_isTheGoldenFileToolList() {
        assertEquals(Golden.tools, PromptContract.tools)
    }

    @Test
    fun toTool_demoFunctionMetadata_matchesGoldenToolDefinitionsByteForByte() {
        val converted = DemoMetadata.all.map { PromptContract.toTool(it, it.id.substringAfterLast('#')) }

        assertEquals(
            Golden.tools.map(Qwen3PromptFormat::toPythonJson),
            converted.map(Qwen3PromptFormat::toPythonJson),
        )
    }

    @Test
    fun matchFunctions_installedApps_mapsContractNamesToAppFunctionsInTheirPackage() {
        val impostor = DemoMetadata.function("com.other.app", "com.other.app.Service#searchContacts", "Other app")
        val installed = listOf(impostor) + DemoMetadata.all.filter { it.packageName == DemoMetadata.CHATAPP }

        val matched = PromptContract.matchFunctions(installed)

        assertEquals(setOf("searchContacts", "sendMessage", "makeCall"), matched.keys)
        assertEquals("${DemoMetadata.CHATAPP_SERVICE}#searchContacts", matched.getValue("searchContacts").id)
        assertEquals(DemoMetadata.CHATAPP, matched.getValue("searchContacts").packageName)
    }

    @Test
    fun matchFunctions_allDemoFunctionsInstalled_mapsEveryContractNameInOrder() {
        val impostor = DemoMetadata.function("com.other.app", "com.other.app.Service#show_map", "Other app")

        val matched = PromptContract.matchFunctions(listOf(impostor) + DemoMetadata.all)

        assertEquals(PromptContract.names, matched.keys.toList())
        assertEquals("com.example.demoapp.appfunctions.MobileActionsFunctions#show_map", matched.getValue("show_map").id)
    }

    @Test
    fun toolResultContent_agentResults_becomeJsonAsPythonWritesIt() {
        // The agent pretty-prints object/list results and passes strings raw.
        val prettyList =
            "[\n  {\n    \"contactDisplayName\": \"Alice Kim\",\n    \"contactType\": \"INDIVIDUAL\",\n" +
                "    \"endpointValue\": \"alice_kim\",\n    \"endpointDisplayName\": \"Alice Kim\"\n  }\n]"

        assertEquals(
            "[{\"contactDisplayName\": \"Alice Kim\", \"contactType\": \"INDIVIDUAL\", " +
                "\"endpointValue\": \"alice_kim\", \"endpointDisplayName\": \"Alice Kim\"}]",
            PromptContract.toolResultContent(prettyList),
        )
        assertEquals("\"Message sent to: Alice Kim.\"", PromptContract.toolResultContent("Message sent to: Alice Kim."))
        assertEquals("\"Café \\\"Mogador\\\"\\n\"", PromptContract.toolResultContent("Café \"Mogador\"\n"))
    }
}
