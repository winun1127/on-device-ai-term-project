package com.example.appfunctions.agent.data.litertlm

import android.util.Log
import androidx.appfunctions.metadata.AppFunctionMetadata
import com.example.appfunctions.agent.data.LlmModel
import com.example.appfunctions.agent.data.LlmProviderName
import com.example.appfunctions.agent.data.ServiceTier
import com.example.appfunctions.agent.domain.LlmInput
import com.example.appfunctions.agent.domain.LlmProvider
import com.example.appfunctions.agent.domain.LlmResponse
import com.example.appfunctions.agent.domain.LlmResponsePart
import com.example.appfunctions.agent.domain.toArgumentsMap
import java.time.LocalDateTime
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
 * [LlmProvider] that runs a `.litertlm` model on the device, following the prompt contract
 * ([PromptContract], [Qwen3PromptFormat]). Needs no API key.
 *
 * The prompt always lists the contract's demo functions, whatever [generateResponse] gets as
 * tools; those are only used to map the model's calls back to installed AppFunctions. A call to a
 * demo function that is not installed comes back as [LlmResponsePart.UnknownToolCall], so the
 * agent tells the model it failed. Each conversation is kept in memory by interaction ID, with
 * the time of its first turn, and rendered in full for every turn (no automatic tool calling).
 */
@Singleton
class LiteRtLmProvider(
    private val runner: LocalModelRunner,
    private val clock: () -> LocalDateTime,
) : LlmProvider {
    @Inject
    constructor(runner: LocalModelRunner) : this(runner, { LocalDateTime.now().withNano(0) })

    private class Conversation(val now: LocalDateTime, val turns: List<ChatTurn>)

    private val histories = ConcurrentHashMap<String, Conversation>()
    private val reportedDrift = ConcurrentHashMap.newKeySet<String>()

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
        val functions = PromptContract.matchFunctions(tools)
        reportDrift(functions)
        val previous = previousInteractionId?.let { histories[it] }
        if (previousInteractionId != null && previous == null) {
            // e.g. the app restarted: the history only lives in memory.
            Log.w(TAG, "No history for $previousInteractionId; starting a new conversation")
        }
        val now = previous?.now ?: clock()
        val newTurns =
            when (input) {
                is LlmInput.UserMessage -> listOf(ChatTurn.User(input.text))
                is LlmInput.ToolResponse -> input.outputs.map { ChatTurn.ToolResult(PromptContract.toolResultContent(it.result)) }
            }
        val turns = previous?.turns.orEmpty() + newTurns
        Log.i(TAG, "Turn ${turns.size}, ${functions.size}/${PromptContract.names.size} demo functions installed, new: $newTurns")
        val prompt = Qwen3PromptFormat.render(now, PromptContract.tools, turns)

        val output =
            try {
                runner.generate(modelName, prompt)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                return LlmResponse.Error("LiteRT-LM generation failed: ${e.message}")
            }
        val parsed =
            try {
                Qwen3PromptFormat.parse(output.substringBefore(Qwen3PromptFormat.END_OF_TURN), PromptContract.names.toSet())
            } catch (e: ToolCallParseException) {
                Log.w(TAG, "Unparsable model output: ${e.message}\n$output")
                return LlmResponse.Error("The model output could not be parsed (${e.message}):\n$output")
            }

        val interactionId = UUID.randomUUID().toString()
        histories[interactionId] = Conversation(now, turns + ChatTurn.Assistant(parsed.content, parsed.toolCalls))

        val parts = mutableListOf<LlmResponsePart>()
        if (parsed.content.isNotEmpty()) parts += LlmResponsePart.Text(parsed.content)
        parsed.toolCalls.forEachIndexed { i, call ->
            val callId = "$interactionId-$i"
            val function = functions[call.name]
            parts +=
                if (function == null) {
                    LlmResponsePart.UnknownToolCall(name = call.name, callId = callId)
                } else {
                    LlmResponsePart.ToolCall(function.packageName, function.id, call.arguments.toArgumentsMap(), callId)
                }
        }
        return LlmResponse.Success(interactionId, parts)
    }

    /** Warns once per function whose installed metadata no longer matches its contract definition. */
    private fun reportDrift(functions: Map<String, AppFunctionMetadata>) {
        for (tool in PromptContract.tools) {
            val name = PromptContract.nameOf(tool)
            val metadata = functions[name] ?: continue
            val installed = runCatching { Qwen3PromptFormat.toPythonJson(PromptContract.toTool(metadata, name)) }
            if (installed.getOrNull() != Qwen3PromptFormat.toPythonJson(tool) && reportedDrift.add(name)) {
                Log.w(TAG, "${metadata.id} differs from the contract; prompting with the contract.\n${installed.getOrElse { it.toString() }}")
            }
        }
    }

    private companion object {
        const val TAG = "LiteRtLmProvider"
    }
}
