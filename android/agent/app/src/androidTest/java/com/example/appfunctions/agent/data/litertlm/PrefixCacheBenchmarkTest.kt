package com.example.appfunctions.agent.data.litertlm

import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.Engine
import com.google.ai.edge.litertlm.EngineConfig
import com.google.ai.edge.litertlm.InputData
import com.google.ai.edge.litertlm.ResponseCallback
import com.google.ai.edge.litertlm.SamplerConfig
import com.google.ai.edge.litertlm.Session
import com.google.ai.edge.litertlm.SessionConfig
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import org.json.JSONObject
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Experiment: does prefix caching with Session.clone() give the same output as one full prefill, and how fast is it?
 *
 * For every `.txt` prompt in `<external files>/prefix-bench/` (a full rendered demo_test prompt), on the GPU:
 * - full: one session, runPrefill(whole prompt) + runDecode()
 * - cached: base session runPrefill(system message), then clone() + runPrefill(rest) + runDecode() three times:
 *   its own rest, the next prompt's rest (a different request on the same base, checked against a full run of
 *   that same text), then its own rest again (the base is unchanged by the clones before)
 *
 * The prompt is split right after the first `<|im_end|>\n` (end of the system message); the split tokenizes the
 * same as the whole prompt (checked on the PC). Results go to `prefix-bench/results.jsonl`.
 *
 *     adb push model.litertlm /sdcard/Android/data/com.example.appfunctions.agent/files/models/
 *     adb push prompts/. /sdcard/Android/data/com.example.appfunctions.agent/files/prefix-bench/
 *     adb shell am instrument -w -e class <this class> -e model <file>.litertlm \
 *         com.example.appfunctions.agent.test/androidx.test.runner.AndroidJUnitRunner
 *
 * Skipped when the model file or the prompts are missing.
 */
@RunWith(AndroidJUnit4::class)
class PrefixCacheBenchmarkTest {
    @Test
    fun prefixCacheMatchesFullPrefill() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val args = InstrumentationRegistry.getArguments()
        val root = context.getExternalFilesDir(null)!!
        val model = File(root, "models/${args.getString("model", "model.litertlm")}")
        val prompts = File(root, "prefix-bench").listFiles { f -> f.extension == "txt" }.orEmpty().sortedBy { it.name }
        assumeTrue("missing ${model.path}", model.isFile)
        assumeTrue("no prompts in prefix-bench/", prompts.isNotEmpty())

        val engine = Engine(
            EngineConfig(
                modelPath = model.path,
                backend = Backend.GPU(),
                maxNumTokens = args.getString("max_num_tokens", "2048").toInt(),
                cacheDir = context.cacheDir.path,
            ),
        )
        val loadMs = timed { engine.initialize() }
        Log.i(TAG, "Loaded ${model.name} in $loadMs ms")
        val out = File(root, "prefix-bench/results.jsonl").apply { writeText("") }
        val texts = prompts.map { it.readText() }
        engine.use {
            for ((i, file) in prompts.withIndex()) {
                val prompt = texts[i]
                val split = prompt.indexOf(SEPARATOR) + SEPARATOR.length
                val prefix = prompt.substring(0, split)
                val rest = prompt.substring(split)
                val next = texts[(i + 1) % texts.size]
                val otherRest = next.substring(next.indexOf(SEPARATOR) + SEPARATOR.length)

                val full = newSession(engine)
                val fullPrefillMs = timed { full.runPrefill(listOf(InputData.Text(prompt))) }
                var fullOutput = ""
                val fullDecodeMs = timed { fullOutput = full.runDecode() }
                full.close()
                val otherFull = newSession(engine)
                otherFull.runPrefill(listOf(InputData.Text(prefix + otherRest)))
                val otherFullOutput = otherFull.runDecode()
                otherFull.close()

                val base = newSession(engine)
                val prefixPrefillMs = timed { base.runPrefill(listOf(InputData.Text(prefix))) }
                val runs = listOf(rest to fullOutput, otherRest to otherFullOutput, rest to fullOutput).map { (rest, expected) ->
                    lateinit var clone: Session
                    val cloneMs = timed { clone = base.clone() }
                    val restPrefillMs = timed { clone.runPrefill(listOf(InputData.Text(rest))) }
                    var output = ""
                    val decodeMs = timed { output = clone.runDecode() }
                    clone.close()
                    JSONObject()
                        .put("clone_ms", cloneMs)
                        .put("rest_prefill_ms", restPrefillMs)
                        .put("decode_ms", decodeMs)
                        .put("same_as_full", output == expected)
                        .put("output", output)
                }
                base.close()

                val row = JSONObject()
                    .put("prompt", file.name)
                    .put("load_ms", loadMs)
                    .put("full_prefill_ms", fullPrefillMs)
                    .put("full_decode_ms", fullDecodeMs)
                    .put("full_output", fullOutput)
                    .put("prefix_prefill_ms", prefixPrefillMs)
                    .put("cached", org.json.JSONArray(runs))
                Log.i(TAG, row.toString())
                out.appendText(row.toString() + "\n")
            }
        }
    }

    /**
     * The app's own path (one engine load, a new session per prompt, streamed generation): TTFT is the time to the
     * first non-empty streamed chunk, latency the time to onDone. Same prompts and model as above.
     */
    @Test
    fun streamingTtft() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val args = InstrumentationRegistry.getArguments()
        val root = context.getExternalFilesDir(null)!!
        val model = File(root, "models/${args.getString("model", "model.litertlm")}")
        val prompts = File(root, "prefix-bench").listFiles { f -> f.extension == "txt" }.orEmpty().sortedBy { it.name }
        assumeTrue("missing ${model.path}", model.isFile)
        assumeTrue("no prompts in prefix-bench/", prompts.isNotEmpty())

        val engine = Engine(
            EngineConfig(
                modelPath = model.path,
                backend = Backend.GPU(),
                maxNumTokens = args.getString("max_num_tokens", "2048").toInt(),
                cacheDir = context.cacheDir.path,
            ),
        )
        val loadMs = timed { engine.initialize() }
        engine.use {
            for (file in prompts) {
                val session = newSession(engine)
                val done = CountDownLatch(1)
                val output = StringBuilder()
                var firstMs = -1L
                var error: Throwable? = null
                val start = System.nanoTime()
                session.generateContentStream(
                    listOf(InputData.Text(file.readText())),
                    object : ResponseCallback {
                        override fun onNext(response: String) {
                            if (firstMs < 0 && response.isNotEmpty()) firstMs = (System.nanoTime() - start) / 1_000_000
                            output.append(response)
                        }
                        override fun onDone() = done.countDown()
                        override fun onError(throwable: Throwable) {
                            error = throwable
                            done.countDown()
                        }
                    },
                )
                done.await(5, TimeUnit.MINUTES)
                val totalMs = (System.nanoTime() - start) / 1_000_000
                session.close()
                val row = JSONObject()
                    .put("mode", "stream")
                    .put("prompt", file.name)
                    .put("load_ms", loadMs)
                    .put("ttft_ms", firstMs)
                    .put("latency_ms", totalMs)
                    .put("error", error?.toString())
                    .put("output", output.toString())
                Log.i(TAG, row.toString())
            }
        }
    }

    private fun newSession(engine: Engine): Session = engine.createSession(SessionConfig(SamplerConfig(1, 1.0, 0.0, 0)))

    private inline fun timed(block: () -> Unit): Long {
        val start = System.nanoTime()
        block()
        return (System.nanoTime() - start) / 1_000_000
    }

    private companion object {
        const val TAG = "PrefixCacheBenchmark"
        const val SEPARATOR = "<|im_end|>\n"
    }
}
