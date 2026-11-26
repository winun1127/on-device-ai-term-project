package com.example.appfunctions.agent.data.litertlm

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** One turn of a conversation kept by [LiteRtLmProvider], in the order the model sees them. */
sealed class ChatTurn {
    data class User(val text: String) : ChatTurn()

    /** The model's output for one turn (tool calls included), without the think block. */
    data class Assistant(val content: String) : ChatTurn()

    data class ToolResult(val result: String) : ChatTurn()
}

data class ParsedToolCall(val name: String, val arguments: JsonObject)

/**
 * @property content The output without the think block and end token, as kept in the history.
 * @property text The output with the tool calls removed, for the user.
 */
data class ParsedOutput(val content: String, val text: String, val toolCalls: List<ParsedToolCall>)

/**
 * Renders the Qwen3 chat prompt (thinking off) and parses the model's `<tool_call>` output.
 *
 * Follows the Qwen3 chat template in the official litert-community `.litertlm` files. Temporary
 * format for the end-to-end path: ticket 04 replaces it with the prompt contract golden.
 */
object Qwen3PromptFormat {
    private const val IM_START = "<|im_start|>"
    private const val IM_END = "<|im_end|>"
    private val TOOL_CALL = Regex("<tool_call>\\s*(.*?)\\s*</tool_call>", RegexOption.DOT_MATCHES_ALL)
    private val THINK = Regex("<think>.*?</think>", RegexOption.DOT_MATCHES_ALL)

    fun render(
        system: String,
        tools: List<JsonObject>,
        turns: List<ChatTurn>,
    ): String =
        buildString {
            append(IM_START).append("system\n").append(system)
            if (tools.isNotEmpty()) {
                append("\n\n# Tools\n\nYou may call one or more functions to assist with the user query.\n\n")
                append("You are provided with function signatures within <tools></tools> XML tags:\n<tools>")
                for (tool in tools) {
                    val wrapped = JsonObject(mapOf("type" to JsonPrimitive("function"), "function" to tool))
                    append('\n').append(wrapped.toString())
                }
                append("\n</tools>\n\nFor each function call, return a json object with function name and arguments ")
                append("within <tool_call></tool_call> XML tags:\n<tool_call>\n")
                append("{\"name\": <function-name>, \"arguments\": <args-json-object>}\n</tool_call>")
            }
            append(IM_END).append('\n')
            turns.forEachIndexed { i, turn ->
                when (turn) {
                    is ChatTurn.User -> append(IM_START).append("user\n").append(turn.text).append(IM_END).append('\n')
                    is ChatTurn.Assistant ->
                        append(IM_START).append("assistant\n").append(turn.content).append(IM_END).append('\n')
                    is ChatTurn.ToolResult -> {
                        if (turns.getOrNull(i - 1) !is ChatTurn.ToolResult) append(IM_START).append("user")
                        append("\n<tool_response>\n").append(turn.result).append("\n</tool_response>")
                        if (turns.getOrNull(i + 1) !is ChatTurn.ToolResult) append(IM_END).append('\n')
                    }
                }
            }
            append(IM_START).append("assistant\n<think>\n\n</think>\n\n")
        }

    fun parse(output: String): ParsedOutput {
        val content = output.replace(THINK, "").replace(IM_END, "").trim()
        val toolCalls = mutableListOf<ParsedToolCall>()
        val text =
            TOOL_CALL.replace(content) { match ->
                val call = parseToolCall(match.groupValues[1])
                if (call == null) {
                    match.value
                } else {
                    toolCalls += call
                    ""
                }
            }.trim()
        return ParsedOutput(content, text, toolCalls)
    }

    private fun parseToolCall(json: String): ParsedToolCall? =
        try {
            val obj = Json.parseToJsonElement(json).jsonObject
            ParsedToolCall(
                name = obj.getValue("name").jsonPrimitive.content,
                arguments = obj["arguments"]?.jsonObject ?: JsonObject(emptyMap()),
            )
        } catch (e: Exception) {
            null
        }
}
