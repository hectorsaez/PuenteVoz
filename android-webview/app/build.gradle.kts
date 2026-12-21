import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
}

// Dirección inicial, token y huella de la clave del servidor, generados por
// scripts/certificado_lan.sh en android-webview/puentevoz.properties (no se versiona).
val servidor = Properties().apply {
    val fichero = rootProject.file("puentevoz.properties")
    if (fichero.isFile) fichero.inputStream().use { load(it) }
}
fun propiedad(nombre: String) = (servidor.getProperty(nombre) ?: "").replace("\\", "\\\\").replace("\"", "\\\"")

android {
    namespace = "com.frentesamsung.puentevoz.web"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        applicationId = "com.frentesamsung.puentevoz.web"
        minSdk = 29
        targetSdk = 37
        // Súbelos en cada APK que se reparta: versionCode +1 y versionName (se ve en la app como «v0.1.0»).
        versionCode = 7
        versionName = "0.2.8"
        buildConfigField("String", "SERVIDOR_URL", "\"${propiedad("puentevoz.url")}\"")
        buildConfigField("String", "SERVIDOR_TOKEN", "\"${propiedad("puentevoz.token")}\"")
        // Huella SHA-256 de la clave pública del servidor (no del certificado): no cambia con la IP.
        buildConfigField("String", "CLAVE_SHA256", "\"${propiedad("puentevoz.clave_sha256")}\"")
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    buildFeatures {
        buildConfig = true
    }
}
