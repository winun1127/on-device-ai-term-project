package com.example.appfunctions.agent.data.litertlm

import android.util.Log
import com.example.appfunctions.agent.data.LlmModel
import com.example.appfunctions.agent.data.LlmProviderName
import com.example.appfunctions.agent.data.litertlm.Golden.string
import com.example.appfunctions.agent.domain.LlmInput
import com.example.appfunctions.agent.domain.LlmResponse
import com.example.appfunctions.agent.domain.LlmResponsePart
import com.example.appfunctions.agent.domain.ToolOutput
import io.mockk.every
import io.mockk.mockkStatic
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.time.LocalDateTime

class LiteRtLmProviderTest {
    /** Returns scripted outputs in order and records each prompt it was given. */
    private class FakeRunner(vararg outputs: String) : LocalModelRunner {
        private val pending = ArrayDeque(outputs.toList())
        val prompts = mutableListOf<String>()
        val modelNames = mutableListOf<String>()

        override fun availableModels(): List<String> = listOf("Qwen3_1.7B.litertlm [CPU]", "Qwen3_1.7B.litertlm [GPU]")

        override suspend fun generate(
            modelName: String,
            prompt: String,
        ): String {
            modelNames += modelName
            prompts += prompt
            return pending.removeFirst()
        }
    }

    private val chatAppOnly = DemoMetadata.all.filter { it.packageName == DemoMetadata.CHATAPP }
    private val goldenNow = LocalDateTime.parse(Golden.case("after_tool_result").string("now"))

    private fun provider(runner: LocalModelRunner) = LiteRtLmProvider(runner) { goldenNow }

    private suspend fun LiteRtLmProvider.send(
        input: LlmInput,
        previous: String? = null,
        tools: List<androidx.appfunctions.metadata.AppFunctionMetadata> = chatAppOnly,
    ) = generateResponse(previous, input, tools, apiKey = "", modelName = "Qwen3_1.7B.litertlm [GPU]")

    @Before
    fun setUp() {
        mockkStatic(Log::class)
        every { Log.w(any<String>(), any<String>()) } returns 0
        every { Log.i(any<String>(), any<String>()) } returns 0
    }

    @Test
    fun getAvailableModels_withoutApiKey_listsRunnerModelsUnderLiteRtLm() =
        runBlocking {
            assertEquals(
                listOf(
                    LlmModel(LlmProviderName.LITERTLM, "Qwen3_1.7B.litertlm [CPU]"),
                    LlmModel(LlmProviderName.LITERTLM, "Qwen3_1.7B.litertlm [GPU]"),
                ),
                provider(FakeRunner()).getAvailableModels(apiKey = null),
            )
        }

    @Test
    fun generateResponse_chatAppConversation_promptsMatchGoldenAndCallsMapToChatAppFunctions() =
        runBlocking {
            val runner =
                FakeRunner(
                    "<tool_call>\n{\"name\": \"searchContacts\", \"arguments\": {\"query\": \"Alice\", \"contactType\": \"INDIVIDUAL\"}}\n</tool_call>",
                    Golden.case("after_tool_result").string("model_output"),
                    Golden.case("final_answer_after_tool_result").string("model_output"),
                )
            val provider = provider(runner)

            val first = provider.send(LlmInput.UserMessage("Tell Alice on ChatApp that I'm running late.")) as LlmResponse.Success
            val search = first.parts.single() as LlmResponsePart.ToolCall
            assertEquals(DemoMetadata.CHATAPP, search.packageName)
            assertEquals("${DemoMetadata.CHATAPP_SERVICE}#searchContacts", search.functionId)
            assertEquals(mapOf("query" to "Alice", "contactType" to "INDIVIDUAL"), search.arguments)

            // The agent pretty-prints list results.
            val searchResult =
                "[\n  {\n    \"contactDisplayName\": \"Alice Kim\",\n    \"contactType\": \"INDIVIDUAL\",\n" +
                    "    \"endpointValue\": \"alice_kim\",\n    \"endpointDisplayName\": \"Alice Kim\"\n  }\n]"
            val second =
                provider.send(
                    LlmInput.ToolResponse(listOf(ToolOutput(search.functionId, search.callId, searchResult))),
                    first.interactionId,
                ) as LlmResponse.Success
            val send = second.parts.single() as LlmResponsePart.ToolCall
            assertEquals("${DemoMetadata.CHATAPP_SERVICE}#sendMessage", send.functionId)
            assertEquals(mapOf("endpointValue" to "alice_kim", "messageBody" to "I'm running late"), send.arguments)

            val third =
                provider.send(
                    LlmInput.ToolResponse(listOf(ToolOutput(send.functionId, send.callId, "Message sent to: Alice Kim."))),
                    second.interactionId,
                ) as LlmResponse.Success
            assertEquals(listOf(LlmResponsePart.Text("I told Alice Kim that you're running late.")), third.parts)

            assertEquals(Golden.case("after_tool_result").string("prompt"), runner.prompts[1])
            assertEquals(Golden.case("final_answer_after_tool_result").string("prompt"), runner.prompts[2])
        }

    @Test
    fun generateResponse_anyInstalledTools_promptListsExactlyTheContractTools() =
        runBlocking {
            val runner = FakeRunner("Hi.", "Hi.")
            val single = Golden.case("single_call")
            val provider = LiteRtLmProvider(runner) { LocalDateTime.parse(single.string("now")) }
            val userText = Golden.turns(single).filterIsInstance<ChatTurn.User>().single().text

            provider.send(LlmInput.UserMessage(userText), tools = emptyList())
            provider.send(LlmInput.UserMessage(userText), tools = DemoMetadata.all)

            assertEquals(single.string("prompt"), runner.prompts[0])
            assertEquals(single.string("prompt"), runner.prompts[1])
        }

    @Test
    fun generateResponse_callToContractFunctionNotInstalled_returnsUnknownToolCall() =
        runBlocking {
            val runner = FakeRunner(Golden.case("multi_call_non_ascii").string("model_output"))

            val response = provider(runner).send(LlmInput.UserMessage("Task and event")) as LlmResponse.Success

            assertEquals(
                listOf("create_task", "create_calendar_event"),
                response.parts.map { (it as LlmResponsePart.UnknownToolCall).name },
            )
        }

    @Test
    fun generateResponse_installedTodoAndCalendarApps_mapsCallsToTheirFunctions() =
        runBlocking {
            val runner = FakeRunner(Golden.case("multi_call_non_ascii").string("model_output"))

            val response =
                provider(runner).send(LlmInput.UserMessage("Task and event"), tools = DemoMetadata.all) as LlmResponse.Success

            val calls = response.parts.map { it as LlmResponsePart.ToolCall }
            assertEquals(listOf(DemoMetadata.TODO, DemoMetadata.CALENDAR), calls.map { it.packageName })
            assertEquals(
                listOf("${DemoMetadata.TODO_FUNCTIONS}#create_task", "${DemoMetadata.CALENDAR_FUNCTIONS}#create_calendar_event"),
                calls.map { it.functionId },
            )
            assertEquals(mapOf("title" to "Buy croissants at Café Mogador", "due_date" to "2024-12-02"), calls[0].arguments)
        }

    @Test
    fun generateResponse_listThenUpdateEvent_promptMatchesGoldenAndUpdateUsesTheListedId() =
        runBlocking {
            val case = Golden.case("update_calendar_event_after_list")
            val runner = FakeRunner(Golden.case("list_calendar_events").string("model_output"), case.string("model_output"))
            val provider = LiteRtLmProvider(runner) { LocalDateTime.parse(case.string("now")) }
            val eventsResult = (Golden.turns(case).last() as ChatTurn.ToolResult).content

            val first =
                provider.send(LlmInput.UserMessage("Push my meeting with Mina tomorrow to 4 PM."), tools = DemoMetadata.all)
                    as LlmResponse.Success
            val list = first.parts.single() as LlmResponsePart.ToolCall
            assertEquals("${DemoMetadata.CALENDAR_FUNCTIONS}#list_calendar_events", list.functionId)
            assertEquals(mapOf("date" to "2026-12-02"), list.arguments)

            // CalendarApp returns the golden tool result text as its String result.
            val second =
                provider.send(
                    LlmInput.ToolResponse(listOf(ToolOutput(list.functionId, list.callId, eventsResult))),
                    first.interactionId,
                    tools = DemoMetadata.all,
                ) as LlmResponse.Success
            val update = second.parts.single() as LlmResponsePart.ToolCall
            assertEquals("${DemoMetadata.CALENDAR_FUNCTIONS}#update_calendar_event", update.functionId)
            assertEquals(mapOf("event_id" to "3f9a1c2e", "datetime" to "2026-12-02T16:00:00"), update.arguments)

            assertEquals(Golden.case("list_calendar_events").string("prompt"), runner.prompts[0])
            assertEquals(case.string("prompt"), runner.prompts[1])
        }

    @Test
    fun generateResponse_malformedOutput_returnsErrorAndConversationGoesOn() =
        runBlocking {
            val runner = FakeRunner("Sure.", "<tool_call>\n{\"name\": \"makeCoffee\", \"arguments\": {}}\n</tool_call>", "Done.")
            val provider = provider(runner)
            val first = provider.send(LlmInput.UserMessage("Hi")) as LlmResponse.Success

            val bad = provider.send(LlmInput.UserMessage("Coffee"), first.interactionId)
            val next = provider.send(LlmInput.UserMessage("Never mind"), first.interactionId)

            assertTrue((bad as LlmResponse.Error).errorMessage.contains("unknown function: makeCoffee"))
            assertEquals(listOf(LlmResponsePart.Text("Done.")), (next as LlmResponse.Success).parts)
            assertTrue(
                runner.prompts[2].endsWith(
                    "<|im_start|>user\nHi<|im_end|>\n<|im_start|>assistant\nSure.<|im_end|>\n" +
                        "<|im_start|>user\nNever mind<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n",
                ),
            )
        }

    @Test
    fun generateResponse_runnerFails_returnsError() =
        runBlocking {
            val runner =
                object : LocalModelRunner {
                    override fun availableModels(): List<String> = emptyList()

                    override suspend fun generate(
                        modelName: String,
                        prompt: String,
                    ): String = throw IllegalStateException("model file missing")
                }

            val response = provider(runner).send(LlmInput.UserMessage("hi"))

            assertTrue((response as LlmResponse.Error).errorMessage.contains("model file missing"))
        }
}
