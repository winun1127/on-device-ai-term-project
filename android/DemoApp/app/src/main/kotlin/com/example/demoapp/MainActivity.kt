package com.example.demoapp

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/**
 * Shows the saved calendar events, emails and contacts. The result PendingIntents of
 * create_calendar_event / send_email / create_contact open this screen with [EXTRA_SECTION].
 */
class MainActivity : Activity() {
    private lateinit var store: RecordStore
    private lateinit var content: LinearLayout

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = RecordStore(this)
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
            store.clear()
            intent = Intent(this, MainActivity::class.java)
        }
        val records = store.all()
        intent.getStringExtra(EXTRA_SECTION)?.let { section ->
            content.addView(text("Saved: ${SECTION_TITLES[section] ?: section}", size = 20f))
        }
        section(SECTION_CALENDAR, records.filterIsInstance<Record.CalendarEvent>().map { "${it.title} @ ${it.datetime}" })
        section(
            SECTION_EMAIL,
            records.filterIsInstance<Record.Email>().map { "To ${it.to}: ${it.subject}" + (it.body?.let { b -> "\n$b" } ?: "") },
        )
        section(
            SECTION_CONTACT,
            records.filterIsInstance<Record.Contact>().map { c ->
                listOfNotNull("${c.firstName} ${c.lastName}", c.phoneNumber, c.email).joinToString(" / ")
            },
        )
        content.addView(
            Button(this).apply {
                id = R.id.reset_button
                text = "Reset records"
                setOnClickListener {
                    store.clear()
                    render()
                }
            },
        )
    }

    private fun section(section: String, lines: List<String>) {
        content.addView(text("${SECTION_TITLES.getValue(section)} (${lines.size})", size = 18f))
        if (lines.isEmpty()) content.addView(text("None"))
        lines.forEach { content.addView(text("• $it")) }
    }

    private fun text(value: String, size: Float = 15f) =
        TextView(this).apply {
            text = value
            textSize = size
            setPadding(0, 8, 0, 8)
        }

    companion object {
        /** Same as the Reset button; for adb (`am start -a com.example.demoapp.action.RESET`). */
        const val ACTION_RESET = "com.example.demoapp.action.RESET"
        const val EXTRA_SECTION = "section"
        const val SECTION_CALENDAR = "calendar"
        const val SECTION_EMAIL = "email"
        const val SECTION_CONTACT = "contact"

        private val SECTION_TITLES =
            mapOf(SECTION_CALENDAR to "Calendar events", SECTION_EMAIL to "Emails", SECTION_CONTACT to "Contacts")
    }
}
