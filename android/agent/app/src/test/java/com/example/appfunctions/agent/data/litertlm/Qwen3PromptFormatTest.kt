package com.example.appfunctions.agent.data.litertlm

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Test

class Qwen3PromptFormatTest {
    private val searchContactsTool =
        Json.parseToJsonElement(
            """{"name":"ChatApp_searchContacts","description":"Search contacts","parameters":{"type":"object","properties":{"query":{"type":"string","description":"Name"}},"required":["query"]}}""",
        ) as JsonObject

    @Test
    fun render_toolLoopConversation_matchesQwen3ChatTemplateWithThinkingOff() {
        val prompt =
            Qwen3PromptFormat.render(
                system = "You are an assistant.",
                tools = listOf(searchContactsTool),
                turns =
                    listOf(
                        ChatTurn.User("Find Alice"),
                        ChatTurn.Assistant(
                            "<tool_call>\n{\"name\": \"ChatApp_searchContacts\", \"arguments\": {\"query\": \"Alice\"}}\n</tool_call>",
                        ),
                        ChatTurn.ToolResult("[{\"name\":\"Alice\"}]"),
                    ),
            )

        val expected =
            "<|im_start|>system\n" +
                "You are an assistant.\n\n" +
                "# Tools\n\n" +
                "You may call one or more functions to assist with the user query.\n\n" +
                "You are provided with function signatures within <tools></tools> XML tags:\n" +
                "<tools>\n" +
                "{\"type\":\"function\",\"function\":{\"name\":\"ChatApp_searchContacts\",\"description\":\"Search contacts\"," +
                "\"parameters\":{\"type\":\"object\",\"properties\":{\"query\":{\"type\":\"string\",\"description\":\"Name\"}}," +
                "\"required\":[\"query\"]}}}\n" +
                "</tools>\n\n" +
                "For each function call, return a json object with function name and arguments within " +
                "<tool_call></tool_call> XML tags:\n" +
                "<tool_call>\n" +
                "{\"name\": <function-name>, \"arguments\": <args-json-object>}\n" +
                "</tool_call><|im_end|>\n" +
                "<|im_start|>user\nFind Alice<|im_end|>\n" +
                "<|im_start|>assistant\n" +
                "<tool_call>\n{\"name\": \"ChatApp_searchContacts\", \"arguments\": {\"query\": \"Alice\"}}\n</tool_call><|im_end|>\n" +
                "<|im_start|>user\n<tool_response>\n[{\"name\":\"Alice\"}]\n</tool_response><|im_end|>\n" +
                "<|im_start|>assistant\n<think>\n\n</think>\n\n"
        assertEquals(expected, prompt)
    }

    @Test
    fun parse_outputWithThinkBlockAndTwoToolCalls_returnsCallsInOrder() {
        val output =
            "<think>\n\n</think>\n\n" +
                "<tool_call>\n{\"name\": \"a\", \"arguments\": {\"x\": 1}}\n</tool_call>\n" +
                "<tool_call>\n{\"name\": \"b\", \"arguments\": {}}\n</tool_call><|im_end|>"

        val parsed = Qwen3PromptFormat.parse(output)

        assertEquals("", parsed.text)
        assertEquals(
            listOf(
                ParsedToolCall("a", JsonObject(mapOf("x" to JsonPrimitive(1)))),
                ParsedToolCall("b", JsonObject(emptyMap())),
            ),
            parsed.toolCalls,
        )
    }

    @Test
    fun parse_plainAnswer_returnsTrimmedTextWithoutThinkBlock() {
        val parsed = Qwen3PromptFormat.parse("<think>\n\n</think>\n\nI found Alice.<|im_end|>")

        assertEquals("I found Alice.", parsed.text)
        assertEquals(emptyList<ParsedToolCall>(), parsed.toolCalls)
    }

    @Test
    fun parse_malformedToolCallJson_keepsItAsText() {
        val parsed = Qwen3PromptFormat.parse("<tool_call>\n{not json}\n</tool_call>")

        assertEquals("<tool_call>\n{not json}\n</tool_call>", parsed.text)
        assertEquals(emptyList<ParsedToolCall>(), parsed.toolCalls)
    }
}
