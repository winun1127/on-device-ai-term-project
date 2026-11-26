package com.example.appfunctions.agent.data.litertlm

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import java.io.File
import java.time.LocalDateTime

/** The golden file shared with the Python training code, read in place from the repo root. */
object Golden {
    val json: JsonObject by lazy {
        Json.parseToJsonElement(File("../../../contract/prompt_contract.json").readText()).jsonObject
    }
    val tools: List<JsonObject> get() = json.getValue("tools").jsonArray.map { it.jsonObject }
    val cases: List<JsonObject> get() = json.getValue("cases").jsonArray.map { it.jsonObject }

    fun case(id: String): JsonObject = cases.single { it.string("id") == id }

    fun JsonObject.string(key: String): String = getValue(key).jsonPrimitive.content

    fun toolCalls(array: JsonArray): List<ParsedToolCall> =
        array.map { ParsedToolCall(it.jsonObject.string("name"), it.jsonObject.getValue("arguments").jsonObject) }

    /** A golden case's messages as the provider's conversation turns. */
    fun turns(case: JsonObject): List<ChatTurn> =
        case.getValue("messages").jsonArray.map { it.jsonObject }.map { msg ->
            when (msg.string("role")) {
                "user" -> ChatTurn.User(msg.string("content"))
                "assistant" -> ChatTurn.Assistant(msg.string("content"), toolCalls(msg.getValue("tool_calls").jsonArray))
                "tool" -> ChatTurn.ToolResult(msg.string("content"))
                else -> error("unknown role in $msg")
            }
        }
}

class Qwen3PromptFormatTest {
    private val names = Golden.tools.map { it.getValue("function").jsonObject.getValue("name").jsonPrimitive.content }.toSet()

    @Test
    fun render_everyGoldenCase_matchesGoldenPromptByteForByte() {
        for (case in Golden.cases) {
            with(Golden) {
                val prompt = Qwen3PromptFormat.render(LocalDateTime.parse(case.string("now")), Golden.tools, turns(case))
                assertEquals(case.string("id"), case.string("prompt"), prompt)
            }
        }
    }

    @Test
    fun parse_everyGoldenModelOutput_returnsGoldenToolCalls() {
        for (case in Golden.cases) {
            with(Golden) {
                val parsed = Qwen3PromptFormat.parse(case.string("model_output"), names)
                assertEquals(case.string("id"), toolCalls(case.getValue("tool_calls").jsonArray), parsed.toolCalls)
            }
        }
    }

    @Test
    fun parse_plainAnswerAfterThinkBlock_returnsTextAndNoCalls() {
        val parsed = Qwen3PromptFormat.parse("<think>\nok\n</think>\n\nI told Alice.", names)

        assertEquals("I told Alice.", parsed.content)
        assertEquals(emptyList<ParsedToolCall>(), parsed.toolCalls)
    }

    @Test
    fun parse_malformedOutputs_throwToolCallParseException() {
        val bad =
            listOf(
                "<tool_call>\n{not json}\n</tool_call>",
                "<tool_call>\n{\"name\": \"makeCall\"}\n</tool_call>",
                "<tool_call>\n{\"name\": \"makeCall\", \"arguments\": \"1\"}\n</tool_call>",
                "<tool_call>\n[1, 2]\n</tool_call>",
                "<tool_call>\n{\"name\": \"makeCall\", \"arguments\": {}}",
                "{\"name\": \"makeCall\", \"arguments\": {}}\n</tool_call>",
                "<tool_call>\n{\"name\": \"makeCoffee\", \"arguments\": {}}\n</tool_call>",
            )
        for (output in bad) {
            assertThrows(output, ToolCallParseException::class.java) { Qwen3PromptFormat.parse(output, names) }
        }
    }
}
