package com.frentesamsung.puentevoz.web

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.net.http.SslError
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.WindowInsets
import android.widget.FrameLayout
import android.webkit.PermissionRequest
import android.webkit.SslErrorHandler
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.window.OnBackInvokedDispatcher
import java.net.URLEncoder
import java.security.MessageDigest

/**
 * App PuenteVoz: muestra la web del servidor de PuenteVoz a pantalla completa, sin navegador.
 *
 * - La dirección, el token y la huella del certificado vienen de BuildConfig
 *   (scripts/certificado_lan.sh → android-webview/puentevoz.properties).
 * - Solo acepta el certificado propio del servidor cuya huella SHA-256 coincide.
 * - Solo carga páginas del servidor; los demás enlaces (p. ej. el portal municipal)
 *   se abren en el navegador del móvil.
 * - El micrófono solo se concede al servidor y tras el permiso de Android.
 * - No guarda historial ni caché al cerrarse.
 */
class MainActivity : Activity() {

    private lateinit var web: WebView
    private val servidor: Uri? = BuildConfig.SERVIDOR_URL.takeIf { it.isNotBlank() }?.let(Uri::parse)
    private var peticionMicrofono: PermissionRequest? = null

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Inspección con chrome://inspect solo en las compilaciones de prueba (debug).
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG)
        web = WebView(this).apply {
            setBackgroundColor(Color.parseColor("#F4F6F9"))
            settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                mediaPlaybackRequiresUserGesture = false
                allowFileAccess = false
                allowContentAccess = false
                setSupportMultipleWindows(false)
                cacheMode = WebSettings.LOAD_DEFAULT
                // La página muestra la versión de la APK junto al título (p. ej. «v0.1.0»).
                userAgentString = "$userAgentString PuenteVozApp/${BuildConfig.VERSION_NAME}"
            }
            webViewClient = Cliente()
            webChromeClient = Navegador()
        }
        // El WebView no respeta su relleno: se coloca en un contenedor con el color de la cabecera
        // de la web, que es el que se ve detrás de la barra de estado y la de navegación.
        val contenedor = FrameLayout(this).apply {
            setBackgroundColor(Color.parseColor("#0D253F"))
            addView(web, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT))
        }
        aplicarMargenesDelSistema(contenedor)
        setContentView(contenedor)
        registrarAtras()
        if (savedInstanceState == null || web.restoreState(savedInstanceState) == null) cargarInicio()
    }

    private fun cargarInicio() {
        if (servidor == null) {
            mostrarAviso("La app no está configurada.",
                "Ejecuta scripts/certificado_lan.sh en el portátil y vuelve a compilar la app.")
            return
        }
        val token = BuildConfig.SERVIDOR_TOKEN
        val url = if (token.isBlank()) servidor.toString()
        else "$servidor#t=${URLEncoder.encode(token, "UTF-8")}"
        web.loadUrl(url)
    }

    private fun esServidor(uri: Uri?): Boolean =
        uri != null && servidor != null && uri.scheme == "https" &&
            uri.host == servidor.host && uri.port == servidor.port

    private fun huellaSha256(error: SslError): String? {
        val certificado = error.certificate.x509Certificate ?: return null
        return MessageDigest.getInstance("SHA-256").digest(certificado.encoded)
            .joinToString("") { "%02X".format(it) }
    }

    private inner class Cliente : WebViewClient() {
        override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
            val esperada = BuildConfig.CERT_SHA256.uppercase()
            val recibida = huellaSha256(error)
            val valido = esServidor(Uri.parse(error.url)) && esperada.isNotEmpty() && recibida != null &&
                MessageDigest.isEqual(esperada.toByteArray(), recibida.toByteArray())
            if (valido) handler.proceed() else {
                handler.cancel()
                mostrarAviso("Conexión no segura.",
                    "El certificado del servidor no es el esperado. Regenera la configuración con " +
                        "scripts/certificado_lan.sh y vuelve a compilar la app.")
            }
        }

        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            val uri = request.url
            if (uri.scheme == "puentevoz" && uri.host == "reintentar") {
                cargarInicio()
                return true
            }
            if (esServidor(uri)) return false
            try {
                startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
            } catch (_: ActivityNotFoundException) {
            }
            return true
        }

        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
            if (request.isForMainFrame && esServidor(request.url)) {
                mostrarAviso("No se puede conectar con PuenteVoz.",
                    "Comprueba que el móvil está en la misma Wi-Fi que el portátil y que el servidor " +
                        "está arrancado (iniciar_servidor.sh, red local).")
            }
        }
    }

    private inner class Navegador : WebChromeClient() {
        override fun onPermissionRequest(request: PermissionRequest) {
            runOnUiThread {
                val audio = request.resources.contains(PermissionRequest.RESOURCE_AUDIO_CAPTURE)
                if (!audio || !esServidor(request.origin)) {
                    request.deny()
                } else if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                    request.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
                } else {
                    peticionMicrofono?.deny()
                    peticionMicrofono = request
                    requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), PERMISO_MICROFONO)
                }
            }
        }

        override fun onPermissionRequestCanceled(request: PermissionRequest) {
            if (peticionMicrofono === request) peticionMicrofono = null
        }
    }

    override fun onRequestPermissionsResult(codigo: Int, permisos: Array<out String>, resultados: IntArray) {
        super.onRequestPermissionsResult(codigo, permisos, resultados)
        if (codigo != PERMISO_MICROFONO) return
        val peticion = peticionMicrofono ?: return
        peticionMicrofono = null
        if (resultados.firstOrNull() == PackageManager.PERMISSION_GRANTED) {
            peticion.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
        } else {
            peticion.deny()
        }
    }

    private fun mostrarAviso(titulo: String, detalle: String) {
        val html = """
            <!doctype html><html lang="es"><head><meta charset="utf-8">
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <style>
              body{font-family:sans-serif;background:#f4f6f9;color:#1f3a5f;margin:0;padding:32px 20px;
                   display:flex;flex-direction:column;justify-content:center;min-height:80vh;text-align:center}
              h1{font-size:1.4rem} p{font-size:1.05rem;line-height:1.5}
              a{display:inline-block;margin-top:16px;padding:14px 28px;border-radius:12px;
                background:#1f3a5f;color:#fff;text-decoration:none;font-size:1.1rem}
            </style></head><body>
            <h1>${escapar(titulo)}</h1><p>${escapar(detalle)}</p>
            <p><a href="puentevoz://reintentar">Reintentar</a></p>
            </body></html>
        """.trimIndent()
        web.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null)
    }

    private fun escapar(texto: String) =
        texto.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    private fun aplicarMargenesDelSistema(vista: View) {
        vista.setOnApplyWindowInsetsListener { v, insets ->
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                val m = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime())
                v.setPadding(m.left, m.top, m.right, m.bottom)
            } else {
                @Suppress("DEPRECATION")
                v.setPadding(insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                    insets.systemWindowInsetRight, insets.systemWindowInsetBottom)
            }
            insets
        }
    }

    private fun registrarAtras() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) {
                if (web.canGoBack()) web.goBack() else finish()
            }
        }
    }

    @Deprecated("Solo se usa antes de Android 13")
    override fun onBackPressed() {
        if (web.canGoBack()) web.goBack() else @Suppress("DEPRECATION") super.onBackPressed()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        web.saveState(outState)
    }

    override fun onDestroy() {
        if (isFinishing) {
            web.clearCache(true)
            web.clearHistory()
            web.clearFormData()
        }
        web.destroy()
        super.onDestroy()
    }

    private companion object {
        const val PERMISO_MICROFONO = 1
    }
}
