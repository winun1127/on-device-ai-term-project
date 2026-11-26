package com.example.appfunctions.agent.data.litertlm

import android.util.Log
import androidx.appfunctions.metadata.AppFunctionComponentsMetadata
import androidx.appfunctions.metadata.AppFunctionMetadata
import androidx.appfunctions.metadata.AppFunctionParameterMetadata
import androidx.appfunctions.metadata.AppFunctionResponseMetadata
import androidx.appfunctions.metadata.AppFunctionStringTypeMetadata
import com.example.appfunctions.agent.data.GeminiToolConverter
import com.example.appfunctions.agent.data.LlmModel
import com.example.appfunctions.agent.data.LlmProviderName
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

    private val toolConverter = GeminiToolConverter()

    private val searchContacts =
        AppFunctionMetadata(
            id = "com.example.chatapp.appfunctions.ChatAppFunctionService#searchContacts",
            packageName = "com.example.chatapp",
            isEnabled = true,
            schema = null,
            parameters =
                listOf(
                    AppFunctionParameterMetadata(
                        name = "query",
                        isRequired = true,
                        dataType = AppFunctionStringTypeMetadata(isNullable = false),
                        description = "Name to search for",
                    ),
                ),
            response =
                AppFunctionResponseMetadata(
                    valueType = AppFunctionStringTypeMetadata(isNullable = false),
                    description = "",
                ),
            components = AppFunctionComponentsMetadata(emptyMap()),
            description = "Searches contacts",
        )

    private val toolName = toolConverter.getToolName(searchContacts)

    @Before
    fun setUp() {
        mockkStatic(Log::class)
        every { Log.w(any<String>(), any<String>()) } returns 0
    }

    @Test
    fun getAvailableModels_withoutApiKey_listsRunnerModelsUnderLiteRtLm() =
        runBlocking {
            val provider = LiteRtLmProvider(FakeRunner(), toolConverter)

            assertEquals(
                listOf(
                    LlmModel(LlmProviderName.LITERTLM, "Qwen3_1.7B.litertlm [CPU]"),
                    LlmModel(LlmProviderName.LITERTLM, "Qwen3_1.7B.litertlm [GPU]"),
                ),
                provider.getAvailableModels(apiKey = null),
            )
        }

    @Test
    fun generateResponse_toolCallOutput_returnsToolCallForMatchingAppFunction() =
        runBlocking {
            val runner = FakeRunner("<think>\n\n</think>\n\n<tool_call>\n{\"name\": \"$toolName\", \"arguments\": {\"query\": \"Alice\"}}\n</tool_call>")
            val provider = LiteRtLmProvider(runner, toolConverter)

            val response =
                provider.generateResponse(
                    previousInteractionId = null,
                    input = LlmInput.UserMessage("Find Alice"),
                    tools = listOf(searchContacts),
                    apiKey = "",
                    modelName = "Qwen3_1.7B.litertlm [GPU]",
                ) as LlmResponse.Success

            val call = response.parts.single() as LlmResponsePart.ToolCall
            assertEquals("com.example.chatapp", call.packageName)
            assertEquals(searchContacts.id, call.functionId)
            assertEquals(mapOf("query" to "Alice"), call.arguments)
            assertEquals(listOf("Qwen3_1.7B.litertlm [GPU]"), runner.modelNames)
            assertTrue(runner.prompts.single().contains("\"name\":\"$toolName\""))
            assertTrue(runner.prompts.single().endsWith("<|im_start|>user\nFind Alice<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"))
        }

    @Test
    fun generateResponse_toolResultWithPreviousInteractionId_continuesThatConversation() =
        runBlocking {
            val toolCall = "<tool_call>\n{\"name\": \"$toolName\", \"arguments\": {\"query\": \"Alice\"}}\n</tool_call>"
            val runner = FakeRunner("<think>\n\n</think>\n\n$toolCall", "Alice is in your contacts.")
            val provider = LiteRtLmProvider(runner, toolConverter)
            val first =
                provider.generateResponse(
                    previousInteractionId = null,
                    input = LlmInput.UserMessage("Find Alice"),
                    tools = listOf(searchContacts),
                    apiKey = "",
                    modelName = "m",
                ) as LlmResponse.Success
            val callId = (first.parts.single() as LlmResponsePart.ToolCall).callId

            val second =
                provider.generateResponse(
                    previousInteractionId = first.interactionId,
                    input = LlmInput.ToolResponse(listOf(ToolOutput(searchContacts.id, callId, "[\"Alice\"]"))),
                    tools = listOf(searchContacts),
                    apiKey = "",
                    modelName = "m",
                ) as LlmResponse.Success

            assertEquals(listOf(LlmResponsePart.Text("Alice is in your contacts.")), second.parts)
            assertTrue(
                runner.prompts[1].endsWith(
                    "<|im_start|>user\nFind Alice<|im_end|>\n" +
                        "<|im_start|>assistant\n$toolCall<|im_end|>\n" +
                        "<|im_start|>user\n<tool_response>\n[\"Alice\"]\n</tool_response><|im_end|>\n" +
                        "<|im_start|>assistant\n<think>\n\n</think>\n\n",
                ),
            )
        }

    @Test
    fun generateResponse_callToUndeclaredFunction_returnsUnknownToolCall() =
        runBlocking {
            val runner = FakeRunner("<tool_call>\n{\"name\": \"makeCoffee\", \"arguments\": {}}\n</tool_call>")
            val provider = LiteRtLmProvider(runner, toolConverter)

            val response =
                provider.generateResponse(
                    previousInteractionId = null,
                    input = LlmInput.UserMessage("Coffee"),
                    tools = listOf(searchContacts),
                    apiKey = "",
                    modelName = "m",
                ) as LlmResponse.Success

            assertEquals("makeCoffee", (response.parts.single() as LlmResponsePart.UnknownToolCall).name)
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
            val provider = LiteRtLmProvider(runner, toolConverter)

            val response =
                provider.generateResponse(null, LlmInput.UserMessage("hi"), emptyList(), "", "m")

            assertTrue((response as LlmResponse.Error).errorMessage.contains("model file missing"))
        }
}
