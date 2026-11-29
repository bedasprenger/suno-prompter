plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "de.beda.sunoprompter"
    compileSdk = 35

    defaultConfig {
        applicationId = "de.beda.sunoprompter"
        minSdk = 26
        targetSdk = 34
        // Wird in GitHub Actions hochgezählt, damit sich jede neue APK über die alte installieren lässt
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = "1.0." + (System.getenv("GITHUB_RUN_NUMBER") ?: "0")
    }

    signingConfigs {
        // Fester Schlüssel im Repository, damit Updates ohne Deinstallation funktionieren.
        // Die App wird nur privat installiert, nicht im Play Store veröffentlicht.
        create("fixed") {
            storeFile = file("signing.keystore")
            storePassword = "sunoprompter"
            keyAlias = "sunoprompter"
            keyPassword = "sunoprompter"
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("fixed")
        }
        debug {
            signingConfig = signingConfigs.getByName("fixed")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    testOptions {
        unitTests.isReturnDefaultValues = true
    }
}

dependencies {
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
}
