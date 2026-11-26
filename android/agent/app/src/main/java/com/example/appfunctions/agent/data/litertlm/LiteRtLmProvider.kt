package com.example.appfunctions.agent.data.litertlm

import android.util.Log
import androidx.appfunctions.metadata.AppFunctionMetadata
import com.example.appfunctions.agent.data.GeminiToolConverter
import com.example.appfunctions.agent.data.LlmModel
import com.example.appfunctions.agent.data.LlmProviderName
import com.example.appfunctions.agent.data.ServiceTier
import com.example.appfunctions.agent.domain.LlmInput
import com.example.appfunctions.agent.domain.LlmProvider
import com.example.appfunctions.agent.domain.LlmResponse
import com.example.appfunctions.agent.domain.LlmResponsePart
import com.example.appfunctions.agent.domain.appfunction.findToolByName
import com.example.appfunctions.agent.domain.appfunction.selectDistinctTools
import com.example.appfunctions.agent.domain.toArgumentsMap
import java.time.LocalDate
import java.time.format.TextStyle
import java.util.Locale
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.coroutines.cancellation.CancellationException

/** Runs a prompt through an on-device model and returns the raw generated text. */
interface LocalModelRunner {
    /** Names of the models that can be run, e.g. `Qwen3_1.7B.litertlm [GPU]`. */
    fun availableModels(): List<String>

    /** Runs a raw [prompt] that is already in the model's chat format. */
    suspend fun generate(
        modelName: String,
        prompt: String,
    ): String
}

/**
 * [LlmProvider] that runs a `.litertlm` model on the device. Needs no API key. Keeps each
 * conversation in memory by interaction ID, renders it with [Qwen3PromptFormat] and parses the
 * model's tool calls itself (no automatic tool calling).
 */
@Singleton
class LiteRtLmProvider
    @Inject
    constructor(
        private val runner: LocalModelRunner,
        private val toolConverter: GeminiToolConverter,
    ) : LlmProvider {
        private val histories = ConcurrentHashMap<String, List<ChatTurn>>()

        override suspend fun getAvailableModels(apiKey: String?): List<LlmModel> =
            runner.availableModels().map { LlmModel(LlmProviderName.LITERTLM, it) }

        override suspend fun generateResponse(
            previousInteractionId: String?,
            input: LlmInput,
            tools: List<AppFunctionMetadata>,
            apiKey: String,
            modelName: String,
            serviceTier: ServiceTier,
        ): LlmResponse {
            val declaredTools = toolConverter.selectDistinctTools(tools)
            val history = previousInteractionId?.let { histories[it] }.orEmpty()
            if (previousInteractionId != null && !histories.containsKey(previousInteractionId)) {
                // e.g. the app restarted: the history only lives in memory.
                Log.w(TAG, "No history for $previousInteractionId; starting a new conversation")
            }
            val newTurns =
                when (input) {
                    is LlmInput.UserMessage -> listOf(ChatTurn.User(input.text))
                    is LlmInput.ToolResponse -> input.outputs.map { ChatTurn.ToolResult(it.result) }
                }
            val turns = history + newTurns
            val prompt = Qwen3PromptFormat.render(systemPrompt(), declaredTools.map(toolConverter::convert), turns)

            val output =
                try {
                    runner.generate(modelName, prompt)
                } catch (e: CancellationException) {
                    throw e
                } catch (e: Exception) {
                    return LlmResponse.Error("LiteRT-LM generation failed: ${e.message}")
                }
            val parsed = Qwen3PromptFormat.parse(output)

            val interactionId = UUID.randomUUID().toString()
            histories[interactionId] = turns + ChatTurn.Assistant(parsed.content)

            val parts = mutableListOf<LlmResponsePart>()
            if (parsed.text.isNotEmpty()) parts += LlmResponsePart.Text(parsed.text)
            parsed.toolCalls.forEachIndexed { i, call ->
                val callId = "$interactionId-$i"
                val tool = toolConverter.findToolByName(call.name, declaredTools)
                parts +=
                    if (tool == null) {
                        LlmResponsePart.UnknownToolCall(name = call.name, callId = callId)
                    } else {
                        LlmResponsePart.ToolCall(tool.packageName, tool.id, call.arguments.toArgumentsMap(), callId)
                    }
            }
            return LlmResponse.Success(interactionId, parts)
        }

        private fun systemPrompt(): String {
            val today = LocalDate.now()
            val day = today.dayOfWeek.getDisplayName(TextStyle.FULL, Locale.ENGLISH)
            return "You are an AI assistant running on Android. Today is $day, $today."
        }

        private companion object {
            const val TAG = "LiteRtLmProvider"
        }
    }
