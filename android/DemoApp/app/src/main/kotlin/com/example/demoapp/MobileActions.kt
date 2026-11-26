package com.example.demoapp

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.Settings

/** Turns the camera torch on or off. */
fun interface Torch {
    fun set(on: Boolean)
}

/** Behaviour behind the 7 Mobile Actions AppFunctions (see appfunctions/MobileActionsFunctions). */
class MobileActions(
    private val context: Context,
    private val store: RecordStore,
    private val torch: Torch,
) {
    fun createCalendarEvent(title: String, datetime: String): PendingIntent {
        store.add(Record.CalendarEvent(title, datetime))
        return recordsScreen(MainActivity.SECTION_CALENDAR)
    }

    fun sendEmail(to: String, subject: String, body: String?): PendingIntent {
        store.add(Record.Email(to, subject, body))
        return recordsScreen(MainActivity.SECTION_EMAIL)
    }

    fun createContact(firstName: String, lastName: String, phoneNumber: String?, email: String?): PendingIntent {
        store.add(Record.Contact(firstName, lastName, phoneNumber, email))
        return recordsScreen(MainActivity.SECTION_CONTACT)
    }

    fun showMap(query: String): PendingIntent {
        val intent = Intent(Intent.ACTION_VIEW, Uri.parse("geo:0,0?q=" + Uri.encode(query)))
        // With several map apps installed a bare geo: intent opens a chooser, not the map.
        val maps = Intent(intent).setPackage(GOOGLE_MAPS)
        if (context.packageManager.resolveActivity(maps, 0) != null) intent.setPackage(GOOGLE_MAPS)
        return activity(intent)
    }

    fun setFlashlight(on: Boolean): String {
        torch.set(on)
        return if (on) "Flashlight turned on." else "Flashlight turned off."
    }

    fun openWifiSettings(): PendingIntent = activity(Intent(Settings.ACTION_WIFI_SETTINGS))

    private fun recordsScreen(section: String): PendingIntent =
        activity(
            Intent(context, MainActivity::class.java)
                // Distinct data per section so the PendingIntents don't collapse into one.
                .setData(Uri.parse("demoapp://records/$section"))
                .putExtra(MainActivity.EXTRA_SECTION, section),
        )

    private fun activity(intent: Intent): PendingIntent =
        PendingIntent.getActivity(
            context,
            0,
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

    private companion object {
        const val GOOGLE_MAPS = "com.google.android.apps.maps"
    }
}
