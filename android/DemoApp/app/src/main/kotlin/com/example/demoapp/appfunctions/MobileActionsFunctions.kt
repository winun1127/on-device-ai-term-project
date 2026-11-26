@file:Suppress("FunctionName", "LocalVariableName", "ktlint")

package com.example.demoapp.appfunctions

import android.app.PendingIntent
import androidx.appfunctions.AppFunctionDeclaration
import androidx.appfunctions.AppFunctionService
import androidx.appfunctions.AppFunctionServiceEntryPoint
import com.example.demoapp.CameraTorch
import com.example.demoapp.MobileActions
import com.example.demoapp.RecordStore

/**
 * The 7 Mobile Actions functions (ADR-0003). Function names, parameter names, KDoc descriptions
 * and required/optional parameters mirror the golden tools in contract/prompt_contract.json
 * exactly (checked by FunctionSchemaGoldenTest), hence the snake_case names.
 *
 * The compiler generates the concrete `DemoAppFunctionService` registered in the manifest.
 */
@AppFunctionServiceEntryPoint(
    serviceName = "DemoAppFunctionService",
    appFunctionXmlFileName = "demo_app_function_service",
)
abstract class MobileActionsFunctions : AppFunctionService() {
    private val actions by lazy { MobileActions(this, RecordStore(this), CameraTorch(this)) }

    /**
     * Creates a new calendar event.
     *
     * @param title The title of the event.
     * @param datetime The date and time of the event in the format YYYY-MM-DDTHH:MM:SS.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun create_calendar_event(
        title: String,
        datetime: String,
    ): PendingIntent = actions.createCalendarEvent(title, datetime)

    /**
     * Sends an email.
     *
     * @param to The email address of the recipient.
     * @param subject The subject of the email.
     * @param body The body of the email.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun send_email(
        to: String,
        subject: String,
        body: String? = null,
    ): PendingIntent = actions.sendEmail(to, subject, body)

    /**
     * Creates a contact in the phone's contact list.
     *
     * @param first_name The first name of the contact.
     * @param last_name The last name of the contact.
     * @param phone_number The phone number of the contact.
     * @param email The email address of the contact.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun create_contact(
        first_name: String,
        last_name: String,
        phone_number: String? = null,
        email: String? = null,
    ): PendingIntent = actions.createContact(first_name, last_name, phone_number, email)

    /**
     * Shows a location on the map.
     *
     * @param query The location to search for. May be the name of a place, a business, or an address.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun show_map(query: String): PendingIntent = actions.showMap(query)

    /**
     * Turns the flashlight on.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun turn_on_flashlight(): String = actions.setFlashlight(on = true)

    /**
     * Turns the flashlight off.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun turn_off_flashlight(): String = actions.setFlashlight(on = false)

    /**
     * Opens the Wi-Fi settings.
     */
    @AppFunctionDeclaration(isDescribedByKDoc = true)
    suspend fun open_wifi_settings(): PendingIntent = actions.openWifiSettings()
}
