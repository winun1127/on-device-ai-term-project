package com.example.appfunctions.agent.data.litertlm

import androidx.appfunctions.metadata.AppFunctionArrayTypeMetadata
import androidx.appfunctions.metadata.AppFunctionComponentsMetadata
import androidx.appfunctions.metadata.AppFunctionDataTypeMetadata
import androidx.appfunctions.metadata.AppFunctionMetadata
import androidx.appfunctions.metadata.AppFunctionObjectTypeMetadata
import androidx.appfunctions.metadata.AppFunctionParameterMetadata
import androidx.appfunctions.metadata.AppFunctionResponseMetadata
import androidx.appfunctions.metadata.AppFunctionStringTypeMetadata
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Test

/** The 12 demo functions as their apps declare them, built by hand for the tests. */
object DemoMetadata {
    const val CHATAPP = "com.example.chatapp"
    const val CHATAPP_SERVICE = "com.example.chatapp.appfunctions.BaseChatAppFunctionService"
    const val CALENDAR = "com.example.calendarapp"
    const val CALENDAR_FUNCTIONS = "com.example.calendarapp.appfunctions.CalendarFunctions"
    const val TODO = "com.example.todoapp"
    const val TODO_FUNCTIONS = "com.example.todoapp.appfunctions.TodoFunctions"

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

    private fun calendar(
        name: String,
        description: String,
        vararg parameters: AppFunctionParameterMetadata,
    ) = function(CALENDAR, "$CALENDAR_FUNCTIONS#$name", description, *parameters)

    private fun todo(
        name: String,
        description: String,
        vararg parameters: AppFunctionParameterMetadata,
    ) = function(TODO, "$TODO_FUNCTIONS#$name", description, *parameters)

    private fun chatApp(
        name: String,
        description: String,
        vararg parameters: AppFunctionParameterMetadata,
    ) = function(CHATAPP, "$CHATAPP_SERVICE#$name", description, *parameters)

    private const val ENDPOINT = "The unique identifier for the recipient or group obtained from searchContacts."
    private const val EVENT_ID = "The 8-character ID of the event, obtained from list_calendar_events."
    private const val TASK_ID = "The 8-character ID of the task, obtained from list_tasks."
    private const val EVENT_FLOW = "\nRequired workflow: Call \"list_calendar_events\" first to obtain the event_id."
    private const val TASK_FLOW = "\nRequired workflow: Call \"list_tasks\" first to obtain the task_id."

    val all: List<AppFunctionMetadata> =
        listOf(
            calendar(
                "create_calendar_event",
                "Creates a new calendar event.",
                param("title", "The title of the event."),
                param("datetime", "The date and time of the event in the format YYYY-MM-DDTHH:MM:SS."),
            ),
            calendar(
                "list_calendar_events",
                "Lists the calendar events on a given day. A calendar event is an appointment at a set time; " +
                    "for to-do items use \"list_tasks\".",
                param("date", "The day to list events for, in the format YYYY-MM-DD."),
            ),
            calendar(
                "update_calendar_event",
                "Changes the title or the date and time of a calendar event. Pass only the fields to change.$EVENT_FLOW",
                param("event_id", EVENT_ID),
                param("title", "The new title of the event.", isRequired = false),
                param("datetime", "The new date and time of the event in the format YYYY-MM-DDTHH:MM:SS.", isRequired = false),
            ),
            calendar("delete_calendar_event", "Deletes a calendar event.$EVENT_FLOW", param("event_id", EVENT_ID)),
            todo(
                "create_task",
                "Creates a to-do task: something to get done, with an optional due date but no time of day. " +
                    "For an appointment at a set time use \"create_calendar_event\".",
                param("title", "The title of the task."),
                param("due_date", "The date the task is due, in the format YYYY-MM-DD.", isRequired = false),
            ),
            todo("list_tasks", "Lists the to-do tasks that are not completed yet."),
            todo(
                "update_task",
                "Changes the title or the due date of a to-do task. Pass only the fields to change.$TASK_FLOW",
                param("task_id", TASK_ID),
                param("title", "The new title of the task.", isRequired = false),
                param("due_date", "The new due date of the task, in the format YYYY-MM-DD.", isRequired = false),
            ),
            todo("complete_task", "Marks a to-do task as done.$TASK_FLOW", param("task_id", TASK_ID)),
            todo("delete_task", "Deletes a to-do task.$TASK_FLOW", param("task_id", TASK_ID)),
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
        val impostor = DemoMetadata.function("com.other.app", "com.other.app.Service#list_tasks", "Other app")

        val matched = PromptContract.matchFunctions(listOf(impostor) + DemoMetadata.all)

        assertEquals(PromptContract.names, matched.keys.toList())
        assertEquals("${DemoMetadata.TODO_FUNCTIONS}#list_tasks", matched.getValue("list_tasks").id)
        assertEquals(DemoMetadata.CALENDAR, matched.getValue("list_calendar_events").packageName)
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

    @Test
    fun toolResultContent_goldenListResults_staySameByteForByte() {
        // CalendarApp and TodoApp return the golden tool result text as their String result.
        val results =
            Golden.cases.flatMap { it.getValue("messages").jsonArray }.map { it.jsonObject }
                .filter { it.getValue("role").jsonPrimitive.content == "tool" }
                .map { it.getValue("content").jsonPrimitive.content }
                .filter { "\"event_id\"" in it || "\"task_id\"" in it }
                .distinct()

        assertEquals(2, results.size)
        for (result in results) assertEquals(result, PromptContract.toolResultContent(result))
    }
}
