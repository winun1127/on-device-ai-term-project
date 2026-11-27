plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.ksp)
}

android {
    namespace = "com.example.calendarapp"
    compileSdk = 37

    defaultConfig {
        applicationId = "com.example.calendarapp"
        minSdk = 36
        targetSdk = 37
        versionCode = 1
        versionName = "1.0"
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    testOptions {
        unitTests {
            isIncludeAndroidResources = true
            all {
                // Golden tool definitions from ticket 15, read in place (not copied).
                it.systemProperty(
                    "promptContract",
                    rootProject.file("../../contract/prompt_contract.json").absolutePath,
                )
            }
        }
    }
}

dependencies {
    implementation(libs.androidx.appfunctions)
    ksp(libs.androidx.appfunctions.compiler)
    // The generated service needs kotlinx-coroutines on the compile classpath.
    implementation(libs.kotlinx.coroutines.android)

    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
    testImplementation(libs.truth)
    testImplementation(libs.androidx.test.core)
}

ksp { arg("appfunctions:aggregateAppFunctions", "true") }
