package com.frentesamsung.puentevoz

import android.app.Application
import android.content.Context
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.frentesamsung.puentevoz.ui.theme.EscalaTipografica
import com.frentesamsung.puentevoz.ui.theme.ModoTema
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import retrofit2.HttpException
import java.util.Locale
import java.util.UUID
import kotlin.time.Duration.Companion.seconds

enum class EstadoConexion {
    CONECTANDO,
    CONECTADO,
    SIN_CONEXION,
}

data class MensajeChat(
    val id: String = UUID.randomUUID().toString(),
    val esUsuario: Boolean,
    val texto: String,
    val motivo: String? = null,
    val propuesta: PropuestaOficial? = null,
    val urlPortal: String? = null,
)

class BorradorInscripcion(
    val campos: List<String>,
    val confirmados: Set<String>,
    val valores: Map<String, String>,
)

data class PuenteVozUiState(
    val estadoConexion: EstadoConexion = EstadoConexion.CONECTANDO,
    val sesionId: String? = null,
    val mensajes: List<MensajeChat> = emptyList(),
    val borrador: BorradorInscripcion? = null,
    val grabando: Boolean = false,
    val segundosGrabacion: Int = 0,
    val procesando: Boolean = false,
    val vozSilenciada: Boolean = false,
    val vozServidorDisponible: Boolean = false,
    val estaHablando: Boolean = false,
    val errorBanner: String? = null,
    val modoTema: ModoTema = ModoTema.SISTEMA,
    val escalaTipografica: EscalaTipografica = EscalaTipografica.NORMAL,
)

class PuenteVozViewModel(application: Application) :
    AndroidViewModel(application),
    TextToSpeech.OnInitListener {

    private val api: ApiService = RetrofitClient.servicio
    private val grabador = GrabadorVoz(application)
    private val reproductor = ReproductorVozServidor(application)
    private val prefs = application.getSharedPreferences("puentevoz_prefs", Context.MODE_PRIVATE)

    private var tts: TextToSpeech? = TextToSpeech(application, this)
    private var ttsListo = false
    private var textoPendienteTts: String? = null
    private var ultimoTextoVoz: String? = null

    private var peticionJob: Job? = null
    private var temporizadorJob: Job? = null

    private val _uiState = MutableStateFlow(PuenteVozUiState())
    val uiState: StateFlow<PuenteVozUiState> = _uiState.asStateFlow()

    init {
        val modoGuardado = prefs.getString("modo_tema", ModoTema.SISTEMA.name)
        val modoTema = try {
            ModoTema.valueOf(modoGuardado ?: ModoTema.SISTEMA.name)
        } catch (_: Exception) {
            ModoTema.SISTEMA
        }

        val escalaGuardada = prefs.getString("escala_tipografica", EscalaTipografica.NORMAL.name)
        val escalaTipografica = try {
            EscalaTipografica.valueOf(escalaGuardada ?: EscalaTipografica.NORMAL.name)
        } catch (_: Exception) {
            EscalaTipografica.NORMAL
        }

        _uiState.update {
            it.copy(
                modoTema = modoTema,
                escalaTipografica = escalaTipografica,
            )
        }

        conectarNuevaSesion(borrarAnterior = false)
    }

    override fun onInit(status: Int) {
        if (status == TextToSpeech.SUCCESS) {
            val res = tts?.setLanguage(Locale.forLanguageTag("es-ES"))
            ttsListo = (res != TextToSpeech.LANG_MISSING_DATA) &&
                (res != TextToSpeech.LANG_NOT_SUPPORTED)

            tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(utteranceId: String?) {
                    _uiState.update { it.copy(estaHablando = true) }
                }

                override fun onDone(utteranceId: String?) {
                    _uiState.update { it.copy(estaHablando = false) }
                }

                @Deprecated("Deprecated in Java")
                override fun onError(utteranceId: String?) {
                    _uiState.update { it.copy(estaHablando = false) }
                }

                override fun onError(utteranceId: String?, errorCode: Int) {
                    _uiState.update { it.copy(estaHablando = false) }
                }
            })

            val pendiente = textoPendienteTts
            textoPendienteTts = null
            if (ttsListo && !pendiente.isNullOrBlank() && !_uiState.value.vozSilenciada) {
                hablarConTtsLocal(pendiente)
            }
        }
    }

    fun cambiarModoTema(nuevoModo: ModoTema) {
        prefs.edit().putString("modo_tema", nuevoModo.name).apply()
        _uiState.update { it.copy(modoTema = nuevoModo) }
    }

    fun alternarModoTema() {
        val siguiente = when (_uiState.value.modoTema) {
            ModoTema.SISTEMA -> ModoTema.CLARO
            ModoTema.CLARO -> ModoTema.OSCURO
            ModoTema.OSCURO -> ModoTema.SISTEMA
        }
        cambiarModoTema(siguiente)
    }

    fun alternarEscalaTipografica() {
        val siguiente = when (_uiState.value.escalaTipografica) {
            EscalaTipografica.NORMAL -> EscalaTipografica.GRANDE
            EscalaTipografica.GRANDE -> EscalaTipografica.EXTRA_GRANDE
            EscalaTipografica.EXTRA_GRANDE -> EscalaTipografica.NORMAL
        }
        prefs.edit().putString("escala_tipografica", siguiente.name).apply()
        _uiState.update { it.copy(escalaTipografica = siguiente) }
    }

    fun descartarError() {
        _uiState.update { it.copy(errorBanner = null) }
    }

    fun reintentarConexion() {
        if (_uiState.value.procesando || _uiState.value.grabando) return
        if (_uiState.value.sesionId == null) {
            conectarNuevaSesion(borrarAnterior = false)
        } else {
            _uiState.update { it.copy(errorBanner = null, estadoConexion = EstadoConexion.CONECTANDO) }
            peticionJob?.cancel()
            peticionJob = viewModelScope.launch {
                try {
                    val (_, _, vozDisponible) = api.comprobarSalud()
                    _uiState.update {
                        it.copy(
                            estadoConexion = EstadoConexion.CONECTADO,
                            vozServidorDisponible = vozDisponible,
                            errorBanner = null,
                        )
                    }
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                    _uiState.update {
                        it.copy(
                            estadoConexion = EstadoConexion.SIN_CONEXION,
                            errorBanner = MENSAJE_ERROR_RED,
                        )
                    }
                }
            }
        }
    }

    fun nuevaConsulta() {
        temporizadorJob?.cancel()
        temporizadorJob = null
        detenerReproduccionVoz()
        if (_uiState.value.grabando) {
            viewModelScope.launch(Dispatchers.IO) {
                grabador.detenerGrabacion()
                grabador.limpiarArchivo()
            }
        }
        _uiState.update { it.copy(grabando = false, segundosGrabacion = 0, procesando = false) }
        conectarNuevaSesion(borrarAnterior = true)
    }

    fun alternarSilencio() {
        val nuevoSilencio = !_uiState.value.vozSilenciada
        _uiState.update { it.copy(vozSilenciada = nuevoSilencio) }
        if (nuevoSilencio) {
            detenerReproduccionVoz()
        }
    }

    fun repetirUltimaRespuesta() {
        val ultimoAsistente = _uiState.value.mensajes.lastOrNull { !it.esUsuario } ?: return
        if (_uiState.value.vozSilenciada) {
            _uiState.update { it.copy(vozSilenciada = false) }
        }
        reproducirRespuesta(
            idSesion = _uiState.value.sesionId,
            texto = ultimoTextoVoz ?: ultimoAsistente.texto,
            forzar = true,
        )
    }

    fun mostrarErrorPermisoMicrofono() {
        _uiState.update {
            it.copy(errorBanner = "Necesito permiso para usar el micrófono y poder escucharte.")
        }
    }

    fun iniciarGrabacion() {
        val estado = _uiState.value
        if (estado.grabando || estado.procesando) return

        detenerReproduccionVoz()
        try {
            grabador.iniciarGrabacion()
            _uiState.update {
                it.copy(
                    grabando = true,
                    segundosGrabacion = 0,
                    errorBanner = null,
                )
            }
            iniciarTemporizadorGrabacion()
        } catch (_: Exception) {
            _uiState.update {
                it.copy(
                    grabando = false,
                    segundosGrabacion = 0,
                    errorBanner = "No pude abrir el micrófono. Comprueba que ninguna otra aplicación lo esté usando.",
                )
            }
        }
    }

    fun cancelarGrabacion() {
        if (!_uiState.value.grabando) return
        temporizadorJob?.cancel()
        temporizadorJob = null
        _uiState.update { it.copy(grabando = false, segundosGrabacion = 0) }
        viewModelScope.launch(Dispatchers.IO) {
            grabador.detenerGrabacion()
            grabador.limpiarArchivo()
        }
    }

    fun detenerYEnviarGrabacion() {
        if (!_uiState.value.grabando) return
        temporizadorJob?.cancel()
        temporizadorJob = null
        _uiState.update {
            it.copy(
                grabando = false,
                segundosGrabacion = 0,
                procesando = true,
                errorBanner = null,
            )
        }

        peticionJob?.cancel()
        peticionJob = viewModelScope.launch {
            try {
                val archivo = withContext(Dispatchers.IO) { grabador.detenerGrabacion() }
                if (archivo == null) {
                    _uiState.update {
                        it.copy(errorBanner = "No he escuchado nada. Pulsa el botón azul y habla cerca del micrófono.")
                    }
                    return@launch
                }

                var idActual = _uiState.value.sesionId
                if (idActual == null) {
                    val (nueva, vozActiva) = crearSesionEnServidor()
                    idActual = nueva.sesionId
                    _uiState.update {
                        it.copy(
                            sesionId = nueva.sesionId,
                            vozServidorDisponible = vozActiva,
                            estadoConexion = EstadoConexion.CONECTADO,
                        )
                    }
                }

                val cuerpoWav = withContext(Dispatchers.IO) { prepararAudioWavCrudo(archivo) }
                val turno = try {
                    api.enviarAudio(idActual, cuerpoWav)
                } catch (http: HttpException) {
                    if (http.code() == 404) {
                        ultimoTextoVoz = null
                        _uiState.update { it.copy(borrador = null) }
                        val (nueva, vozActiva) = crearSesionEnServidor()
                        idActual = nueva.sesionId
                        _uiState.update {
                            it.copy(
                                sesionId = nueva.sesionId,
                                vozServidorDisponible = vozActiva,
                                estadoConexion = EstadoConexion.CONECTADO,
                            )
                        }
                        api.enviarAudio(idActual, cuerpoWav)
                    } else {
                        throw http
                    }
                }

                val textoUsuario = turno.transcripcion?.trim().orEmpty()
                val mensajeUsuario = MensajeChat(
                    esUsuario = true,
                    texto = textoUsuario.ifEmpty { "(No se ha entendido el audio)" },
                )
                val mensajeAsistente = MensajeChat(
                    esUsuario = false,
                    texto = turno.respuesta.texto,
                    motivo = turno.respuesta.motivo,
                    propuesta = turno.respuesta.propuesta,
                    urlPortal = turno.respuesta.urlPortal,
                )

                val campos = turno.respuesta.camposFormulario.filter { it.endsWith("*") }
                val borrador = if (campos.isEmpty()) null else BorradorInscripcion(
                    campos = campos,
                    confirmados = turno.respuesta.camposConfirmados.toSet(),
                    valores = turno.respuesta.valoresConfirmados,
                )
                ultimoTextoVoz = turno.respuesta.textoVoz
                _uiState.update {
                    it.copy(
                        estadoConexion = EstadoConexion.CONECTADO,
                        mensajes = it.mensajes + mensajeUsuario + mensajeAsistente,
                        borrador = borrador,
                        errorBanner = null,
                    )
                }
                reproducirRespuesta(idActual, turno.respuesta.textoVoz ?: turno.respuesta.texto)
            } catch (e: CancellationException) {
                throw e
            } catch (http: HttpException) {
                val mensaje = when (http.code()) {
                    422 -> "No he podido entender el audio. Pulsa el botón azul e inténtalo de nuevo."
                    413 -> "El mensaje de voz era demasiado largo. Intenta hablar en menos de 30 segundos."
                    401 -> "El acceso al servidor de PuenteVoz no está autorizado."
                    else -> MENSAJE_ERROR_RED
                }
                val perdido = (http.code() >= 500) || (http.code() == 401)
                _uiState.update {
                    it.copy(
                        estadoConexion = if (perdido) EstadoConexion.SIN_CONEXION else it.estadoConexion,
                        errorBanner = mensaje,
                    )
                }
            } catch (_: Exception) {
                _uiState.update {
                    it.copy(
                        estadoConexion = EstadoConexion.SIN_CONEXION,
                        errorBanner = MENSAJE_ERROR_RED,
                    )
                }
            } finally {
                withContext(Dispatchers.IO) {
                    grabador.limpiarArchivo()
                }
                _uiState.update { it.copy(procesando = false) }
            }
        }
    }

    private fun iniciarTemporizadorGrabacion() {
        temporizadorJob?.cancel()
        temporizadorJob = viewModelScope.launch {
            for (segundo in 1..MAX_SEGUNDOS_GRABACION) {
                delay(1.seconds)
                if (!_uiState.value.grabando) return@launch
                _uiState.update { it.copy(segundosGrabacion = segundo) }
            }
            if (_uiState.value.grabando) {
                detenerYEnviarGrabacion()
            }
        }
    }

    private fun conectarNuevaSesion(borrarAnterior: Boolean) {
        val sesionAnterior = if (borrarAnterior) _uiState.value.sesionId else null
        ultimoTextoVoz = null
        _uiState.update {
            it.copy(
                estadoConexion = EstadoConexion.CONECTANDO,
                borrador = null,
                errorBanner = null,
            )
        }

        peticionJob?.cancel()
        peticionJob = viewModelScope.launch {
            try {
                if (!sesionAnterior.isNullOrBlank()) {
                    try {
                        api.borrarSesion(sesionAnterior)
                    } catch (_: Exception) {
                    }
                }

                val (nueva, vozActiva) = crearSesionEnServidor()
                val saludo = MensajeChat(
                    esUsuario = false,
                    texto = nueva.pregunta,
                )
                _uiState.update {
                    it.copy(
                        estadoConexion = EstadoConexion.CONECTADO,
                        sesionId = nueva.sesionId,
                        vozServidorDisponible = vozActiva,
                        mensajes = listOf(saludo),
                        errorBanner = null,
                    )
                }
                reproducirRespuesta(nueva.sesionId, nueva.pregunta)
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                _uiState.update {
                    it.copy(
                        estadoConexion = EstadoConexion.SIN_CONEXION,
                        sesionId = if (borrarAnterior) null else it.sesionId,
                        mensajes = if (borrarAnterior) emptyList() else it.mensajes,
                        errorBanner = MENSAJE_ERROR_RED,
                    )
                }
            }
        }
    }

    private suspend fun crearSesionEnServidor(): Pair<SesionNuevaRespuesta, Boolean> {
        val vozActiva = try {
            api.comprobarSalud().voz
        } catch (_: Exception) {
            false
        }
        val sesion = api.crearSesion()
        return sesion to vozActiva
    }

    private fun reproducirRespuesta(
        idSesion: String?,
        texto: String,
        forzar: Boolean = false,
    ) {
        if (texto.isBlank()) return
        if (_uiState.value.vozSilenciada && !forzar) return

        val estado = _uiState.value
        if (estado.vozServidorDisponible && !idSesion.isNullOrBlank()) {
            reproductor.reproducir(
                sesionId = idSesion,
                onInicio = {
                    _uiState.update { it.copy(estaHablando = true) }
                },
                onFin = {
                    _uiState.update { it.copy(estaHablando = false) }
                },
                onFallo = {
                    _uiState.update { it.copy(estaHablando = false) }
                    hablarConTtsLocal(texto, forzar)
                },
            )
        } else {
            hablarConTtsLocal(texto, forzar)
        }
    }

    private fun hablarConTtsLocal(texto: String, forzar: Boolean = false) {
        if (_uiState.value.vozSilenciada && !forzar) return
        if (ttsListo) {
            _uiState.update { it.copy(estaHablando = true) }
            tts?.speak(texto, TextToSpeech.QUEUE_FLUSH, null, UTTERANCE_ID)
        } else {
            textoPendienteTts = texto
        }
    }

    private fun detenerReproduccionVoz() {
        textoPendienteTts = null
        reproductor.detener()
        tts?.stop()
        _uiState.update { it.copy(estaHablando = false) }
    }

    override fun onCleared() {
        temporizadorJob?.cancel()
        peticionJob?.cancel()
        grabador.detenerGrabacion()
        grabador.limpiarArchivo()
        reproductor.detener()
        tts?.stop()
        tts?.shutdown()
        tts = null
        super.onCleared()
    }

    companion object {
        const val MAX_SEGUNDOS_GRABACION = 30
        private const val UTTERANCE_ID = "respuesta_puentevoz"
        private const val MENSAJE_ERROR_RED =
            "No puedo conectar con el servidor de PuenteVoz. Comprueba que estás en la misma red Wi-Fi."
    }
}
