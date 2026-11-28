package com.example.appfunctions.agent.data.litertlm

import android.content.Context
import android.util.Log
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.Engine
import com.google.ai.edge.litertlm.EngineConfig
import com.google.ai.edge.litertlm.InputData
import com.google.ai.edge.litertlm.SamplerConfig
import com.google.ai.edge.litertlm.SessionConfig
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Runs `.litertlm` files pushed to the app's external files dir, under `models/`:
 * `adb push model.litertlm /sdcard/Android/data/com.example.appfunctions.agent/files/models/`.
 *
 * Each file is offered once per backend, as `<file> [CPU]` and `<file> [GPU]`. One engine is kept
 * loaded; switching model or backend closes it and loads the other.
 */
@Singleton
class LiteRtLmModelRunner
    @Inject
    constructor(
        @param:ApplicationContext private val context: Context,
    ) : LocalModelRunner {
        private val mutex = Mutex()
        private var engine: Engine? = null
        private var engineModelName: String? = null

        private val modelDir: File
            // Created by the app: a dir created by adb (owner shell) is not listable by the app.
            get() = File(context.getExternalFilesDir(null), MODEL_DIR).apply { mkdirs() }

        override fun availableModels(): List<String> {
            val files = modelDir.listFiles { f -> f.extension == "litertlm" }.orEmpty().map { it.name }.sorted()
            Log.i(TAG, "Models in ${modelDir.path}: $files")
            return files.flatMap { name -> BACKENDS.map { "$name [$it]" } }
        }

        override suspend fun generate(
            modelName: String,
            prompt: String,
        ): String =
            mutex.withLock {
                withContext(Dispatchers.IO) {
                    val engine = loadEngine(modelName)
                    // Raw prompt: the official Qwen3 .litertlm files carry only a Jinja template, so
                    // the session adds no prompt template of its own. Greedy decoding.
                    engine.createSession(SessionConfig(SamplerConfig(1, 1.0, 0.0, 0))).use { session ->
                        val start = System.currentTimeMillis()
                        val output = session.generateContent(listOf(InputData.Text(prompt)))
                        Log.i(TAG, "Generated in ${System.currentTimeMillis() - start} ms:\n$output")
                        output
                    }
                }
            }

        private fun loadEngine(modelName: String): Engine {
            engine?.takeIf { engineModelName == modelName }?.let { return it }
            engine?.close()
            engine = null

            val fileName = modelName.substringBeforeLast(" [")
            val backendName = modelName.substringAfterLast(" [").removeSuffix("]")
            val file = File(modelDir, fileName)
            require(file.isFile) { "Model file not found: ${file.path}" }
            val backend = if (backendName == "GPU") Backend.GPU() else Backend.CPU()

            Log.i(TAG, "Loading ${file.path} on $backendName")
            val start = System.currentTimeMillis()
            val newEngine =
                Engine(
                    EngineConfig(
                        modelPath = file.path,
                        backend = backend,
                        maxNumTokens = MAX_NUM_TOKENS,
                        cacheDir = context.cacheDir.path,
                    ),
                )
            newEngine.initialize()
            Log.i(TAG, "Loaded in ${System.currentTimeMillis() - start} ms")
            engine = newEngine
            engineModelName = modelName
            return newEngine
        }

        private companion object {
            const val TAG = "LiteRtLmModelRunner"
            const val MODEL_DIR = "models"
            // The contract's system message is ~1.5k tokens, plus the turns. The engine caps this at the export's
            // cache length (2048 for the final model, so a thread fits about 3 short tool round trips; past it
            // generation fails), and the official Qwen3 exports allow a 32k cache.
            const val MAX_NUM_TOKENS = 8192
            val BACKENDS = listOf("CPU", "GPU")
        }
    }
