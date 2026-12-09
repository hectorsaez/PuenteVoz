package com.frentesamsung.puentevoz

import android.content.Context
import android.media.MediaRecorder
import android.os.Build
import com.google.gson.annotations.SerializedName
import okhttp3.MediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.RequestBody
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.Multipart
import retrofit2.http.POST
import retrofit2.http.Part
import java.io.File
import java.util.concurrent.TimeUnit

// --- Modelos de datos idénticos a server/schemas.py ---

data class PeticionTexto(
    @SerializedName("session_id") val sessionId: String,
    @SerializedName("user_id") val userId: String,
    @SerializedName("texto") val texto: String
)

data class ActividadPropuesta(
    @SerializedName("actividad_id") val actividadId: String,
    @SerializedName("titulo") val titulo: String,
    @SerializedName("entidad") val entidad: String,
    @SerializedName("categoria") val categoria: String,
    @SerializedName("localidad") val localidad: String,
    @SerializedName("horario") val horario: String?,
    @SerializedName("coste") val coste: String
)

data class CampoFormulario(
    @SerializedName("field_id") val fieldId: String,
    @SerializedName("label_original") val labelOriginal: String,
    @SerializedName("semantic_key") val semanticKey: String,
    @SerializedName("value") val value: String?,
    @SerializedName("estado_campo") val estadoCampo: String
)

data class FormularioPreparado(
    @SerializedName("form_id") val formId: String,
    @SerializedName("entidad_destinataria") val entidadDestinataria: String,
    @SerializedName("actividad_titulo") val actividadTitulo: String,
    @SerializedName("url_origen") val urlOrigen: String,
    @SerializedName("envio_realizado") val envioRealizado: Boolean,
    @SerializedName("campos") val campos: List<CampoFormulario>
)

data class RespuestaServidor(
    @SerializedName("session_id") val sessionId: String,
    @SerializedName("estado_flujo") val estadoFlujo: String,
    @SerializedName("transcripcion_usuario") val transcripcionUsuario: String,
    @SerializedName("intencion_detectada") val intencionDetectada: String,
    @SerializedName("texto_respuesta") val textoRespuesta: String,
    @SerializedName("audio_url") val audioUrl: String?,
    @SerializedName("actividad_propuesta") val actividadPropuesta: ActividadPropuesta?,
    @SerializedName("formulario_preparado") val formularioPreparado: FormularioPreparado?
)

// --- Interfaz Retrofit ---

interface ApiService {
    @POST("api/v1/texto")
    suspend fun enviarTexto(@Body peticion: PeticionTexto): RespuestaServidor

    @Multipart
    @POST("api/v1/voz")
    suspend fun enviarVoz(
        @Part("session_id") sessionId: RequestBody,
        @Part("user_id") userId: RequestBody,
        @Part audio: MultipartBody.Part
    ): RespuestaServidor
}

/**
 * Singleton de Retrofit con reutilización de OkHttpClient para evitar fugas de memoria
 * (pools de hilos y sockets sin cerrar) y acelerar peticiones repetidas.
 */
object RetrofitClient {
    private val okHttpClient: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .build()
    }

    @Volatile
    private var cachedBaseUrl: String? = null

    @Volatile
    private var cachedService: ApiService? = null

    fun crearServicio(ipServidor: String): ApiService {
        val urlBase = "http://${ipServidor.trim()}:8000/"
        if (cachedBaseUrl == urlBase && cachedService != null) {
            return cachedService!!
        }

        synchronized(this) {
            if (cachedBaseUrl == urlBase && cachedService != null) {
                return cachedService!!
            }

            val service = Retrofit.Builder()
                .baseUrl(urlBase)
                .client(okHttpClient)
                .addConverterFactory(GsonConverterFactory.create())
                .build()
                .create(ApiService::class.java)

            cachedBaseUrl = urlBase
            cachedService = service
            return service
        }
    }
}

/**
 * Grabador de voz seguro que usa applicationContext para evitar fugas del Context de Activity,
 * y permite liberar el MediaRecorder adecuadamente.
 */
class GrabadorVoz(context: Context) {
    private val appContext = context.applicationContext
    private var recorder: MediaRecorder? = null
    private var archivoSalida: File? = null

    fun iniciarGrabacion(): File {
        detenerGrabacion() // Asegurar limpieza previa si estuviera activo

        val archivo = File(appContext.cacheDir, "peticion_usuario.m4a")
        archivoSalida = archivo

        recorder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            MediaRecorder(appContext)
        } else {
            @Suppress("DEPRECATION")
            MediaRecorder()
        }.apply {
            setAudioSource(MediaRecorder.AudioSource.MIC)
            setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            setAudioSamplingRate(16000)
            setOutputFile(archivo.absolutePath)
            prepare()
            start()
        }
        return archivo
    }

    fun detenerGrabacion(): File? {
        try {
            recorder?.stop()
        } catch (_: Exception) {
            // Ignorar excepción si se detiene sin haber grabado audio suficiente
        } finally {
            try {
                recorder?.release()
            } catch (_: Exception) {}
            recorder = null
        }
        return archivoSalida
    }

    fun limpiarArchivo() {
        try {
            archivoSalida?.delete()
        } catch (_: Exception) {}
        archivoSalida = null
    }
}

fun prepararMultipartAudio(sessionId: String, userId: String, file: File): Triple<RequestBody, RequestBody, MultipartBody.Part> {
    val textMediaType = MediaType.parse("text/plain")
    val audioMediaType = MediaType.parse("audio/mp4")

    val reqSession = RequestBody.create(textMediaType, sessionId)
    val reqUser = RequestBody.create(textMediaType, userId)
    val reqFile = RequestBody.create(audioMediaType, file)

    val partAudio = MultipartBody.Part.createFormData("audio", file.name, reqFile)
    return Triple(reqSession, reqUser, partAudio)
}