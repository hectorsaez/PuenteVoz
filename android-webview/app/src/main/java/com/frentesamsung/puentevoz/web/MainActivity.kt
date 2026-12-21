package com.frentesamsung.puentevoz.web

import org.json.JSONObject
import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.ContentValues
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import android.net.Uri
import android.net.http.SslError
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.util.Base64
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.WindowInsets
import android.widget.Button
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.SslErrorHandler
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.window.OnBackInvokedDispatcher
import java.net.URL
import java.net.URLEncoder
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.Executors
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

/**
 * App PuenteVoz: muestra la web del servidor de PuenteVoz a pantalla completa, sin navegador.
 *
 * - El token y la huella de la clave del servidor vienen de BuildConfig
 *   (scripts/certificado_lan.sh → android-webview/puentevoz.properties).
 * - No depende de la IP: prueba la última dirección que funcionó y la de la compilación, busca el
 *   servidor en la red local (mDNS, servicio «_puentevoz._tcp») y, si no lo encuentra, deja escribir
 *   la dirección que muestra el portátil.
 * - Solo acepta un servidor cuya clave pública tenga la huella SHA-256 esperada (aunque cambie el
 *   certificado o la IP); antes de enviar el token comprueba esa clave.
 * - Solo carga páginas del servidor; los demás enlaces (p. ej. el portal municipal)
 *   se abren en el navegador del móvil.
 * - El micrófono solo se concede al servidor y tras el permiso de Android.
 * - No guarda historial ni caché al cerrarse.
 */
class MainActivity : Activity() {

    private lateinit var web: WebView
    private lateinit var raiz: FrameLayout
    private var interno: WebView? = null      // navegador dentro de la app (pasarela, páginas externas)
    private var vistaInterna: View? = null
    // Página de butacas del cine cerrada con «Cerrar»: se guarda oculta (con las butacas elegidas) hasta que
    // la persona dice «ya he elegido las butacas» y PuenteVoz la vuelve a abrir para seguir a «Confirmar».
    @Volatile private var compraCine: Pair<WebView, View>? = null
    private var servidor: Uri? = null
    private var peticionMicrofono: PermissionRequest? = null
    private var eleccionPdf: ValueCallback<Array<Uri>>? = null  // «Añadir una entrada que ya tengo»
    private val hilos = Executors.newCachedThreadPool()
    private val principal = Handler(Looper.getMainLooper())
    private var busqueda = 0              // cada búsqueda nueva invalida los resultados de la anterior
    private var descubrimiento: NsdManager.DiscoveryListener? = null
    private val preferencias by lazy { getSharedPreferences("servidor", MODE_PRIVATE) }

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
            // El WebView no muestra PDF: la entrada comprada se descarga y se abre con el visor del sistema.
            setDownloadListener { url, _, _, tipo, _ -> descargarEntrada(url, tipo) }
            // «Mis entradas» guarda el PDF en el almacenamiento de la web; para abrirlo se lo pasa a la app.
            addJavascriptInterface(PuenteApp(), "PuenteVozApp")
        }
        // El WebView no respeta su relleno: se coloca en un contenedor con el color de la cabecera
        // de la web, que es el que se ve detrás de la barra de estado y la de navegación.
        raiz = FrameLayout(this).apply {
            setBackgroundColor(Color.parseColor("#0D253F"))
            addView(web, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT))
        }
        aplicarMargenesDelSistema(raiz)
        setContentView(raiz)
        registrarAtras()
        servidor = savedInstanceState?.getString("servidor")?.let(Uri::parse)
        if (savedInstanceState == null || servidor == null || web.restoreState(savedInstanceState) == null) {
            servidor = null
            cargarInicio()
        }
    }

    // --- Encontrar el servidor -------------------------------------------------------------------

    private fun cargarInicio() {
        if (BuildConfig.CLAVE_SHA256.isBlank()) {
            mostrarAviso("La app no está configurada.",
                "Ejecuta scripts/certificado_lan.sh en el portátil y vuelve a compilar la app.")
            return
        }
        val id = ++busqueda
        pararDescubrimiento()
        mostrarAviso("Buscando PuenteVoz…", "Un momento, estoy buscando el portátil en esta Wi-Fi.",
            boton = false)
        val conocidas = listOfNotNull(preferencias.getString("ultima", null),
            BuildConfig.SERVIDOR_URL.takeIf { it.isNotBlank() }).distinct()
        hilos.execute { conocidas.forEach { probar(id, it) } }
        buscarEnLaRed(id)
        principal.postDelayed({ if (id == busqueda && servidor == null) pedirDireccion(null) }, ESPERA_MS)
    }

    /** Si la dirección responde con la clave esperada, se usa (solo la primera que llegue). */
    private fun probar(id: Int, url: String) {
        if (!responde(url)) return
        principal.post { if (id == busqueda && servidor == null) usar(url) }
    }

    private fun usar(url: String) {
        busqueda++
        pararDescubrimiento()
        val uri = Uri.parse(url)
        servidor = uri
        preferencias.edit().putString("ultima", url).apply()
        val token = BuildConfig.SERVIDOR_TOKEN
        web.loadUrl(if (token.isBlank()) url else "$url#t=${URLEncoder.encode(token, "UTF-8")}")
    }

    /** GET /api/salud solo si el servidor presenta la clave esperada; sin token. */
    private fun responde(url: String): Boolean = try {
        val contexto = SSLContext.getInstance("TLS").apply { init(null, arrayOf(ConfiaEnLaClave()), null) }
        val conexion = (URL(url.trimEnd('/') + "/api/salud").openConnection() as HttpsURLConnection).apply {
            sslSocketFactory = contexto.socketFactory
            hostnameVerifier = javax.net.ssl.HostnameVerifier { _, _ -> true } // la identidad la da la clave
            connectTimeout = 2500
            readTimeout = 3000
        }
        try { conexion.responseCode == 200 } finally { conexion.disconnect() }
    } catch (_: Exception) {
        false
    }

    private fun buscarEnLaRed(id: Int) {
        val nsd = getSystemService(NSD_SERVICE) as NsdManager
        val oyente = object : NsdManager.DiscoveryListener {
            override fun onServiceFound(info: NsdServiceInfo) {
                if (id == busqueda) resolver(nsd, info, id)
            }
            override fun onDiscoveryStarted(tipo: String) {}
            override fun onDiscoveryStopped(tipo: String) {}
            override fun onServiceLost(info: NsdServiceInfo) {}
            override fun onStartDiscoveryFailed(tipo: String, codigo: Int) {}
            override fun onStopDiscoveryFailed(tipo: String, codigo: Int) {}
        }
        descubrimiento = oyente
        try {
            nsd.discoverServices(SERVICIO, NsdManager.PROTOCOL_DNS_SD, oyente)
        } catch (_: Exception) {
            descubrimiento = null
        }
    }

    @Suppress("DEPRECATION") // resolveService sigue funcionando y cubre desde Android 10
    private fun resolver(nsd: NsdManager, info: NsdServiceInfo, id: Int) {
        nsd.resolveService(info, object : NsdManager.ResolveListener {
            override fun onServiceResolved(resuelto: NsdServiceInfo) {
                val ip = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE)
                    resuelto.hostAddresses.firstOrNull { it is java.net.Inet4Address }?.hostAddress
                else resuelto.host?.hostAddress
                if (ip != null) hilos.execute { probar(id, "https://$ip:${resuelto.port}/") }
            }
            override fun onResolveFailed(info: NsdServiceInfo, codigo: Int) {
                // Solo se resuelve uno a la vez: si estaba ocupado, se reintenta.
                if (codigo == NsdManager.FAILURE_ALREADY_ACTIVE && id == busqueda)
                    principal.postDelayed({ resolver(nsd, info, id) }, 300)
            }
        })
    }

    private fun pararDescubrimiento() {
        val oyente = descubrimiento ?: return
        descubrimiento = null
        try {
            (getSystemService(NSD_SERVICE) as NsdManager).stopServiceDiscovery(oyente)
        } catch (_: Exception) {
        }
    }

    /** Pantalla para escribir la dirección que muestra el portátil al arrancar el servidor. */
    private fun pedirDireccion(error: String?) {
        val anterior = Uri.parse(preferencias.getString("ultima", null) ?: BuildConfig.SERVIDOR_URL).host ?: ""
        val html = """
            <!doctype html><html lang="es"><head><meta charset="utf-8">
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <style>
              body{font-family:sans-serif;background:#f4f6f9;color:#1f3a5f;margin:0;padding:32px 20px;text-align:center}
              h1{font-size:1.4rem} p{font-size:1.1rem;line-height:1.5}
              input{font-size:1.6rem;padding:12px;width:100%;max-width:360px;box-sizing:border-box;
                    border:2px solid #1f3a5f;border-radius:12px;text-align:center}
              button,a{display:inline-block;margin-top:16px;padding:14px 28px;border-radius:12px;border:0;
                       background:#1f3a5f;color:#fff;text-decoration:none;font-size:1.15rem}
              a{background:#e3e9f1;color:#1f3a5f} .error{color:#b3261e;font-weight:bold}
            </style></head><body>
            <h1>No encuentro PuenteVoz en esta Wi-Fi</h1>
            <p>Comprueba que el portátil está encendido y en la misma Wi-Fi.
               Al arrancar el servidor, el portátil muestra una dirección «En el móvil: https://…».
               Escribe aquí los números de esa dirección.</p>
            ${if (error != null) "<p class=\"error\">${escapar(error)}</p>" else ""}
            <form onsubmit="location.href='puentevoz://direccion?d='+encodeURIComponent(document.getElementById('d').value);return false">
              <input id="d" inputmode="decimal" autocomplete="off" placeholder="192.168.1.20" value="${escapar(anterior)}">
              <br><button type="submit">Conectar</button>
            </form>
            <p><a href="puentevoz://reintentar">Buscar otra vez</a></p>
            </body></html>
        """.trimIndent()
        web.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null)
    }

    private fun conectarA(escrito: String) {
        val texto = escrito.trim().removePrefix("https://").removePrefix("http://").substringBefore('/').substringBefore('#')
        if (texto.isEmpty()) return pedirDireccion("Escribe la dirección, por ejemplo 192.168.1.20.")
        val url = "https://" + (if (':' in texto) texto else "$texto:$PUERTO") + "/"
        val id = ++busqueda
        pararDescubrimiento()
        mostrarAviso("Conectando…", "Probando $texto.", boton = false)
        hilos.execute {
            val ok = responde(url)
            principal.post {
                if (id != busqueda) return@post
                if (ok) usar(url) else pedirDireccion("No responde PuenteVoz en $texto. Revisa los números.")
            }
        }
    }

    // --- Entrada en PDF (compra de entradas) ------------------------------------------------------

    /** Baja la entrada por la conexión que comprueba la clave del servidor (solo del servidor y solo PDF),
     *  la guarda en Descargas y la abre con el visor de PDF del sistema. */
    private fun descargarEntrada(url: String, tipo: String?) {
        if (!esServidor(Uri.parse(url)) || tipo?.startsWith("application/pdf") == false) return
        Toast.makeText(this, "Descargando la entrada…", Toast.LENGTH_SHORT).show()
        hilos.execute {
            val pdf = try {
                val contexto = SSLContext.getInstance("TLS").apply { init(null, arrayOf(ConfiaEnLaClave()), null) }
                val conexion = (URL(url).openConnection() as HttpsURLConnection).apply {
                    sslSocketFactory = contexto.socketFactory
                    hostnameVerifier = javax.net.ssl.HostnameVerifier { _, _ -> true } // la identidad la da la clave
                    connectTimeout = 5000
                    readTimeout = 15000
                }
                try {
                    if (conexion.responseCode == 200 && conexion.contentType?.startsWith("application/pdf") == true)
                        conexion.inputStream.use { it.readBytes() }.takeIf { it.size <= MAXIMO_PDF }
                    else null
                } finally {
                    conexion.disconnect()
                }
            } catch (_: Exception) {
                null
            }
            val localizador = Regex("SIM\\d{9}").find(url)?.value
            val guardada = pdf?.let { guardarEnDescargas(it, nombrePdf(localizador)) }
            principal.post {
                if (guardada == null) {
                    Toast.makeText(this, "No he podido descargar la entrada. Pide a PuenteVoz el enlace otra vez.",
                        Toast.LENGTH_LONG).show()
                } else {
                    abrirPdf(guardada)
                }
            }
        }
    }

    /** «Entrada PuenteVoz SIM000000001.pdf»: con el localizador, la misma entrada no se repite en Descargas
     *  y se puede borrar cuando «Mis entradas» la quita (3 días después del evento). */
    private fun nombrePdf(localizador: String?): String =
        if (localizador != null && LOCALIZADOR.matches(localizador)) "Entrada PuenteVoz $localizador.pdf"
        else "Entrada PuenteVoz " + SimpleDateFormat("yyyy-MM-dd HH.mm", Locale("es", "ES")).format(Date()) + ".pdf"

    /** Solo encuentra lo que guardó esta app (Android no deja ver los archivos de otras sin permiso). */
    private fun buscarEnDescargas(nombre: String): Uri? = try {
        contentResolver.query(MediaStore.Downloads.EXTERNAL_CONTENT_URI, arrayOf(MediaStore.Downloads._ID),
            "${MediaStore.Downloads.DISPLAY_NAME} = ?", arrayOf(nombre), null)?.use { fila ->
            if (fila.moveToFirst()) android.content.ContentUris.withAppendedId(
                MediaStore.Downloads.EXTERNAL_CONTENT_URI, fila.getLong(0)) else null
        }
    } catch (_: Exception) {
        null
    }

    private fun guardarEnDescargas(pdf: ByteArray, nombre: String): Uri? = try {
        buscarEnDescargas(nombre)?.also { existente ->
            contentResolver.openOutputStream(existente, "wt")?.use { it.write(pdf) }
        } ?: run {
        val valores = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, nombre)
            put(MediaStore.Downloads.MIME_TYPE, "application/pdf")
            put(MediaStore.Downloads.IS_PENDING, 1)
        }
        contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, valores)?.also { destino ->
            contentResolver.openOutputStream(destino)?.use { it.write(pdf) }
            valores.clear()
            valores.put(MediaStore.Downloads.IS_PENDING, 0)
            contentResolver.update(destino, valores, null, null)
        }
        }
    } catch (_: Exception) {
        null
    }

    // --- Entrada del cine ---------------------------------------------------------------------------------
    // La página final de reservaentradas.com no da PDF: la entrada es la página (QR + localizador). Al llegar a
    // ella, la app hace un PDF propio con el resumen y el QR, lo guarda en Descargas y lo pasa a «Mis entradas».
    // Todo queda en el dispositivo; nada va al servidor de PuenteVoz.
    private var entradaCineGuardada: String? = null

    private fun guardarEntradaCine(navegador: WebView, intento: Int = 0) {
        navegador.evaluateJavascript(LEER_ENTRADA_CINE) { crudo ->
            val datos = try { JSONObject(JSONObject("{\"v\":$crudo}").getString("v")) } catch (_: Exception) { null }
            val localizador = datos?.optString("localizador").orEmpty()
            val qr = datos?.optString("qr").orEmpty()
            if (datos == null || !LOCALIZADOR.matches(localizador) || !qr.startsWith("data:image/png;base64,")) {
                // El QR se dibuja tras cargar: se reintenta unos segundos.
                if (intento < 8) principal.postDelayed({ guardarEntradaCine(navegador, intento + 1) }, 1000)
                return@evaluateJavascript
            }
            if (entradaCineGuardada == localizador) return@evaluateJavascript
            entradaCineGuardada = localizador
            hilos.execute {
                val pdf = try { pdfEntradaCine(datos) } catch (_: Exception) { null }
                val guardada = pdf?.let { guardarEnDescargas(it, nombrePdf(localizador)) }
                principal.post {
                    if (pdf == null) {
                        entradaCineGuardada = null
                        Toast.makeText(this, "No he podido guardar la entrada. Pulsa «Enviar por email» en la página.",
                            Toast.LENGTH_LONG).show()
                        return@post
                    }
                    Toast.makeText(this, if (guardada != null) "Entrada guardada en «Mis entradas» y en Descargas."
                        else "Entrada guardada en «Mis entradas».", Toast.LENGTH_LONG).show()
                    val ficha = JSONObject().apply {
                        put("localizador", localizador)
                        put("nombre", datos.optString("titulo"))
                        put("fecha", datos.optString("fecha"))
                        put("hora", datos.optString("hora"))
                        put("sede", datos.optString("cine"))
                        put("entradas", listOf(datos.optString("entradas"), datos.optString("sala"))
                            .filter { it.isNotBlank() }.joinToString(" · "))
                    }
                    if (esServidor(Uri.parse(web.url))) {
                        web.evaluateJavascript("window.guardarEntradaCine && guardarEntradaCine($ficha, " +
                            "${JSONObject.quote(Base64.encodeToString(pdf, Base64.NO_WRAP))})", null)
                    }
                }
            }
        }
    }

    /** PDF A4 de la entrada: cine, película, día, hora, sala, el QR grande y el localizador. */
    private fun pdfEntradaCine(d: JSONObject): ByteArray {
        val qrBytes = Base64.decode(d.getString("qr").substringAfter(","), Base64.DEFAULT)
        val qr = BitmapFactory.decodeByteArray(qrBytes, 0, qrBytes.size) ?: error("QR ilegible")
        val documento = PdfDocument()
        val pagina = documento.startPage(PdfDocument.PageInfo.Builder(595, 842, 1).create())
        val lienzo = pagina.canvas
        val texto = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.BLACK }
        var y = 70f
        fun linea(valor: String, tam: Float, negrita: Boolean = false, hueco: Float = 1.6f) {
            if (valor.isBlank()) return
            texto.textSize = tam
            texto.typeface = if (negrita) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
            lienzo.drawText(valor, 50f, y, texto)
            y += tam * hueco
        }
        linea("Entrada de cine", 14f)
        linea(d.optString("titulo"), 28f, negrita = true)
        linea(d.optString("cine"), 18f)
        linea(d.optString("direccion"), 14f)
        linea(listOf(d.optString("fecha_texto"), d.optString("hora")).filter { it.isNotBlank() }.joinToString(" · "), 20f, negrita = true)
        linea(listOf(d.optString("sala"), d.optString("entradas")).filter { it.isNotBlank() }.joinToString(" · "), 18f)
        y += 10f
        val lado = 300
        val izquierda = (595 - lado) / 2
        lienzo.drawBitmap(qr, null, Rect(izquierda, y.toInt(), izquierda + lado, y.toInt() + lado), Paint())
        y += lado + 40f
        linea("Localizador: ${d.optString("localizador")}", 22f, negrita = true)
        linea("Enseña este código QR en la entrada del cine.", 14f, hueco = 1.4f)
        linea("Si no se lee, en taquilla te imprimen la entrada con el localizador.", 14f)
        documento.finishPage(pagina)
        val salida = java.io.ByteArrayOutputStream()
        documento.writeTo(salida)
        documento.close()
        return salida.toByteArray()
    }

    /** Lo que la web de PuenteVoz puede pedir a la app. Solo se atiende si la página es la del servidor. */
    private inner class PuenteApp {
        @JavascriptInterface
        fun abrirPdf(base64: String, localizador: String) {
            if (!LOCALIZADOR.matches(localizador) || base64.length > MAXIMO_PDF * 4 / 3 + 4) return
            principal.post {
                if (!esServidor(Uri.parse(web.url))) return@post
                hilos.execute {
                    val pdf = try { Base64.decode(base64, Base64.DEFAULT) } catch (_: IllegalArgumentException) { null }
                    val valido = pdf != null && pdf.size <= MAXIMO_PDF && String(pdf, 0, minOf(4, pdf.size)) == "%PDF"
                    val guardada = if (valido) guardarEnDescargas(pdf!!, nombrePdf(localizador)) else null
                    principal.post {
                        if (guardada != null) abrirPdf(guardada)
                        else Toast.makeText(this@MainActivity, "No he podido abrir la entrada.", Toast.LENGTH_LONG).show()
                    }
                }
            }
        }

        /** «Ya he elegido las butacas»: vuelve a abrir la página del cine guardada y pulsa «Comprar entradas»
         *  (lleva a «Confirmar»; no paga). false si no hay ninguna guardada. */
        @JavascriptInterface
        fun continuarCompraCine(): Boolean {
            if (compraCine == null) return false
            principal.post { if (esServidor(Uri.parse(web.url))) reabrirCompraCine() }
            return true
        }

        /** Igual, pero sin enseñar la página: pasa a «Confirmar» detrás de la conversación mientras PuenteVoz
         *  pide el correo. Si no hay butacas elegidas, enseña el plano. false si no hay página guardada. */
        @JavascriptInterface
        fun avanzarCompraCine(): Boolean {
            if (compraCine == null) return false
            principal.post { if (esServidor(Uri.parse(web.url))) avanzarCompraCineOculta() }
            return true
        }

        /** En «Confirmar» del cine: escribe el correo confirmado por voz y, solo si la persona ha aceptado las
         *  condiciones, marca las dos casillas obligatorias (nunca la de publicidad) y pulsa «Comprar entradas»,
         *  que lleva a la pasarela del banco. Pagar lo hace la persona. false si no hay página guardada. */
        @JavascriptInterface
        fun rellenarCompraCine(correo: String, aceptar: Boolean): Boolean {
            if (compraCine == null) return false
            val valido = correo.isEmpty() || (correo.length <= 254 && CORREO.matches(correo))
            principal.post {
                if (!esServidor(Uri.parse(web.url))) return@post
                val navegador = compraCine?.first ?: return@post
                reabrirCompraCine(pulsar = false)
                if (valido && navegador.url?.let { esCompraCine(it) } == true) {
                    navegador.evaluateJavascript(
                        "($RELLENAR_CONFIRMAR)(${JSONObject.quote(correo)}, ${aceptar && correo.isNotEmpty()})", null)
                }
            }
            return true
        }

        @JavascriptInterface
        fun borrarPdf(localizador: String) {
            if (!LOCALIZADOR.matches(localizador)) return
            principal.post {
                if (!esServidor(Uri.parse(web.url))) return@post
                hilos.execute {
                    try {
                        buscarEnDescargas(nombrePdf(localizador))?.let { contentResolver.delete(it, null, null) }
                    } catch (_: Exception) {
                    }
                }
            }
        }
    }

    private fun abrirPdf(destino: Uri) {
        val ver = Intent(Intent.ACTION_VIEW).setDataAndType(destino, "application/pdf")
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        try {
            startActivity(ver)
        } catch (_: ActivityNotFoundException) {
            Toast.makeText(this, "La entrada está guardada en Descargas.", Toast.LENGTH_LONG).show()
        }
    }

    // Enlaces de un solo uso del servidor que se abren encima de la conversación: el clon de museos (pasarela y
    // entrada) y la pasarela de pago de la web real de museos (envía al banco el pedido preparado).
    private fun enlaceDePago(uri: Uri): Boolean =
        uri.path?.let { it.startsWith("/clon-museos/") || it.startsWith("/pasarela-museos/") } == true

    private fun esServidor(uri: Uri?): Boolean {
        val actual = servidor ?: return false
        return uri != null && uri.scheme == "https" && uri.host == actual.host && uri.port == actual.port
    }

    private fun claveEsperada(certificado: X509Certificate?): Boolean {
        val esperada = BuildConfig.CLAVE_SHA256.uppercase()
        if (certificado == null || esperada.isEmpty()) return false
        val recibida = MessageDigest.getInstance("SHA-256").digest(certificado.publicKey.encoded)
            .joinToString("") { "%02X".format(it) }
        return MessageDigest.isEqual(esperada.toByteArray(), recibida.toByteArray())
    }

    /** Confía solo en el servidor con la clave esperada (para comprobar direcciones antes de usarlas). */
    private inner class ConfiaEnLaClave : X509TrustManager {
        override fun checkServerTrusted(cadena: Array<out X509Certificate>, tipo: String) {
            if (!claveEsperada(cadena.firstOrNull())) throw CertificateException("Clave no esperada")
        }
        override fun checkClientTrusted(cadena: Array<out X509Certificate>, tipo: String) =
            throw CertificateException("Sin certificados de cliente")
        override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
    }

    private inner class Cliente : WebViewClient() {
        override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
            val valido = esServidor(Uri.parse(error.url)) && claveEsperada(error.certificate.x509Certificate)
            if (valido) handler.proceed() else {
                handler.cancel()
                mostrarAviso("Conexión no segura.",
                    "Ese servidor no tiene la clave de PuenteVoz. Si se cambió la clave en el portátil " +
                        "(certificado_lan.sh --clave-nueva), hay que volver a compilar la app.")
            }
        }

        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            val uri = request.url
            if (uri.scheme == "puentevoz" && uri.host == "reintentar") {
                servidor = null
                cargarInicio()
                return true
            }
            if (uri.scheme == "puentevoz" && uri.host == "direccion") {
                conectarA(uri.getQueryParameter("d") ?: "")
                return true
            }
            // La pasarela y la entrada del clon, y las páginas externas, se abren encima de la conversación
            // (como Instagram o X): al cerrarlas se vuelve a PuenteVoz tal como estaba.
            if (esServidor(uri) && enlaceDePago(uri)) {
                abrirInterno(uri.toString())
                return true
            }
            if (esServidor(uri)) return false
            if (uri.scheme == "https" || uri.scheme == "http") {
                abrirInterno(uri.toString())
                return true
            }
            abrirFuera(uri)
            return true
        }

        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
            if (request.isForMainFrame && esServidor(request.url)) {
                // Se ha perdido el servidor (p. ej. ha cambiado la red): se vuelve a buscar.
                servidor = null
                cargarInicio()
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

        // «Mis entradas» → «Añadir una entrada que ya tengo»: el selector del sistema, solo PDF y solo para la
        // página de PuenteVoz. El archivo lo lee la web y lo guarda en este dispositivo; no va al servidor.
        override fun onShowFileChooser(vista: WebView, respuesta: ValueCallback<Array<Uri>>,
                                       opciones: FileChooserParams): Boolean {
            if (vista !== web || !esServidor(vista.url?.let(Uri::parse))) return false
            eleccionPdf?.onReceiveValue(null)
            eleccionPdf = respuesta
            val elegir = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                addCategory(Intent.CATEGORY_OPENABLE)
                type = "application/pdf"
            }
            return try {
                @Suppress("DEPRECATION")
                startActivityForResult(elegir, ELEGIR_PDF)
                true
            } catch (_: ActivityNotFoundException) {
                eleccionPdf = null
                respuesta.onReceiveValue(null)
                Toast.makeText(this@MainActivity, "No hay ninguna app para elegir archivos.", Toast.LENGTH_LONG).show()
                true
            }
        }
    }

    @Deprecated("Solo para el selector de archivos del WebView")
    override fun onActivityResult(codigo: Int, resultado: Int, datos: Intent?) {
        @Suppress("DEPRECATION")
        super.onActivityResult(codigo, resultado, datos)
        if (codigo != ELEGIR_PDF) return
        eleccionPdf?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultado, datos))
        eleccionPdf = null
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

    private fun mostrarAviso(titulo: String, detalle: String, boton: Boolean = true) {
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
            ${if (boton) "<p><a href=\"puentevoz://reintentar\">Reintentar</a></p>" else ""}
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
                if (!atrasInterno()) { if (web.canGoBack()) web.goBack() else finish() }
            }
        }
    }

    @Deprecated("Solo se usa antes de Android 13")
    override fun onBackPressed() {
        if (atrasInterno()) return
        if (web.canGoBack()) web.goBack() else @Suppress("DEPRECATION") super.onBackPressed()
    }

    /** «Atrás» con el navegador interno abierto: página anterior dentro de él o, si no hay, cerrarlo. */
    private fun atrasInterno(): Boolean {
        val navegador = interno ?: return false
        if (navegador.canGoBack()) navegador.goBack() else cerrarInterno()
        return true
    }

    // --- Navegador dentro de la app ---------------------------------------------------------------

    private fun dp(valor: Float) = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, valor, resources.displayMetrics).toInt()

    private fun abrirFuera(uri: Uri) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (_: ActivityNotFoundException) {
        }
    }

    /** Abre la página encima de la conversación, con una barra: «✕ Cerrar», el sitio y, si es externa,
     *  «Abrir fuera». Sin micrófono, sin acceso a archivos y sin el puente de «Mis entradas». */
    @SuppressLint("SetJavaScriptEnabled")
    private fun abrirInterno(url: String) {
        interno?.let { it.loadUrl(url); return }
        descartarCompraCine()  // otra página: la del cine guardada ya no se va a retomar
        val navegador = WebView(this).apply {
            setBackgroundColor(Color.WHITE)
            settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                allowFileAccess = false
                allowContentAccess = false
                setSupportMultipleWindows(false)
                userAgentString = web.settings.userAgentString
            }
            webViewClient = ClienteInterno()
            webChromeClient = object : WebChromeClient() {
                override fun onPermissionRequest(request: PermissionRequest) = request.deny()
                override fun onReceivedTitle(view: WebView, titulo: String?) = ponerTituloInterno(view.url, titulo)
            }
            setDownloadListener { enlace, _, _, tipo, _ -> descargarEntrada(enlace, tipo) }
        }
        val blanco = Color.WHITE
        val cerrar = Button(this).apply {
            text = "✕  Cerrar"
            isAllCaps = false
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
            setTextColor(blanco)
            setBackgroundColor(Color.TRANSPARENT)
            minHeight = dp(56f)
            minWidth = dp(112f)
            contentDescription = "Cerrar la página y volver a PuenteVoz"
            setOnClickListener { cerrarInterno() }
        }
        val titulo = TextView(this).apply {
            id = View.generateViewId()
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            setTextColor(blanco)
            maxLines = 2
            setPadding(dp(8f), 0, dp(8f), 0)
            tag = "titulo"
        }
        val fuera = Button(this).apply {
            text = "Abrir fuera"
            isAllCaps = false
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            setTextColor(blanco)
            setBackgroundColor(Color.TRANSPARENT)
            minHeight = dp(56f)
            contentDescription = "Abrir esta página en el navegador del teléfono"
            tag = "fuera"
            setOnClickListener { navegador.url?.let { abrirFuera(Uri.parse(it)) } }
        }
        val barra = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(Color.parseColor("#0D253F"))
            addView(cerrar, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, dp(56f)))
            addView(titulo, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            addView(fuera, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, dp(56f)))
        }
        val vista = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.WHITE)
            isClickable = true   // los toques no pasan a la conversación de debajo
            addView(barra, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
            addView(navegador, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))
        }
        web.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
        raiz.addView(vista, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        interno = navegador
        vistaInterna = vista
        ponerTituloInterno(url, null)
        navegador.loadUrl(url)
        cerrar.requestFocus()
    }

    private fun ponerTituloInterno(url: String?, titulo: String?) {
        val vista = vistaInterna ?: return
        val uri = url?.let(Uri::parse)
        val propia = esServidor(uri)
        val sitio = if (propia) "Página de compra (clon de pruebas)" else (uri?.host ?: "")
        (vista.findViewWithTag<TextView>("titulo"))?.text =
            if (titulo.isNullOrBlank() || titulo == url) sitio else "$titulo\n$sitio"
        // «Abrir fuera» solo para páginas externas: las del servidor no se abren fuera de la app.
        vista.findViewWithTag<View>("fuera")?.visibility = if (propia) View.GONE else View.VISIBLE
    }

    private fun cerrarInterno() {
        val navegador = interno ?: return
        val vista = vistaInterna
        raiz.removeView(vista)
        interno = null
        vistaInterna = null
        if (vista != null && esCompraCine(navegador.url)) {
            // No se destruye: las butacas elegidas solo viven en esa página.
            descartarCompraCine()
            compraCine = navegador to vista
        } else {
            navegador.stopLoading()
            navegador.destroy()
        }
        web.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_AUTO
        // Al volver (p. ej. tras pagar), «Mis entradas» mira si la entrada ya está pagada.
        web.evaluateJavascript("window.revisarPendientes && revisarPendientes()", null)
    }

    private fun esCompraCine(url: String?): Boolean =
        url?.let { Uri.parse(it) }?.let { it.scheme == "https" && it.host == "www.reservaentradas.com" } == true

    private fun descartarCompraCine() {
        val guardada = compraCine ?: return
        compraCine = null
        (guardada.second.parent as? ViewGroup)?.removeView(guardada.second)
        guardada.first.stopLoading()
        guardada.first.destroy()
    }

    /** Vuelve a mostrar la página del cine guardada y, si se pide y sigue en «Butacas», pulsa «Comprar entradas». */
    private fun reabrirCompraCine(pulsar: Boolean = true) {
        val (navegador, vista) = compraCine ?: return
        compraCine = null
        if (interno != null) cerrarInterno()
        (vista.parent as? ViewGroup)?.removeView(vista)  // estaba detrás de la conversación
        vista.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_AUTO
        web.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
        raiz.addView(vista, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        interno = navegador
        vistaInterna = vista
        ponerTituloInterno(navegador.url, navegador.title)
        if (!pulsar) return
        navegador.evaluateJavascript(PULSAR_COMPRAR_ENTRADAS) { resultado ->
            if (resultado?.contains("sin_butacas") == true) avisarSinButacas()
        }
    }

    /** Pulsa «Comprar entradas» en la página guardada sin enseñarla: queda detrás de la conversación (pegada a la
     *  ventana para que siga cargando, sin recibir toques ni lector de pantalla). Sin butacas, enseña el plano. */
    private fun avanzarCompraCineOculta() {
        val (navegador, vista) = compraCine ?: return
        if (vista.parent == null) {
            vista.importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS
            raiz.addView(vista, 0, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        }
        navegador.evaluateJavascript(PULSAR_COMPRAR_ENTRADAS) { resultado ->
            if (resultado?.contains("sin_butacas") == true) {
                reabrirCompraCine(pulsar = false)
                avisarSinButacas()
            }
        }
    }

    private fun avisarSinButacas() =
        Toast.makeText(this, "Elige las butacas en el plano y pulsa «Comprar entradas».", Toast.LENGTH_LONG).show()

    private inner class ClienteInterno : WebViewClient() {
        override fun onPageFinished(view: WebView, url: String?) {
            val uri = url?.let { Uri.parse(it) } ?: return
            if (esCompraCine(url) && uri.path?.startsWith("/cart/finish") == true) guardarEntradaCine(view)
        }

        override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
            // Solo se acepta el certificado propio si es el del servidor de PuenteVoz (misma clave).
            if (esServidor(Uri.parse(error.url)) && claveEsperada(error.certificate.x509Certificate)) handler.proceed()
            else handler.cancel()
        }

        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            val uri = request.url
            if (uri.scheme == "https" || uri.scheme == "http") {
                // Del servidor, dentro solo el clon (la pasarela y la entrada); nunca la web de PuenteVoz.
                if (esServidor(uri) && !enlaceDePago(uri)) { cerrarInterno(); return true }
                return false
            }
            abrirFuera(uri)
            return true
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        servidor?.let { outState.putString("servidor", it.toString()) }
        web.saveState(outState)
    }

    override fun onDestroy() {
        descartarCompraCine()
        busqueda++
        pararDescubrimiento()
        hilos.shutdownNow()
        if (isFinishing) {
            web.clearCache(true)
            web.clearHistory()
            web.clearFormData()
        }
        web.destroy()
        super.onDestroy()
    }

    private companion object {
        // En la página de butacas de reservaentradas.com: pulsa el «Comprar entradas» visible y activo (lleva a
        // «Confirmar»). Si no hay butacas elegidas, el botón está desactivado: solo se baja hasta él.
        const val PULSAR_COMPRAR_ENTRADAS = """(function(){
            if (!/^\/entrada\//.test(location.pathname) || !/step=2/.test(location.search)) return 'otra';
            var b = [].slice.call(document.querySelectorAll('button.purchaseButton'))
                .filter(function(e){ return e.offsetParent !== null && !e.disabled; })[0];
            if (!b) { var f = document.getElementById('getTickets'); if (f) f.scrollIntoView(); return 'sin_butacas'; }
            b.click(); return 'ok';
        })()"""
        // En «Confirmar» (/cart): espera a que esté la página, escribe el correo y, si se ha aceptado, pulsa las
        // dos casillas obligatorias (sus manejadores activan el botón) y «Comprar entradas». Nunca la de publicidad.
        const val RELLENAR_CONFIRMAR = """function(correo, aceptar){
            var intentos = 0;
            function paso(){
                var email = document.getElementById('get-email-v');
                if (location.pathname !== '/cart' || !email) { if (++intentos < 40) setTimeout(paso, 500); return; }
                if (correo) {
                    email.focus(); email.value = correo;
                    ['input', 'change', 'keyup', 'blur'].forEach(function(t){ email.dispatchEvent(new Event(t, {bubbles: true})); });
                }
                var boton = document.getElementById('comprar-btn');
                if (aceptar) {
                    ['acepted', 'aceptedAge'].forEach(function(id){ var c = document.getElementById(id); if (c && !c.checked) c.click(); });
                    if (boton && !boton.disabled) { boton.click(); return; }
                }
                (correo ? (boton || email) : email).scrollIntoView({block: 'center'});
                if (!correo) email.focus();
            }
            paso();
        }"""
        // Página final del cine (/cart/finish/): el resumen y el QR (canvas dentro de #qr-code). Sin el correo.
        const val LEER_ENTRADA_CINE = """(function(){
            var q = document.querySelector('#qr-code canvas'); if (!q) return null;
            var h = [].slice.call(document.querySelectorAll('h1,h2,h3,h4')).filter(function(e){ return e.innerText.trim() === 'Resumen'; })[0];
            var b = h; for (var i = 0; i < 4 && b && b.innerText.length < 150; i++) b = b.parentElement;
            var hojas = b ? [].slice.call(b.querySelectorAll('*')).filter(function(e){
                    return !e.children.length && !/^H[1-6]$/.test(e.tagName) && !e.closest('h1,h2,h3,h4,h5,h6')
                        && e.innerText && e.innerText.trim(); })
                .map(function(e){ return e.innerText.trim(); }) : [];
            var buscar = function(re){ return hojas.filter(function(t){ return re.test(t); })[0] || ''; };
            var fecha = buscar(/^\d{2}\/\d{2}\/\d{4}$/), p = fecha.split('/');
            var junto = document.querySelector('#localizador b');
            var loc = buscar(/^\d{3}-\d{3}-\d{3}$/) || (junto ? junto.innerText.trim() : '');
            var i = hojas.indexOf('Entradas:'), n = i >= 0 ? hojas[i + 1] : '';
            var tit = function(t){ return t.toLowerCase().replace(/(^|[\s:(])(\S)/g, function(m, a, c){ return a + c.toUpperCase(); }); };
            var c = hojas.findIndex(function(t){ return /^[^@]+\s\/\s[^@]+$/.test(t); });
            if (c < 0) return null;
            var cine = hojas[c].split('/')[0].trim();
            var d = fecha ? new Date(+p[2], +p[1] - 1, +p[0]) : null;
            return JSON.stringify({
                cine: 'ABC ' + tit(cine.replace(/^ABC\s*/i, '')), titulo: tit(hojas[c + 1] || ''),
                direccion: /^(?:calle|c\/|avda|avenida|plaza|pl\.|carrer|centro)/i.test(hojas[c + 2] || '') ? hojas[c + 2] : '',
                fecha: fecha ? p[2] + '-' + p[1] + '-' + p[0] : '', hora: buscar(/^\d{1,2}:\d{2}$/),
                fecha_texto: d ? d.toLocaleDateString('es-ES', {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'}) : '',
                sala: buscar(/^Sala\b/i), entradas: n ? n + (n === '1' ? ' entrada' : ' entradas') : '',
                localizador: loc, qr: q.toDataURL('image/png')
            });
        })()"""
        val CORREO = Regex("[^\\s@\"'<>]+@[^\\s@\"'<>]+\\.[^\\s@\"'<>]+")
        const val PERMISO_MICROFONO = 1
        const val ELEGIR_PDF = 2
        const val SERVICIO = "_puentevoz._tcp"
        const val PUERTO = 8000
        const val ESPERA_MS = 9000L
        const val MAXIMO_PDF = 5 * 1024 * 1024  // una entrada ocupa unos pocos KB
        val LOCALIZADOR = Regex("[A-Za-z0-9-]{1,40}")
    }
}
