package com.example.todoapp

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** The task list. The PendingIntents of create/update/complete/delete_task open this screen. */
class MainActivity : Activity() {
    private lateinit var store: TaskStore
    private lateinit var content: LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = TaskStore(this)
        content = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val pad = (16 * resources.displayMetrics.density).toInt()
        setContentView(
            ScrollView(this).apply {
                fitsSystemWindows = true
                setPadding(pad, pad, pad, pad)
                addView(content)
            },
        )
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        render()
    }

    override fun onResume() {
        super.onResume()
        render()
    }

    private fun render() {
        content.removeAllViews()
        if (intent.action == ACTION_RESET) {
            store.reset()
            intent = Intent(this, MainActivity::class.java)
        }
        val (done, open) = store.all().partition { it.completed }
        section("To do", open.map { "• ${it.label()}" })
        section("Done", done.map { "✓ ${it.label()}" })
        content.addView(
            Button(this).apply {
                id = R.id.reset_button
                text = "Reset to sample tasks"
                setOnClickListener {
                    store.reset()
                    render()
                }
            },
        )
    }

    private fun Task.label() = title + (dueDate?.let { " (due $it)" } ?: "")

    private fun section(title: String, lines: List<String>) {
        content.addView(text("$title (${lines.size})", size = 18f))
        if (lines.isEmpty()) content.addView(text("None"))
        lines.forEach { content.addView(text(it)) }
    }

    private fun text(value: String, size: Float = 15f) =
        TextView(this).apply {
            text = value
            textSize = size
            setPadding(0, 8, 0, 8)
        }

    companion object {
        /** Same as the Reset button; for adb (`am start -a com.example.todoapp.action.RESET -n com.example.todoapp/.MainActivity`). */
        const val ACTION_RESET = "com.example.todoapp.action.RESET"
    }
}
