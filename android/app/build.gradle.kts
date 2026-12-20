plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
    id("app.cash.paparazzi")
}

val ksFile = System.getenv("PSO_KEYSTORE_FILE")

android {
    namespace = "com.koubry.pistomporange"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.koubry.pistomporange"
        minSdk = 29
        targetSdk = 35
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = "1.0." + (System.getenv("GITHUB_RUN_NUMBER") ?: "0")
    }

    signingConfigs {
        if (ksFile != null) {
            create("release") {
                storeFile = file(ksFile)
                storePassword = System.getenv("PSO_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("PSO_KEY_ALIAS") ?: "pistomp"
                keyPassword = System.getenv("PSO_KEYSTORE_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = if (ksFile != null) signingConfigs.getByName("release") else signingConfigs.getByName("debug")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures { compose = true; buildConfig = true }
}

dependencies {
    val bom = platform("androidx.compose:compose-bom:2024.12.01")
    implementation(bom)
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("com.github.mwiede:jsch:2.28.9")  // developer terminal (SSH)
    implementation("com.google.android.gms:play-services-code-scanner:16.1.0")  // Wi-Fi codes (Google Play services draws the camera)
    implementation("androidx.fragment:fragment:1.8.5")  // the code scanner brings an old Fragment; the permission requests need 1.3+

    // Screen snapshots (Paparazzi, ScreensTest). The lane check is in :chaintest.
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.9.0")
}

tasks.withType<Test>().configureEach {
    testLogging { events("failed"); showStandardStreams = providers.gradleProperty("verbose").isPresent }
}
