package com.example.appfunctions.agent.data.litertlm

import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.PowerManager
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.Engine
import com.google.ai.edge.litertlm.EngineConfig
import com.google.ai.edge.litertlm.InputData
import com.google.ai.edge.litertlm.ResponseCallback
import com.google.ai.edge.litertlm.SamplerConfig
import com.google.ai.edge.litertlm.SessionConfig
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import org.json.JSONObject
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The on-device eval runner for `toolcall_eval.device` (evaluation/): runs every prompt of a run on the GPU the way
 * the app does (one engine load, a new session per prompt, greedy, raw prompt, streamed generation) and records the
 * output and timings per row.
 *
 * Inputs (pushed by device.py): `<external files>/models/<model>` and `<external files>/device-eval/<run>/prompts/`
 * (`NNNN.txt`). Output: `<files>/device-eval/<run>/results.jsonl` in internal storage (read with `run-as`), one line
 * per row, plus `load.json` (engine load time). Rows already in results.jsonl are skipped, so a rerun resumes.
 *
 * Per row: `ttft_ms` = time to the first non-empty streamed chunk, `latency_ms` = time to onDone, the battery
 * temperature and thermal status just before the row, and the process VmRSS / VmHWM after it.
 *
 *     adb shell am instrument -e class <this class> -e model <file>.litertlm -e run <run> -e max_num_tokens 2048 \
 *         com.example.appfunctions.agent.test/androidx.test.runner.AndroidJUnitRunner
 *
 * Skipped when the model or the prompts are missing.
 */
@RunWith(AndroidJUnit4::class)
class DeviceEvalTest {
    @Test
    fun runPrompts() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val args = InstrumentationRegistry.getArguments()
        val run = args.getString("run", "")
        val model = File(context.getExternalFilesDir(null), "models/${args.getString("model", "")}")
        val prompts = File(context.getExternalFilesDir(null), "device-eval/$run/prompts")
            .listFiles { f -> f.extension == "txt" }.orEmpty().sortedBy { it.name }
        assumeTrue("missing ${model.path}", model.isFile)
        assumeTrue("no prompts for run '$run'", run.isNotEmpty() && prompts.isNotEmpty())

        val outDir = File(context.filesDir, "device-eval/$run").apply { mkdirs() }
        val results = File(outDir, "results.jsonl")
        val done = if (results.exists()) results.readLines().filter { it.isNotBlank() }.map { JSONObject(it).getString("row") }.toSet() else emptySet()
        if (prompts.all { it.nameWithoutExtension in done }) return

        val engine = Engine(
            EngineConfig(
                modelPath = model.path,
                backend = Backend.GPU(),
                maxNumTokens = args.getString("max_num_tokens", "4096").toInt(),
                cacheDir = context.cacheDir.path,
            ),
        )
        val loadStart = System.nanoTime()
        engine.initialize()
        val loadMs = (System.nanoTime() - loadStart) / 1_000_000
        File(outDir, "load.json").writeText(JSONObject().put("load_ms", loadMs).put("rss", memory()).toString())
        Log.i(TAG, "Loaded ${model.name} in $loadMs ms")

        engine.use {
            for (file in prompts) {
                val row = file.nameWithoutExtension
                if (row in done) continue
                val before = deviceState(context)
                val session = engine.createSession(SessionConfig(SamplerConfig(1, 1.0, 0.0, 0)))
                val finished = CountDownLatch(1)
                val output = StringBuilder()
                var ttftMs = -1L
                var error: Throwable? = null
                val start = System.nanoTime()
                session.generateContentStream(
                    listOf(InputData.Text(file.readText())),
                    object : ResponseCallback {
                        override fun onNext(response: String) {
                            if (ttftMs < 0 && response.isNotEmpty()) ttftMs = (System.nanoTime() - start) / 1_000_000
                            output.append(response)
                        }

                        override fun onDone() = finished.countDown()

                        override fun onError(throwable: Throwable) {
                            error = throwable
                            finished.countDown()
                        }
                    },
                )
                val completed = finished.await(TIMEOUT_MIN, TimeUnit.MINUTES)
                val latencyMs = (System.nanoTime() - start) / 1_000_000
                session.close()
                val line = JSONObject()
                    .put("row", row)
                    .put("output", output.toString())
                    .put("ttft_ms", ttftMs)
                    .put("latency_ms", latencyMs)
                    .put("error", error?.toString() ?: if (completed) JSONObject.NULL else "timeout")
                    .put("before", before)
                    .put("rss", memory())
                results.appendText(line.toString() + "\n")
                Log.i(TAG, "$row: ttft $ttftMs ms, latency $latencyMs ms")
            }
        }
    }

    /** Battery temperature (C) and thermal status just before a row. */
    private fun deviceState(context: Context): JSONObject {
        val battery = context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val temp = battery?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1) ?: -1
        val power = context.getSystemService(PowerManager::class.java)
        return JSONObject().put("battery_c", temp / 10.0).put("thermal_status", power.currentThermalStatus)
    }

    /** VmRSS and VmHWM (peak RSS) of this process, in MB. */
    private fun memory(): JSONObject {
        val status = File("/proc/self/status").readLines()
        fun kb(key: String) = status.first { it.startsWith("$key:") }.split(Regex("\\s+"))[1].toDouble()
        return JSONObject().put("vm_rss_mb", kb("VmRSS") / 1024).put("vm_hwm_mb", kb("VmHWM") / 1024)
    }

    private companion object {
        const val TAG = "DeviceEval"
        const val TIMEOUT_MIN = 5L
    }
}
