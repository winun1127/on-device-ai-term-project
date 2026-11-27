package com.example.todoapp

import android.app.Activity
import android.content.Intent
import android.graphics.Paint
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

/** The task list. The PendingIntents of create/update/complete/delete_task open this screen. */
class MainActivity : Activity() {
    private lateinit var store: TaskStore
    private lateinit var content: LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = TaskStore(this)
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
        val (done, open) = store.all().partition { it.completed }
        content.addView(text("Tasks", 28f, R.color.text_primary, bold = true))
        content.addView(text("${open.size} open · ${done.size} done", 14f, R.color.text_secondary))
        section("To do (${open.size})", open)
        section("Done (${done.size})", done)
        content.addView(
            Button(this).apply {
                id = R.id.reset_button
                text = "Reset to sample tasks"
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

    private fun section(title: String, tasks: List<Task>) {
        content.addView(
            text(title, 13f, R.color.accent, bold = true).apply {
                isAllCaps = true
                letterSpacing = 0.06f
                setPadding(dp(4), dp(24), 0, dp(8))
            },
        )
        if (tasks.isEmpty()) content.addView(text("None", 15f, R.color.text_secondary).apply { setPadding(dp(4), 0, 0, 0) })
        tasks.forEach { content.addView(taskRow(it)) }
    }

    private fun taskRow(task: Task): View =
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
                text(if (task.completed) "✓" else "○", 18f, if (task.completed) R.color.accent else R.color.text_secondary, bold = true).apply {
                    minWidth = dp(32)
                },
            )
            addView(
                text(task.title, 16f, if (task.completed) R.color.text_secondary else R.color.text_primary).apply {
                    if (task.completed) paintFlags = paintFlags or Paint.STRIKE_THRU_TEXT_FLAG
                    layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                },
            )
            task.dueDate?.let { due ->
                val overdue = !task.completed && isOverdue(due, LocalDate.now())
                addView(
                    text(dueLabel(due, LocalDate.now()), 12f, if (overdue) R.color.danger else R.color.accent, bold = true).apply {
                        background = rounded(if (overdue) R.color.danger_soft else R.color.accent_soft, radius = 10)
                        setPadding(dp(10), dp(4), dp(10), dp(4))
                        if (task.completed) alpha = 0.6f
                    },
                )
            }
        }

    private fun text(value: String, size: Float, color: Int, bold: Boolean = false) =
        TextView(this).apply {
            text = value
            textSize = size
            setTextColor(getColor(color))
            if (bold) setTypeface(typeface, Typeface.BOLD)
        }

    private fun rounded(color: Int, radius: Int = 14) =
        GradientDrawable().apply {
            cornerRadius = dp(radius).toFloat()
            setColor(getColor(color))
        }

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()

    companion object {
        /** Same as the Reset button; for adb (`am start -a com.example.todoapp.action.RESET -n com.example.todoapp/.MainActivity`). */
        const val ACTION_RESET = "com.example.todoapp.action.RESET"

        private val DAY = DateTimeFormatter.ofPattern("MMM d", Locale.US)

        /** "Today", "Tomorrow", "Yesterday" or "Dec 3"; a [due] date that isn't YYYY-MM-DD is shown as is. */
        fun dueLabel(due: String, today: LocalDate): String {
            val day = runCatching { LocalDate.parse(due) }.getOrNull() ?: return due
            return when (day) {
                today -> "Today"
                today.plusDays(1) -> "Tomorrow"
                today.minusDays(1) -> "Yesterday"
                else -> day.format(DAY)
            }
        }

        fun isOverdue(due: String, today: LocalDate) = runCatching { LocalDate.parse(due) < today }.getOrDefault(false)
    }
}
