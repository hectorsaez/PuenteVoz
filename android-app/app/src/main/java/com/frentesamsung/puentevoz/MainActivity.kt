package com.frentesamsung.puentevoz

import android.Manifest
import android.content.pm.PackageManager
import android.os.Bundle
import android.speech.tts.TextToSpeech
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import java.util.Locale
import java.util.UUID

class MainActivity : ComponentActivity(), TextToSpeech.OnInitListener {
    private var tts: TextToSpeech? = null
    private var ttsListo = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        tts = TextToSpeech(this, this)

        setContent {
            MaterialTheme {
                PantallaPrincipalPuenteVoz(
                    hablar = { texto ->
                        if (ttsListo) {
                            tts?.speak(texto, TextToSpeech.QUEUE_FLUSH, null, "resp_pv")
                        }
                    }
                )
            }
        }
    }

    override fun onInit(status: Int) {
        if (status == TextToSpeech.SUCCESS) {
            val res = tts?.setLanguage(Locale("es", "ES"))
            ttsListo = res != TextToSpeech.LANG_MISSING_DATA && res != TextToSpeech.LANG_NOT_SUPPORTED
        }
    }

    override fun onDestroy() {
        tts?.stop()
        tts?.shutdown()
        tts = null
        super.onDestroy()
    }
}

@Composable
fun PantallaPrincipalPuenteVoz(hablar: (String) -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val grabador = remember { GrabadorVoz(context) }
    var peticionJob by remember { mutableStateOf<Job?>(null) }

    // Liberar recursos y archivos temporales cuando el Composable se destruya o recomponga
    DisposableEffect(grabador) {
        onDispose {
            grabador.detenerGrabacion()
            grabador.limpiarArchivo()
        }
    }

    // Guardar estado persistente entre cambios de configuración (rotación de pantalla)
    var ipServidor by rememberSaveable { mutableStateOf("10.0.2.2") }
    var sessionId by rememberSaveable { mutableStateOf("sesion_${UUID.randomUUID().toString().take(6)}") }
    val userId = "user_demo_01"

    var grabando by remember { mutableStateOf(false) }
    var cargando by remember { mutableStateOf(false) }
    var textoPrueba by rememberSaveable { mutableStateOf("") }
    var respuestaActual by remember { mutableStateOf<RespuestaServidor?>(null) }
    var mensajeError by remember { mutableStateOf<String?>(null) }

    val permisoAudioLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { concedido ->
        if (!concedido) {
            mensajeError = "Se necesita permiso de micrófono para hablar con PuenteVoz."
        }
    }

    fun procesarRespuesta(resp: RespuestaServidor) {
        respuestaActual = resp
        mensajeError = null
        hablar(resp.textoRespuesta)
    }

    Scaffold(
        containerColor = Color(0xFFF4F6F9)
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(16.dp)
                .verticalScroll(rememberScrollState()),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            // Cabecera y configuración rápida de IP
            Text(
                text = "PuenteVoz",
                fontSize = 30.sp,
                fontWeight = FontWeight.Bold,
                color = Color(0xFF0D253F)
            )

            OutlinedTextField(
                value = ipServidor,
                onValueChange = { ipServidor = it },
                label = { Text("IP del servidor (10.0.2.2 en emulador)") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth()
            )

            // Indicador claro de estado
            val respuesta = respuestaActual
            val estadoTexto = when {
                cargando -> "Procesando petición..."
                grabando -> "Escuchando... Pulsa de nuevo para enviar"
                respuesta != null -> "Estado: ${respuesta.estadoFlujo.uppercase()}"
                else -> "Listo. Pulsa el botón azul para hablar"
            }

            Card(
                colors = CardDefaults.cardColors(containerColor = Color(0xFF0D253F)),
                modifier = Modifier.fillMaxWidth()
            ) {
                Text(
                    text = estadoTexto,
                    color = Color.White,
                    fontSize = 18.sp,
                    fontWeight = FontWeight.SemiBold,
                    textAlign = TextAlign.Center,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(14.dp)
                )
            }

            // Respuesta principal del asistente (Texto grande de alto contraste)
            Card(
                colors = CardDefaults.cardColors(containerColor = Color.White),
                elevation = CardDefaults.cardElevation(defaultElevation = 4.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                Column(modifier = Modifier.padding(18.dp)) {
                    Text(
                        text = "Asistente:",
                        fontSize = 16.sp,
                        fontWeight = FontWeight.Bold,
                        color = Color(0xFF1565C0)
                    )
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = respuesta?.textoRespuesta
                            ?: "Hola María. Dime qué actividad o curso te gustaría hacer hoy.",
                        fontSize = 22.sp,
                        lineHeight = 30.sp,
                        color = Color(0xFF111111)
                    )
                }
            }

            // Tarjeta de Actividad Recomendada (si aplica)
            respuesta?.actividadPropuesta?.let { act ->
                Card(
                    colors = CardDefaults.cardColors(containerColor = Color(0xFFE3F2FD)),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(modifier = Modifier.padding(16.dp)) {
                        Text("Actividad recomendada", fontWeight = FontWeight.Bold, fontSize = 18.sp)
                        Text(act.titulo, fontSize = 20.sp, fontWeight = FontWeight.SemiBold)
                        Text("Entidad: ${act.entidad}", fontSize = 16.sp)
                        act.horario?.let { Text("Horario: $it", fontSize = 16.sp) }
                    }
                }
            }

            // Tarjeta de Formulario Preparado (sin envío definitivo)
            respuesta?.formularioPreparado?.let { form ->
                Card(
                    colors = CardDefaults.cardColors(containerColor = Color(0xFFE8F5E9)),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Text(
                            text = "FORMULARIO PREPARADO (NO ENVIADO)",
                            color = Color(0xFF1B5E20),
                            fontWeight = FontWeight.Bold,
                            fontSize = 18.sp
                        )
                        Text("Destino: ${form.entidadDestinataria}", fontSize = 16.sp)
                        HorizontalDivider()
                        form.campos.forEach { campo ->
                            key(campo.fieldId) {
                                Text(
                                    text = "• ${campo.labelOriginal}: ${campo.value ?: "Pendiente"}",
                                    fontSize = 18.sp,
                                    fontWeight = FontWeight.Medium
                                )
                            }
                        }
                    }
                }
            }

            // Mensaje de error si falla la red
            mensajeError?.let { err ->
                Text(
                    text = err,
                    color = Color(0xFFB00020),
                    fontSize = 16.sp,
                    fontWeight = FontWeight.Bold
                )
            }

            // Botón gigante de micrófono accesible
            Button(
                onClick = {
                    val permisoOk = ContextCompat.checkSelfPermission(
                        context, Manifest.permission.RECORD_AUDIO
                    ) == PackageManager.PERMISSION_GRANTED

                    if (!permisoOk) {
                        permisoAudioLauncher.launch(Manifest.permission.RECORD_AUDIO)
                        return@Button
                    }

                    if (!grabando) {
                        grabador.iniciarGrabacion()
                        grabando = true
                        mensajeError = null
                    } else {
                        grabando = false
                        val archivo = grabador.detenerGrabacion()
                        if (archivo != null) {
                            cargando = true
                            peticionJob?.cancel()
                            peticionJob = scope.launch {
                                try {
                                    val api = RetrofitClient.crearServicio(ipServidor)
                                    val (sPart, uPart, aPart) = prepararMultipartAudio(sessionId, userId, archivo)
                                    val resp = api.enviarVoz(sPart, uPart, aPart)
                                    procesarRespuesta(resp)
                                } catch (e: Exception) {
                                    mensajeError = "Error de conexión con el servidor: ${e.localizedMessage}"
                                } finally {
                                    cargando = false
                                    grabador.limpiarArchivo()
                                }
                            }
                        }
                    }
                },
                shape = CircleShape,
                colors = ButtonDefaults.buttonColors(
                    containerColor = if (grabando) Color(0xFFD32F2F) else Color(0xFF1565C0)
                ),
                modifier = Modifier
                    .size(140.dp)
                    .semantics {
                        contentDescription = if (grabando) "Detener grabación y enviar" else "Pulsar para hablar"
                    }
            ) {
                Text(
                    text = if (grabando) "ENVIAR" else "HABLAR",
                    fontSize = 22.sp,
                    fontWeight = FontWeight.Bold,
                    color = Color.White
                )
            }

            // Caja de texto auxiliar para probar los 4 turnos rápidamente sin micrófono
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                OutlinedTextField(
                    value = textoPrueba,
                    onValueChange = { textoPrueba = it },
                    label = { Text("Escribir prueba...") },
                    modifier = Modifier.weight(1f)
                )
                Button(
                    onClick = {
                        if (textoPrueba.isNotBlank()) {
                            val envio = textoPrueba
                            textoPrueba = ""
                            cargando = true
                            peticionJob?.cancel()
                            peticionJob = scope.launch {
                                try {
                                    val api = RetrofitClient.crearServicio(ipServidor)
                                    val resp = api.enviarTexto(PeticionTexto(sessionId, userId, envio))
                                    procesarRespuesta(resp)
                                } catch (e: Exception) {
                                    mensajeError = "Error de red: ${e.localizedMessage}"
                                } finally {
                                    cargando = false
                                }
                            }
                        }
                    }
                ) {
                    Text("Enviar")
                }
            }
        }
    }
}