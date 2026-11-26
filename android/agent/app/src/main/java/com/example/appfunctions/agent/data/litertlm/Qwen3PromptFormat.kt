package com.example.appfunctions.agent.data.litertlm

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonPrimitive
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.time.format.TextStyle
import java.util.Locale

/** One turn of a conversation kept by [LiteRtLmProvider], in the order the model sees them. */
sealed class ChatTurn {
    data class User(val text: String) : ChatTurn()

    /** A model turn: its text (without think block) and the tool calls it made. */
    data class Assistant(val content: String, val toolCalls: List<ParsedToolCall>) : ChatTurn()

    /** A function's result, already in the contract's form (see [PromptContract.toolResultContent]). */
    data class ToolResult(val content: String) : ChatTurn()
}

data class ParsedToolCall(val name: String, val arguments: JsonObject)

/**
 * @property content The output without the think block and the tool calls, for the user.
 * @property toolCalls The tool calls in order.
 */
data class ParsedOutput(val content: String, val toolCalls: List<ParsedToolCall>)

/** The model output is not a well-formed list of `<tool_call>` blocks, or names an unknown function. */
class ToolCallParseException(message: String) : Exception(message)

/**
 * The prompt contract's Qwen3 chat format (thinking off), byte for byte the same as
 * `compression/src/toolcall_slm/prompt_contract.py` and the golden `contract/prompt_contract.json`.
 */
object Qwen3PromptFormat {
    private const val IM_START = "<|im_start|>"
    const val END_OF_TURN = "<|im_end|>"
    private const val TOOLS_HEADER =
        "# Tools\n\nYou may call one or more functions to assist with the user query.\n\n" +
            "You are provided with function signatures within <tools></tools> XML tags:\n<tools>"
    private const val TOOLS_FOOTER =
        "\n</tools>\n\nFor each function call, return a json object with function name and arguments " +
            "within <tool_call></tool_call> XML tags:\n<tool_call>\n" +
            "{\"name\": <function-name>, \"arguments\": <args-json-object>}\n</tool_call>"

    /** Generation prompt with thinking switched off: an empty think block. */
    private const val GENERATION_PROMPT = "$IM_START" + "assistant\n<think>\n\n</think>\n\n"
    private val STAMP = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss")
    private val THINK_BLOCK = Regex("\\A\\s*<think>.*?</think>", RegexOption.DOT_MATCHES_ALL)
    private val TOOL_CALL_BLOCK = Regex("<tool_call>(.*?)</tool_call>", RegexOption.DOT_MATCHES_ALL)

    fun systemContent(now: LocalDateTime): String =
        "Current date and time given in YYYY-MM-DDTHH:MM:SS format: ${now.format(STAMP)}\n" +
            "Day of week is ${now.dayOfWeek.getDisplayName(TextStyle.FULL, Locale.ENGLISH)}"

    /** The full prompt up to and including the generation prompt for the model's next turn. */
    fun render(
        now: LocalDateTime,
        tools: List<JsonObject>,
        turns: List<ChatTurn>,
    ): String =
        buildString {
            append(IM_START).append("system\n").append(systemContent(now)).append("\n\n").append(TOOLS_HEADER)
            for (tool in tools) append('\n').append(toPythonJson(tool))
            append(TOOLS_FOOTER).append(END_OF_TURN).append('\n')
            turns.forEachIndexed { i, turn ->
                when (turn) {
                    is ChatTurn.User -> append(IM_START).append("user\n").append(turn.text).append(END_OF_TURN).append('\n')
                    // Earlier assistant turns have no think block, as in the Qwen3 template.
                    is ChatTurn.Assistant ->
                        append(IM_START).append("assistant\n").append(renderToolCalls(turn.toolCalls, turn.content))
                            .append(END_OF_TURN).append('\n')
                    is ChatTurn.ToolResult -> {
                        if (turns.getOrNull(i - 1) !is ChatTurn.ToolResult) append(IM_START).append("user")
                        append("\n<tool_response>\n").append(turn.content).append("\n</tool_response>")
                        if (turns.getOrNull(i + 1) !is ChatTurn.ToolResult) append(END_OF_TURN).append('\n')
                    }
                }
            }
            append(GENERATION_PROMPT)
        }

    /** An assistant turn's text (without the end-of-turn token): content then one block per call. */
    fun renderToolCalls(
        toolCalls: List<ParsedToolCall>,
        content: String = "",
    ): String =
        buildString {
            append(content)
            toolCalls.forEachIndexed { i, call ->
                if (i > 0 || content.isNotEmpty()) append('\n')
                append("<tool_call>\n{\"name\": \"").append(call.name).append("\", \"arguments\": ")
                append(toPythonJson(call.arguments)).append("}\n</tool_call>")
            }
        }

    /**
     * Parses a model output like `parse_tool_calls` in Python: a leading think block is dropped,
     * plain text has no calls.
     *
     * @throws ToolCallParseException for malformed blocks or names not in [knownNames].
     */
    fun parse(
        output: String,
        knownNames: Set<String>,
    ): ParsedOutput {
        val text = THINK_BLOCK.replaceFirst(output, "")
        val calls =
            TOOL_CALL_BLOCK.findAll(text).map { match ->
                val block = match.groupValues[1]
                val obj =
                    try {
                        Json.parseToJsonElement(block)
                    } catch (e: Exception) {
                        throw ToolCallParseException("invalid JSON in <tool_call>: ${e.message}")
                    }
                val name = ((obj as? JsonObject)?.get("name") as? JsonPrimitive)?.takeIf { it.isString }?.content
                val arguments = (obj as? JsonObject)?.get("arguments") as? JsonObject
                if (name == null || arguments == null) {
                    throw ToolCallParseException("<tool_call> must be {\"name\": str, \"arguments\": object}, got: ${block.trim()}")
                }
                if (name !in knownNames) throw ToolCallParseException("unknown function: $name")
                ParsedToolCall(name, arguments)
            }.toList()
        if (text.split("<tool_call>").size - 1 != calls.size || text.split("</tool_call>").size - 1 != calls.size) {
            throw ToolCallParseException("unbalanced <tool_call> tags")
        }
        return ParsedOutput(TOOL_CALL_BLOCK.replace(text, "").trim(), calls)
    }

    /** JSON as Python's `json.dumps(value, ensure_ascii=False)` writes it (the template's `tojson`). */
    fun toPythonJson(value: JsonElement): String = buildString { writePythonJson(value) }

    private fun StringBuilder.writePythonJson(value: JsonElement) {
        when (value) {
            is JsonObject -> {
                append('{')
                value.entries.forEachIndexed { i, (key, v) ->
                    if (i > 0) append(", ")
                    writeString(key)
                    append(": ")
                    writePythonJson(v)
                }
                append('}')
            }
            is JsonArray -> {
                append('[')
                value.forEachIndexed { i, v ->
                    if (i > 0) append(", ")
                    writePythonJson(v)
                }
                append(']')
            }
            JsonNull -> append("null")
            is JsonPrimitive -> if (value.isString) writeString(value.content) else append(value.jsonPrimitive.content)
        }
    }

    private fun StringBuilder.writeString(s: String) {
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
