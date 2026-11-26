package com.example.demoapp

import android.app.Application
import android.app.PendingIntent
import android.content.ComponentName
import android.content.Intent
import android.content.IntentFilter
import androidx.test.core.app.ApplicationProvider
import com.google.common.truth.Truth.assertThat
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf

@RunWith(RobolectricTestRunner::class)
class MobileActionsTest {
    private val context = ApplicationProvider.getApplicationContext<Application>()
    private val store = RecordStore(context)
    private val torchStates = mutableListOf<Boolean>()
    private val actions = MobileActions(context, store) { torchStates += it }

    private fun PendingIntent.intent(): Intent = shadowOf(this).savedIntent

    private fun assertOpensRecordsScreen(pi: PendingIntent, section: String) {
        assertThat(shadowOf(pi).isActivity).isTrue()
        val intent = pi.intent()
        assertThat(intent.component?.className).isEqualTo("com.example.demoapp.MainActivity")
        assertThat(intent.getStringExtra(MainActivity.EXTRA_SECTION)).isEqualTo(section)
    }

    @Test
    fun createCalendarEventRecordsItAndOpensTheCalendarSection() {
        val pi = actions.createCalendarEvent("Dentist", "2025-06-05T10:00:00")

        assertThat(store.all()).containsExactly(Record.CalendarEvent("Dentist", "2025-06-05T10:00:00"))
        assertOpensRecordsScreen(pi, "calendar")
    }

    @Test
    fun sendEmailRecordsItAndOpensTheEmailSection() {
        val pi = actions.sendEmail("a@b.com", "Hi", null)

        assertThat(store.all()).containsExactly(Record.Email("a@b.com", "Hi", null))
        assertOpensRecordsScreen(pi, "email")
    }

    @Test
    fun createContactRecordsItAndOpensTheContactSection() {
        val pi = actions.createContact("Jane", "Doe", "010-1234-5678", null)

        assertThat(store.all()).containsExactly(Record.Contact("Jane", "Doe", "010-1234-5678", null))
        assertOpensRecordsScreen(pi, "contact")
    }

    @Test
    fun resultIntentsForDifferentSectionsStayDistinct() {
        val calendar = actions.createCalendarEvent("A", "2025-06-05T10:00:00")
        val email = actions.sendEmail("a@b.com", "Hi", "x")

        assertThat(calendar.intent().getStringExtra(MainActivity.EXTRA_SECTION)).isEqualTo("calendar")
        assertThat(email.intent().getStringExtra(MainActivity.EXTRA_SECTION)).isEqualTo("email")
    }

    @Test
    fun showMapOpensAGeoSearchForTheQuery() {
        val pi = actions.showMap("Café Seoul, 1 Main St")

        assertThat(shadowOf(pi).isActivity).isTrue()
        assertThat(pi.intent().action).isEqualTo(Intent.ACTION_VIEW)
        assertThat(pi.intent().data.toString()).isEqualTo("geo:0,0?q=Caf%C3%A9%20Seoul%2C%201%20Main%20St")
        assertThat(pi.intent().`package`).isNull()
        assertThat(store.all()).isEmpty()
    }

    @Test
    fun showMapPrefersGoogleMapsWhenInstalled() {
        // Several map apps would otherwise show a chooser instead of the map.
        val maps = ComponentName("com.google.android.apps.maps", "com.google.android.maps.MapsActivity")
        shadowOf(context.packageManager).apply {
            addActivityIfNotPresent(maps)
            addIntentFilterForActivity(
                maps,
                IntentFilter(Intent.ACTION_VIEW).apply {
                    addCategory(Intent.CATEGORY_DEFAULT)
                    addDataScheme("geo")
                },
            )
        }

        val pi = actions.showMap("Seoul Station")

        assertThat(pi.intent().`package`).isEqualTo("com.google.android.apps.maps")
        assertThat(pi.intent().data.toString()).isEqualTo("geo:0,0?q=Seoul%20Station")
    }

    @Test
    fun openWifiSettingsOpensTheSystemWifiScreen() {
        val pi = actions.openWifiSettings()

        assertThat(shadowOf(pi).isActivity).isTrue()
        assertThat(pi.intent().action).isEqualTo(android.provider.Settings.ACTION_WIFI_SETTINGS)
    }

    @Test
    fun flashlightFunctionsDriveTheTorch() {
        actions.setFlashlight(on = true)
        actions.setFlashlight(on = false)

        assertThat(torchStates).containsExactly(true, false).inOrder()
        assertThat(store.all()).isEmpty()
    }
}
