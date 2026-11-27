package com.example.appfunctions.agent.data.litertlm

import androidx.appfunctions.metadata.AppFunctionArrayTypeMetadata
import androidx.appfunctions.metadata.AppFunctionBooleanTypeMetadata
import androidx.appfunctions.metadata.AppFunctionDataTypeMetadata
import androidx.appfunctions.metadata.AppFunctionDoubleTypeMetadata
import androidx.appfunctions.metadata.AppFunctionFloatTypeMetadata
import androidx.appfunctions.metadata.AppFunctionIntTypeMetadata
import androidx.appfunctions.metadata.AppFunctionLongTypeMetadata
import androidx.appfunctions.metadata.AppFunctionMetadata
import androidx.appfunctions.metadata.AppFunctionObjectTypeMetadata
import androidx.appfunctions.metadata.AppFunctionReferenceTypeMetadata
import androidx.appfunctions.metadata.AppFunctionStringTypeMetadata
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject

/**
 * The demo functions of the prompt contract (`contract/prompt_contract.json`, packaged as a Java
 * resource) and how they map to installed AppFunctions.
 *
 * The prompt always lists the contract's tool definitions, in their order, as training saw them.
 * A contract function maps to the installed AppFunction whose ID ends in `#<name>`, in the package
 * given in [PACKAGES].
 */
object PromptContract {
    private const val RESOURCE = "/prompt_contract.json"

    /** The package that provides each contract function. */
    val PACKAGES =
        listOf("create_calendar_event", "list_calendar_events", "update_calendar_event", "delete_calendar_event")
            .associateWith { "com.example.calendarapp" } +
            listOf("create_task", "list_tasks", "update_task", "complete_task", "delete_task")
                .associateWith { "com.example.todoapp" } +
            listOf("searchContacts", "sendMessage", "makeCall").associateWith { "com.example.chatapp" }

    /** The tool definitions `{"type": "function", "function": {...}}`, in the contract's order. */
    val tools: List<JsonObject> by lazy {
        val text =
            checkNotNull(PromptContract::class.java.getResourceAsStream(RESOURCE)) { "$RESOURCE not packaged" }
                .bufferedReader(Charsets.UTF_8)
                .use { it.readText() }
        Json.parseToJsonElement(text).jsonObject.getValue("tools").jsonArray.map { it.jsonObject }
    }

    val names: List<String> by lazy { tools.map(::nameOf) }

    fun nameOf(tool: JsonObject): String = tool.getValue("function").jsonObject.getValue("name").jsonPrimitive.content

    /** For each contract name, the installed AppFunction that implements it; missing names are absent. */
    fun matchFunctions(installed: List<AppFunctionMetadata>): Map<String, AppFunctionMetadata> =
        names.mapNotNull { name ->
            installed
                .firstOrNull { it.id.substringAfterLast('#') == name && it.packageName == PACKAGES[name] }
                ?.let { name to it }
        }.toMap()

    /**
     * A function result as a tool turn's content: the JSON of the return value as Python's
     * `json.dumps` writes it. The agent passes JSON (pretty-printed) for objects and lists, and the
     * raw text for strings, which becomes a JSON string.
     */
    fun toolResultContent(result: String): String {
        val json: JsonElement =
            try {
                Json.parseToJsonElement(result)
            } catch (e: Exception) {
                JsonPrimitive(result)
            }
        return Qwen3PromptFormat.toPythonJson(json)
    }

    /**
     * [metadata] as a contract tool definition named [name]: JSON Schema types, each property's
     * `type` (then `enum` or `items`) before its `description`, `required` only if not empty.
     */
    fun toTool(
        metadata: AppFunctionMetadata,
        name: String,
    ): JsonObject =
        buildJsonObject {
            put("type", "function")
            putJsonObject("function") {
                put("name", name)
                put("description", metadata.description)
                putJsonObject("parameters") {
                    put("type", "object")
                    putJsonObject("properties") {
                        for (p in metadata.parameters) {
                            put(
                                p.name,
                                JsonObject(schemaOf(p.dataType) + ("description" to JsonPrimitive(p.description))),
                            )
                        }
                    }
                    val required = metadata.parameters.filter { it.isRequired }.map { it.name }
                    if (required.isNotEmpty()) putJsonArray("required") { required.forEach { add(JsonPrimitive(it)) } }
                }
            }
        }

    private fun schemaOf(type: AppFunctionDataTypeMetadata): JsonObject =
        buildJsonObject {
            when (type) {
                is AppFunctionStringTypeMetadata -> {
                    put("type", "string")
                    type.enumValues?.takeIf { it.isNotEmpty() }?.let { values ->
                        putJsonArray("enum") { values.forEach { add(JsonPrimitive(it)) } }
                    }
                }
                is AppFunctionIntTypeMetadata, is AppFunctionLongTypeMetadata -> put("type", "integer")
                is AppFunctionDoubleTypeMetadata, is AppFunctionFloatTypeMetadata -> put("type", "number")
                is AppFunctionBooleanTypeMetadata -> put("type", "boolean")
                is AppFunctionArrayTypeMetadata -> {
                    put("type", "array")
                    put("items", schemaOf(type.itemType))
                }
                // The contract writes URIs as plain strings.
                is AppFunctionObjectTypeMetadata ->
                    require(type.qualifiedName == URI) { "unsupported object type ${type.qualifiedName}" }
                        .also { put("type", "string") }
                is AppFunctionReferenceTypeMetadata ->
                    require(type.referenceDataType == URI) { "unsupported reference ${type.referenceDataType}" }
                        .also { put("type", "string") }
                else -> throw IllegalArgumentException("unsupported type $type")
            }
        }

    private const val URI = "android.net.Uri"
}
