package com.example.calendarapp

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/**
 * The event list. The result PendingIntents of create/update/delete_calendar_event open this
 * screen, so the change is visible right after the call.
 */
class MainActivity : Activity() {
    private lateinit var store: EventStore
    private lateinit var content: LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = EventStore(this)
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
        val events = store.all()
        content.addView(text("Calendar events (${events.size})", size = 20f))
        if (events.isEmpty()) content.addView(text("None"))
        events.forEach { content.addView(text("• ${it.datetime}  ${it.title}")) }
        content.addView(
            Button(this).apply {
                id = R.id.reset_button
                text = "Reset to sample events"
                setOnClickListener {
                    store.reset()
                    render()
                }
            },
        )
    }

    private fun text(value: String, size: Float = 15f) =
        TextView(this).apply {
            text = value
            textSize = size
            setPadding(0, 8, 0, 8)
        }

    companion object {
        /** Same as the Reset button; for adb (`am start -a com.example.calendarapp.action.RESET`). */
        const val ACTION_RESET = "com.example.calendarapp.action.RESET"
    }
}
