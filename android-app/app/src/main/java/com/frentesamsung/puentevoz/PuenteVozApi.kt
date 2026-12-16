package com.frentesamsung.puentevoz

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaPlayer
import android.media.MediaRecorder
import android.os.Handler
import android.os.Looper
import com.google.gson.annotations.SerializedName
import okhttp3.Call
import okhttp3.MediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

// --- Modelos alineados con services/api/src/api/app.py ---

data class SaludRespuesta(
    @SerializedName("ok") val ok: Boolean = false,
    @SerializedName("autenticacion") val autenticacion: Boolean = false,
    @SerializedName("voz") val voz: Boolean = false,
)

data class SesionNuevaRespuesta(
    @SerializedName("sesion_id") val sesionId: String,
    @SerializedName("pregunta") val pregunta: String,
)

data class PropuestaOficial(
    @SerializedName("id") val id: String? = null,
    @SerializedName("tipo") val tipo: String? = null,
    @SerializedName("nombre") val nombre: String? = null,
    @SerializedName("centro") val centro: String? = null,
    @SerializedName("fecha_inicio") val fechaInicio: String? = null,
    @SerializedName("url_fuente") val urlFuente: String? = null,
    @SerializedName("url_tramite") val urlTramite: String? = null,
    @SerializedName("tramite") val tramite: Boolean? = null,
)

data class RespuestaOrquestador(
    @SerializedName("estado") val estado: String? = null,
    @SerializedName("texto") val texto: String = "",
    @SerializedName("texto_voz") val textoVoz: String? = null,
    @SerializedName("url_portal") val urlPortal: String? = null,
    @SerializedName("motivo") val motivo: String? = null,
    @SerializedName("propuesta") val propuesta: PropuestaOficial? = null,
    @SerializedName("campos_formulario") val camposFormulario: List<String> = emptyList(),
    @SerializedName("campos_confirmados") val camposConfirmados: List<String> = emptyList(),
    @SerializedName("valores_confirmados") val valoresConfirmados: Map<String, String> = emptyMap(),
)

data class TurnoAudioRespuesta(
    @SerializedName("transcripcion") val transcripcion: String? = null,
    @SerializedName("respuesta") val respuesta: RespuestaOrquestador,
)

// --- Interfaz Retrofit ---

interface ApiService {
    @GET("api/salud")
    suspend fun comprobarSalud(): SaludRespuesta

    @POST("api/sesiones")
    suspend fun crearSesion(): SesionNuevaRespuesta

    @POST("api/sesiones/{sesion_id}/audio")
    suspend fun enviarAudio(
        @Path("sesion_id") sesionId: String,
        @Body audioWav: RequestBody,
    ): TurnoAudioRespuesta

    @DELETE("api/sesiones/{sesion_id}")
    suspend fun borrarSesion(@Path("sesion_id") sesionId: String)
}

object RetrofitClient {
    private const val PUERTO_SERVIDOR = 8000

    fun construirUrlBase(): String {
        val host = ConfigServidor.HOST.trim()
        return if (host.startsWith("http://") || host.startsWith("https://")) {
            if (host.endsWith("/")) host else "$host/"
        } else {
            "http://$host:$PUERTO_SERVIDOR/"
        }
    }

    private val okHttpClient: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(60, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .addInterceptor { chain ->
                val builder = chain.request().newBuilder()
                val token = ConfigServidor.TOKEN.trim()
                if (token.isNotEmpty()) {
                    builder.addHeader("Authorization", "Bearer $token")
                }
                chain.proceed(builder.build())
            }
            .build()
    }

    val servicio: ApiService by lazy {
        Retrofit.Builder()
            .baseUrl(construirUrlBase())
            .client(okHttpClient)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(ApiService::class.java)
    }

    fun obtenerClienteHttp(): OkHttpClient = okHttpClient
}

/**
 * Graba directamente en formato WAV PCM 16-bit mono a 16 kHz, compatible con shared/modelos_voz.py.
 */
class GrabadorVoz(context: Context) {
    private val appContext = context.applicationContext
    private var audioRecord: AudioRecord? = null
    private var hiloLectura: Thread? = null
    private var bufferPcm = ByteArrayOutputStream()
    private var archivoSalida: File? = null

    @Volatile
    private var grabando = false

    @SuppressLint("MissingPermission")
    fun iniciarGrabacion(): File {
        detenerGrabacion()
        bufferPcm = ByteArrayOutputStream()

        val channelConfig = AudioFormat.CHANNEL_IN_MONO
        val audioFormat = AudioFormat.ENCODING_PCM_16BIT
        val minBuffer = AudioRecord.getMinBufferSize(SAMPLE_RATE_HZ, channelConfig, audioFormat)
        val bufferSize = maxOf(minBuffer, 4096)

        val recorder = AudioRecord(
            MediaRecorder.AudioSource.MIC,
            SAMPLE_RATE_HZ,
            channelConfig,
            audioFormat,
            bufferSize,
        )

        if (recorder.state != AudioRecord.STATE_INITIALIZED) {
            recorder.release()
            throw IllegalStateException("No se pudo inicializar el micrófono a 16 kHz.")
        }

        audioRecord = recorder
        grabando = true
        recorder.startRecording()

        hiloLectura = Thread {
            val chunk = ByteArray(bufferSize)
            while (grabando) {
                val leidos = recorder.read(chunk, 0, chunk.size)
                if (leidos > 0) {
                    synchronized(bufferPcm) {
                        bufferPcm.write(chunk, 0, leidos)
                    }
                }
            }
        }.apply { start() }

        val archivo = File(appContext.cacheDir, "peticion_usuario.wav")
        archivoSalida = archivo
        return archivo
    }

    fun detenerGrabacion(): File? {
        if (!grabando && audioRecord == null) return null
        grabando = false

        try {
            audioRecord?.stop()
        } catch (_: Exception) {
        } finally {
            try {
                audioRecord?.release()
            } catch (_: Exception) {
            }
            audioRecord = null
        }

        try {
            hiloLectura?.join(1000)
        } catch (_: Exception) {
        }
        hiloLectura = null

        val pcmBytes = synchronized(bufferPcm) { bufferPcm.toByteArray() }
        if (pcmBytes.isEmpty()) return null

        val archivo = archivoSalida ?: File(appContext.cacheDir, "peticion_usuario.wav")
        escribirWavPcm16Mono(archivo, pcmBytes)
        archivoSalida = archivo
        return archivo
    }

    fun limpiarArchivo() {
        try {
            archivoSalida?.delete()
        } catch (_: Exception) {
        }
        archivoSalida = null
    }

    private fun escribirWavPcm16Mono(destino: File, pcmData: ByteArray) {
        val totalAudioLen = pcmData.size
        val totalDataLen = totalAudioLen + 36
        val byteRate = SAMPLE_RATE_HZ * 2

        val header = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN).apply {
            put("RIFF".toByteArray(Charsets.US_ASCII))
            putInt(totalDataLen)
            put("WAVE".toByteArray(Charsets.US_ASCII))
            put("fmt ".toByteArray(Charsets.US_ASCII))
            putInt(16)
            putShort(1.toShort()) // PCM
            putShort(1.toShort()) // Mono
            putInt(SAMPLE_RATE_HZ)
            putInt(byteRate)
            putShort(2.toShort()) // BlockAlign
            putShort(16.toShort()) // BitsPerSample
            put("data".toByteArray(Charsets.US_ASCII))
            putInt(totalAudioLen)
        }.array()

        FileOutputStream(destino).use { fos ->
            fos.write(header)
            fos.write(pcmData)
        }
    }

    companion object {
        private const val SAMPLE_RATE_HZ = 16000
    }
}

fun prepararAudioWavCrudo(file: File): RequestBody {
    val wavMediaType = MediaType.parse("audio/wav")
    return RequestBody.create(wavMediaType, file.readBytes())
}

/**
 * Descarga y reproduce el audio WAV sintetizado por Piper TTS en GET /api/sesiones/{id}/voz.
 */
class ReproductorVozServidor(context: Context) {
    private val appContext = context.applicationContext
    private val mainHandler = Handler(Looper.getMainLooper())
    private val lock = Any()
    private val generacion = AtomicInteger(0)

    private var player: MediaPlayer? = null
    private var llamadaEnCurso: Call? = null

    fun reproducir(
        sesionId: String,
        onInicio: () -> Unit = {},
        onFin: () -> Unit = {},
        onFallo: () -> Unit,
    ) {
        detener()
        val idReproduccion = generacion.incrementAndGet()
        val urlVoz = "${RetrofitClient.construirUrlBase()}api/sesiones/$sesionId/voz"

        val request = Request.Builder()
            .url(urlVoz)
            .get()
            .build()

        val call = RetrofitClient.obtenerClienteHttp().newCall(request)
        synchronized(lock) {
            llamadaEnCurso = call
        }

        Thread {
            try {
                call.execute().use { response ->
                    if (generacion.get() != idReproduccion) return@use
                    if (!response.isSuccessful) {
                        mainHandler.post {
                            if (generacion.get() == idReproduccion) onFallo()
                        }
                        return@use
                    }
                    val bytes = response.body()?.bytes()
                    if (bytes == null || bytes.isEmpty()) {
                        mainHandler.post {
                            if (generacion.get() == idReproduccion) onFallo()
                        }
                        return@use
                    }

                    val wavTemp = File(appContext.cacheDir, "respuesta_piper.wav")
                    wavTemp.writeBytes(bytes)

                    if (generacion.get() != idReproduccion) return@use

                    val mp = MediaPlayer().apply {
                        setDataSource(wavTemp.absolutePath)
                        setOnCompletionListener { terminado ->
                            synchronized(lock) {
                                if (player === terminado) player = null
                            }
                            terminado.release()
                            mainHandler.post {
                                if (generacion.get() == idReproduccion) onFin()
                            }
                        }
                        setOnErrorListener { fallido, _, _ ->
                            synchronized(lock) {
                                if (player === fallido) player = null
                            }
                            fallido.release()
                            mainHandler.post {
                                if (generacion.get() == idReproduccion) onFallo()
                            }
                            true
                        }
                        prepare()
                    }

                    synchronized(lock) {
                        if (generacion.get() != idReproduccion) {
                            mp.release()
                            return@use
                        }
                        player = mp
                        mp.start()
                    }
                    mainHandler.post {
                        if (generacion.get() == idReproduccion) onInicio()
                    }
                }
            } catch (_: Exception) {
                if (generacion.get() == idReproduccion && !call.isCanceled) {
                    mainHandler.post {
                        if (generacion.get() == idReproduccion) onFallo()
                    }
                }
            } finally {
                synchronized(lock) {
                    if (llamadaEnCurso === call) llamadaEnCurso = null
                }
            }
        }.start()
    }

    fun detener() {
        generacion.incrementAndGet()
        synchronized(lock) {
            try {
                llamadaEnCurso?.cancel()
            } catch (_: Exception) {
            } finally {
                llamadaEnCurso = null
            }
            try {
                player?.let { mp ->
                    if (mp.isPlaying) {
                        mp.stop()
                    }
                    mp.release()
                }
            } catch (_: Exception) {
            } finally {
                player = null
            }
        }
    }
}
