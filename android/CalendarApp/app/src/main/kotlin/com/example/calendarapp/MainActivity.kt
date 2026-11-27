package com.example.calendarapp

import android.app.Activity
import android.content.Intent
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

/**
 * The event list, grouped by day. The result PendingIntents of create/update/delete_calendar_event
 * open this screen, so the change is visible right after the call.
 */
class MainActivity : Activity() {
    private lateinit var store: EventStore
    private lateinit var content: LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = EventStore(this)
        content =
            LinearLayout(this).apply {
                orientation = LinearLayout.VERTICAL
                setPadding(dp(20), dp(24), dp(20), dp(24))
            }
        setContentView(
            ScrollView(this).apply {
                fitsSystemWindows = true
                setBackgroundColor(getColor(R.color.background))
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
        content.addView(text("Calendar", 28f, R.color.text_primary, bold = true))
        content.addView(text(if (events.size == 1) "1 event" else "${events.size} events", 14f, R.color.text_secondary))
        if (events.isEmpty()) content.addView(text("No events", 15f, R.color.text_secondary).apply { setPadding(0, dp(24), 0, 0) })
        events.groupBy { it.datetime.substringBefore('T') }.forEach { (date, dayEvents) ->
            content.addView(
                text(dayLabel(date, LocalDate.now()), 13f, R.color.accent, bold = true).apply {
                    isAllCaps = true
                    letterSpacing = 0.06f
                    setPadding(dp(4), dp(24), 0, dp(8))
                },
            )
            dayEvents.forEach { content.addView(eventRow(it)) }
        }
        content.addView(
            Button(this).apply {
                id = R.id.reset_button
                text = "Reset to sample events"
                isAllCaps = false
                setTextColor(getColor(R.color.accent))
                background = rounded(R.color.accent_soft)
                layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(48)).apply { topMargin = dp(28) }
                setOnClickListener {
                    store.reset()
                    render()
                }
            },
        )
    }

    private fun eventRow(event: Event): View =
        LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            background = rounded(R.color.card)
            elevation = dp(1).toFloat()
            setPadding(dp(16), dp(14), dp(16), dp(14))
            layoutParams =
                LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply {
                    bottomMargin = dp(8)
                }
            addView(
                text(timeLabel(event.datetime), 15f, R.color.accent, bold = true).apply {
                    typeface = Typeface.create(Typeface.MONOSPACE, Typeface.BOLD)
                    minWidth = dp(64)
                },
            )
            addView(
                text(event.title, 16f, R.color.text_primary).apply {
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                },
            )
        }

    private fun text(value: String, size: Float, color: Int, bold: Boolean = false) =
        TextView(this).apply {
            text = value
            textSize = size
            setTextColor(getColor(color))
            if (bold) setTypeface(typeface, Typeface.BOLD)
        }

    private fun rounded(color: Int) =
        GradientDrawable().apply {
            cornerRadius = dp(14).toFloat()
            setColor(getColor(color))
        }

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()

    companion object {
        /** Same as the Reset button; for adb (`am start -a com.example.calendarapp.action.RESET`). */
        const val ACTION_RESET = "com.example.calendarapp.action.RESET"

        private val DAY = DateTimeFormatter.ofPattern("EEE, MMM d", Locale.US)

        /** "Today · Fri, Nov 27", "Tomorrow · …", "Fri, Nov 27"; a [date] that isn't YYYY-MM-DD is shown as is. */
        fun dayLabel(date: String, today: LocalDate): String {
            val day = runCatching { LocalDate.parse(date) }.getOrNull() ?: return date
            val prefix =
                when (day) {
                    today -> "Today · "
                    today.plusDays(1) -> "Tomorrow · "
                    today.minusDays(1) -> "Yesterday · "
                    else -> ""
                }
            return prefix + day.format(DAY)
        }

        /** "14:00" for `…T14:00:00`; anything else after the `T` is shown as is (nothing without a `T`). */
        fun timeLabel(datetime: String): String {
            val time = datetime.substringAfter('T', "")
            return if (Regex("\\d{2}:\\d{2}(:\\d{2})?").matches(time)) time.take(5) else time
        }
    }
}
