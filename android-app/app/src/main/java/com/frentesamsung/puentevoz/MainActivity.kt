package com.frentesamsung.puentevoz

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.sizeIn
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import java.util.Locale
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Devices
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.core.net.toUri
import androidx.lifecycle.ViewModelProvider
import com.frentesamsung.puentevoz.ui.theme.EscalaTipografica
import com.frentesamsung.puentevoz.ui.theme.ModoTema
import com.frentesamsung.puentevoz.ui.theme.PuenteVozTheme
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val viewModel = ViewModelProvider(this)[PuenteVozViewModel::class.java]

        setContent {
            val uiState by viewModel.uiState.collectAsState()
            PuenteVozTheme(modoTema = uiState.modoTema) {
                PantallaPrincipalPuenteVoz(
                    uiState = uiState,
                    onNuevaConsulta = viewModel::nuevaConsulta,
                    onAlternarSilencio = viewModel::alternarSilencio,
                    onAlternarModoTema = viewModel::alternarModoTema,
                    onAlternarEscalaTipografica = viewModel::alternarEscalaTipografica,
                    onReintentarConexion = viewModel::reintentarConexion,
                    onDescartarError = viewModel::descartarError,
                    onRepetirUltimaRespuesta = viewModel::repetirUltimaRespuesta,
                    onIniciarGrabacion = viewModel::iniciarGrabacion,
                    onDetenerYEnviarGrabacion = viewModel::detenerYEnviarGrabacion,
                    onCancelarGrabacion = viewModel::cancelarGrabacion,
                    onPermisoMicrofonoDenegado = viewModel::mostrarErrorPermisoMicrofono,
                )
            }
        }
    }
}

@Composable
fun PantallaPrincipalPuenteVoz(
    uiState: PuenteVozUiState,
    onNuevaConsulta: () -> Unit,
    onAlternarSilencio: () -> Unit,
    onAlternarModoTema: () -> Unit,
    onAlternarEscalaTipografica: () -> Unit,
    onReintentarConexion: () -> Unit,
    onDescartarError: () -> Unit,
    onRepetirUltimaRespuesta: () -> Unit,
    onIniciarGrabacion: () -> Unit,
    onDetenerYEnviarGrabacion: () -> Unit,
    onCancelarGrabacion: () -> Unit,
    onPermisoMicrofonoDenegado: () -> Unit,
) {
    val context = LocalContext.current
    val listState = rememberLazyListState()
    val scope = rememberCoroutineScope()
    val colores = PuenteVozTheme.colores
    val factor = uiState.escalaTipografica.factor

    val permisoAudioLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { concedido ->
        if (concedido) {
            onIniciarGrabacion()
        } else {
            onPermisoMicrofonoDenegado()
        }
    }

    LaunchedEffect(uiState.mensajes.size) {
        if (uiState.mensajes.isNotEmpty()) {
            listState.animateScrollToItem(uiState.mensajes.lastIndex)
        }
    }

    val ultimoIndiceAsistente = uiState.mensajes.indexOfLast { !it.esUsuario }

    Scaffold(
        containerColor = colores.fondoPantalla,
        topBar = {
            CabeceraPuenteVoz(
                estadoConexion = uiState.estadoConexion,
                vozSilenciada = uiState.vozSilenciada,
                estaHablando = uiState.estaHablando,
                modoTema = uiState.modoTema,
                escala = uiState.escalaTipografica,
                ocupado = uiState.grabando || uiState.procesando,
                onReintentarConexion = onReintentarConexion,
                onAlternarSilencio = onAlternarSilencio,
                onAlternarModoTema = onAlternarModoTema,
                onAlternarEscala = onAlternarEscalaTipografica,
                onNuevaConsulta = onNuevaConsulta,
            )
        },
        bottomBar = {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(colores.panelInferiorFondo),
                contentAlignment = Alignment.TopCenter,
            ) {
                Column(
                    modifier = Modifier
                        .widthIn(max = 600.dp)
                        .fillMaxWidth(),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    val borrador = uiState.borrador
                    AnimatedVisibility(
                        visible = borrador != null,
                        enter = fadeIn() + slideInVertically { it },
                        exit = fadeOut() + slideOutVertically { it },
                    ) {
                        borrador?.let {
                            TarjetaBorradorInscripcion(borrador = it, factor = factor)
                        }
                    }

                    AnimatedVisibility(
                        visible = uiState.errorBanner != null,
                        enter = fadeIn() + slideInVertically { it },
                        exit = fadeOut() + slideOutVertically { it },
                    ) {
                        uiState.errorBanner?.let { mensaje ->
                            BannerErrorAmigable(
                                mensaje = mensaje,
                                factor = factor,
                                onReintentar = onReintentarConexion,
                                onDescartar = onDescartarError,
                            )
                        }
                    }

                    ZonaMicrofonoInferior(
                        grabando = uiState.grabando,
                        segundosGrabacion = uiState.segundosGrabacion,
                        procesando = uiState.procesando,
                        factor = factor,
                        onPulsarBotonPrincipal = {
                            if (uiState.grabando) {
                                onDetenerYEnviarGrabacion()
                            } else {
                                val permisoOk = ContextCompat.checkSelfPermission(
                                    context,
                                    Manifest.permission.RECORD_AUDIO,
                                ) == PackageManager.PERMISSION_GRANTED
                                if (permisoOk) {
                                    onIniciarGrabacion()
                                } else {
                                    permisoAudioLauncher.launch(Manifest.permission.RECORD_AUDIO)
                                }
                            }
                        },
                        onCancelarGrabacion = onCancelarGrabacion,
                    )
                }
            }
        },
    ) { padding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
            contentAlignment = Alignment.TopCenter,
        ) {
            Box(
                modifier = Modifier
                    .widthIn(max = 600.dp)
                    .fillMaxWidth()
                    .fillMaxHeight(),
                contentAlignment = Alignment.TopCenter,
            ) {
                if (uiState.mensajes.isEmpty()) {
                    EstadoVacioInicial(
                        estadoConexion = uiState.estadoConexion,
                        factor = factor,
                        modifier = Modifier.fillMaxSize(),
                    )
                } else {
                    Box(modifier = Modifier.fillMaxSize()) {
                        LazyColumn(
                            state = listState,
                            modifier = Modifier.fillMaxSize(),
                            contentPadding = PaddingValues(
                                horizontal = 16.dp,
                                vertical = 16.dp,
                            ),
                            verticalArrangement = Arrangement.spacedBy(14.dp),
                        ) {
                            itemsIndexed(
                                items = uiState.mensajes,
                                key = { _, item -> item.id },
                            ) { index, mensaje ->
                                AnimatedVisibility(
                                    visible = true,
                                    enter = fadeIn(animationSpec = tween(durationMillis = 350)) +
                                        slideInVertically(
                                            animationSpec = tween(durationMillis = 350),
                                            initialOffsetY = { it / 3 },
                                        ),
                                ) {
                                    if (mensaje.esUsuario) {
                                        BurbujaUsuario(
                                            mensaje = mensaje,
                                            factor = factor,
                                        )
                                    } else {
                                        BurbujaAsistente(
                                            mensaje = mensaje,
                                            mostrarRepetir = index == ultimoIndiceAsistente,
                                            estaHablando = uiState.estaHablando,
                                            factor = factor,
                                            onRepetir = onRepetirUltimaRespuesta,
                                            onAbrirPortal = { url ->
                                                try {
                                                    val intent =
                                                        Intent(Intent.ACTION_VIEW, url.toUri())
                                                    context.startActivity(intent)
                                                } catch (_: Exception) {
                                                }
                                            },
                                        )
                                    }
                                }
                            }
                        }

                        // Botón discreto para bajar al último mensaje SOLO si el usuario ha hecho scroll arriba, ubicado dentro del contenedor del chat
                        val puedeBajar by androidx.compose.runtime.remember {
                            androidx.compose.runtime.derivedStateOf { listState.firstVisibleItemIndex > 1 }
                        }
                        AnimatedVisibility(
                            visible = puedeBajar,
                            enter = fadeIn(),
                            exit = fadeOut(),
                            modifier = Modifier
                                .align(Alignment.BottomCenter)
                                .padding(bottom = 12.dp),
                        ) {
                            Surface(
                                color = colores.azulAccion,
                                shape = RoundedCornerShape(50),
                                shadowElevation = 6.dp,
                                modifier = Modifier
                                    .clip(RoundedCornerShape(50))
                                    .clickable(
                                        role = Role.Button,
                                        onClickLabel = "Bajar al último mensaje",
                                        onClick = {
                                            scope.launch {
                                                listState.animateScrollToItem(uiState.mensajes.lastIndex)
                                            }
                                        },
                                    ),
                            ) {
                                Row(
                                    modifier = Modifier.padding(
                                        horizontal = 14.dp,
                                        vertical = 8.dp,
                                    ),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                ) {
                                    Text(
                                        text = "↓ Ver mensaje reciente",
                                        color = Color.White,
                                        fontSize = (14 * factor).sp,
                                        fontWeight = FontWeight.Bold,
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun CabeceraPuenteVoz(
    estadoConexion: EstadoConexion,
    vozSilenciada: Boolean,
    estaHablando: Boolean,
    modoTema: ModoTema,
    escala: EscalaTipografica,
    ocupado: Boolean,
    onReintentarConexion: () -> Unit,
    onAlternarSilencio: () -> Unit,
    onAlternarModoTema: () -> Unit,
    onAlternarEscala: () -> Unit,
    onNuevaConsulta: () -> Unit,
) {
    val colores = PuenteVozTheme.colores

    Surface(
        color = colores.fondoCabecera,
        shadowElevation = 4.dp,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .statusBarsPadding()
                .padding(horizontal = 16.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Column(
                modifier = Modifier
                    .weight(1f)
                    .padding(end = 8.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Text(
                    text = "PuenteVoz",
                    fontSize = 22.sp,
                    fontWeight = FontWeight.Bold,
                    color = colores.textoCabecera,
                )
                PildoraEstadoConexion(
                    estado = estadoConexion,
                    onClick = onReintentarConexion,
                )
            }

            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                // Botón Silencio / Altavoz
                val colorBotonSilencio = when {
                    estaHablando -> colores.azulAccion
                    vozSilenciada -> colores.textoSecundario
                    else -> colores.fondoCabecera
                }
                val bordeSilencio = if (estaHablando) {
                    BorderStroke(2.dp, colores.azulAccion)
                } else {
                    BorderStroke(1.dp, colores.bordeBurbujaAsistente)
                }

                Surface(
                    color = colorBotonSilencio,
                    border = bordeSilencio,
                    shape = CircleShape,
                    modifier = Modifier
                        .size(48.dp)
                        .clip(CircleShape)
                        .clickable(
                            role = Role.Button,
                            onClickLabel = if (vozSilenciada) "Activar voz" else "Silenciar voz",
                            onClick = onAlternarSilencio,
                        )
                        .semantics {
                            contentDescription = if (vozSilenciada) {
                                "Voz silenciada. Pulsa para activar la voz"
                            } else if (estaHablando) {
                                "Reproduciendo voz. Pulsa para detener"
                            } else {
                                "Voz activa. Pulsa para silenciar"
                            }
                        },
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        if (estaHablando) {
                            OndasSonidoMiniAnimadas(
                                color = Color.White,
                                modifier = Modifier.size(width = 20.dp, height = 18.dp),
                            )
                        } else {
                            IconoAltavoz(
                                silenciado = vozSilenciada,
                                color = Color.White,
                                modifier = Modifier.size(24.dp),
                            )
                        }
                    }
                }

                // Botón Tamaño de Letra (Aa)
                Surface(
                    color = colores.fondoCabecera,
                    border = BorderStroke(1.dp, colores.bordeBurbujaAsistente),
                    shape = CircleShape,
                    modifier = Modifier
                        .size(48.dp)
                        .clip(CircleShape)
                        .clickable(
                            role = Role.Button,
                            onClickLabel = "Cambiar tamaño de letra",
                            onClick = onAlternarEscala,
                        )
                        .semantics {
                            contentDescription =
                                "Cambiar tamaño de letra. Nivel actual: ${escala.etiqueta}"
                        },
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Text(
                            text = escala.etiqueta,
                            fontSize = 15.sp,
                            fontWeight = FontWeight.Bold,
                            color = colores.textoCabecera,
                        )
                    }
                }

                // Botón Modo Oscuro / Claro
                Surface(
                    color = colores.fondoCabecera,
                    border = BorderStroke(1.dp, colores.bordeBurbujaAsistente),
                    shape = CircleShape,
                    modifier = Modifier
                        .size(48.dp)
                        .clip(CircleShape)
                        .clickable(
                            role = Role.Button,
                            onClickLabel = "Cambiar tema claro u oscuro",
                            onClick = onAlternarModoTema,
                        )
                        .semantics {
                            contentDescription =
                                "Cambiar tema claro u oscuro. Tema actual: ${modoTema.name.lowercase()}"
                        },
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        IconoModoTema(
                            modoTema = modoTema,
                            color = colores.textoCabecera,
                            modifier = Modifier.size(22.dp),
                        )
                    }
                }

                // Botón Nueva consulta
                Button(
                    onClick = onNuevaConsulta,
                    enabled = !ocupado,
                    colors = ButtonDefaults.buttonColors(
                        containerColor = colores.azulAccion,
                        contentColor = Color.White,
                        disabledContainerColor = colores.azulAccion.copy(alpha = 0.45f),
                        disabledContentColor = Color.White,
                    ),
                    shape = RoundedCornerShape(12.dp),
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
                    modifier = Modifier.defaultMinSize(minWidth = 48.dp, minHeight = 48.dp),
                ) {
                    Text(
                        text = "Nueva",
                        fontSize = 14.sp,
                        fontWeight = FontWeight.Bold,
                    )
                }
            }
        }
    }
}

@Composable
private fun PildoraEstadoConexion(
    estado: EstadoConexion,
    onClick: () -> Unit,
) {
    val colores = PuenteVozTheme.colores

    val (fondo, punto, textoColor, texto) = when (estado) {
        EstadoConexion.CONECTADO -> QuadEstado(
            colores.verdeFondo,
            colores.verdeEstado,
            colores.verdeEstado,
            "Conectado",
        )
        EstadoConexion.CONECTANDO -> QuadEstado(
            colores.ambarFondo,
            colores.ambarEstado,
            colores.ambarEstado,
            "Conectando...",
        )
        EstadoConexion.SIN_CONEXION -> QuadEstado(
            colores.rojoFondo,
            colores.rojoGrabacion,
            colores.rojoGrabacion,
            "Sin conexión",
        )
    }

    val mod = if (estado == EstadoConexion.SIN_CONEXION) {
        Modifier
            .clip(RoundedCornerShape(50))
            .clickable(
                role = Role.Button,
                onClickLabel = "Reintentar conexión con el servidor",
                onClick = onClick,
            )
    } else {
        Modifier
    }

    Surface(
        color = fondo,
        shape = RoundedCornerShape(50),
        modifier = mod,
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Canvas(modifier = Modifier.size(9.dp)) {
                drawCircle(color = punto)
            }
            Text(
                text = texto,
                fontSize = 13.sp,
                fontWeight = FontWeight.Bold,
                color = textoColor,
            )
        }
    }
}

private data class QuadEstado(
    val fondo: Color,
    val punto: Color,
    val textoColor: Color,
    val texto: String,
)

@Composable
private fun BannerErrorAmigable(
    mensaje: String,
    factor: Float,
    onReintentar: () -> Unit,
    onDescartar: () -> Unit,
) {
    val colores = PuenteVozTheme.colores

    Surface(
        color = colores.rojoFondo,
        border = BorderStroke(1.dp, colores.rojoGrabacion.copy(alpha = 0.35f)),
        shape = RoundedCornerShape(14.dp),
        shadowElevation = 4.dp,
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 6.dp),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Text(
                text = mensaje,
                color = colores.rojoGrabacion,
                fontSize = (15 * factor).sp,
                lineHeight = (20 * factor).sp,
                fontWeight = FontWeight.Medium,
                modifier = Modifier.weight(1f),
            )

            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Button(
                    onClick = onReintentar,
                    colors = ButtonDefaults.buttonColors(
                        containerColor = colores.rojoGrabacion,
                        contentColor = Color.White,
                    ),
                    shape = RoundedCornerShape(10.dp),
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                    modifier = Modifier.defaultMinSize(minHeight = 40.dp),
                ) {
                    Text(
                        text = "Reintentar",
                        fontSize = (14 * factor).sp,
                        fontWeight = FontWeight.Bold,
                    )
                }

                Surface(
                    color = Color.Transparent,
                    shape = CircleShape,
                    modifier = Modifier
                        .size(36.dp)
                        .clip(CircleShape)
                        .clickable(
                            role = Role.Button,
                            onClickLabel = "Descartar aviso de error",
                            onClick = onDescartar,
                        ),
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        IconoCerrar(
                            color = colores.rojoGrabacion,
                            modifier = Modifier.size(18.dp),
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun EstadoVacioInicial(
    estadoConexion: EstadoConexion,
    factor: Float,
    modifier: Modifier = Modifier,
) {
    val colores = PuenteVozTheme.colores

    Box(
        modifier = modifier.padding(24.dp),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            if (estadoConexion == EstadoConexion.CONECTANDO) {
                CircularProgressIndicator(
                    color = colores.azulAccion,
                    strokeWidth = 4.dp,
                    modifier = Modifier.size(48.dp),
                )
                Text(
                    text = "Conectando con PuenteVoz...",
                    fontSize = (20 * factor).sp,
                    fontWeight = FontWeight.SemiBold,
                    color = colores.textoAsistente,
                    textAlign = TextAlign.Center,
                )
            } else {
                Text(
                    text = "Cuando esté conectado, podrás pulsar el botón azul para hablar con PuenteVoz.",
                    fontSize = (20 * factor).sp,
                    lineHeight = (28 * factor).sp,
                    color = colores.textoSecundario,
                    textAlign = TextAlign.Center,
                )
            }
        }
    }
}

@Composable
private fun BurbujaUsuario(
    mensaje: MensajeChat,
    factor: Float,
) {
    val colores = PuenteVozTheme.colores

    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.End,
    ) {
        Surface(
            color = colores.burbujaUsuario,
            shape = RoundedCornerShape(
                topStart = 20.dp,
                topEnd = 20.dp,
                bottomStart = 20.dp,
                bottomEnd = 4.dp,
            ),
            modifier = Modifier.widthIn(min = 120.dp, max = 280.dp),
        ) {
            Column(
                modifier = Modifier.padding(horizontal = 18.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Text(
                    text = "Tú",
                    fontSize = (14 * factor).sp,
                    fontWeight = FontWeight.Bold,
                    color = colores.textoUsuario,
                )
                Text(
                    text = "«${mensaje.texto}»",
                    fontSize = (20 * factor).sp,
                    lineHeight = (28 * factor).sp,
                    color = colores.textoUsuario,
                )
            }
        }
    }
}

@Composable
private fun BurbujaAsistente(
    mensaje: MensajeChat,
    mostrarRepetir: Boolean,
    estaHablando: Boolean,
    factor: Float,
    onRepetir: () -> Unit,
    onAbrirPortal: (String) -> Unit,
) {
    val colores = PuenteVozTheme.colores
    val propuesta = mensaje.propuesta
    val urlDestino = mensaje.urlPortal?.takeIf { it.isNotBlank() }
        ?: propuesta?.urlTramite?.takeIf { it.isNotBlank() }
        ?: propuesta?.urlFuente?.takeIf { it.isNotBlank() }

    val urlValida = urlDestino?.takeIf {
        it.startsWith("http://", ignoreCase = true) ||
            it.startsWith("https://", ignoreCase = true)
    }

    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.Start,
    ) {
        Surface(
            color = colores.burbujaAsistente,
            border = BorderStroke(1.dp, colores.bordeBurbujaAsistente),
            shadowElevation = 2.dp,
            shape = RoundedCornerShape(
                topStart = 20.dp,
                topEnd = 20.dp,
                bottomStart = 4.dp,
                bottomEnd = 20.dp,
            ),
            modifier = Modifier.fillMaxWidth(0.92f),
        ) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        text = "PuenteVoz",
                        fontSize = (15 * factor).sp,
                        fontWeight = FontWeight.Bold,
                        color = colores.azulAccion,
                    )

                    if (estaHablando && mostrarRepetir) {
                        PildoraHablandoAnimada(factor = factor)
                    }
                }

                Text(
                    text = mensaje.texto,
                    fontSize = (21 * factor).sp,
                    lineHeight = (29 * factor).sp,
                    color = colores.textoAsistente,
                )

                mensaje.motivo?.takeIf { it.isNotBlank() }?.let { motivo ->
                    Text(
                        text = motivo,
                        fontSize = (16 * factor).sp,
                        lineHeight = (23 * factor).sp,
                        color = colores.textoSecundario,
                    )
                }

                if (propuesta != null || urlValida != null) {
                    TarjetaPropuestaIntegrada(
                        propuesta = propuesta,
                        urlPortal = urlValida,
                        factor = factor,
                        onAbrirPortal = onAbrirPortal,
                    )
                }

                if (mostrarRepetir) {
                    OutlinedButton(
                        onClick = onRepetir,
                        border = BorderStroke(1.5.dp, colores.azulAccion),
                        shape = RoundedCornerShape(12.dp),
                        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 10.dp),
                        modifier = Modifier
                            .fillMaxWidth()
                            .defaultMinSize(minHeight = 48.dp),
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            IconoAltavoz(
                                silenciado = false,
                                color = colores.azulAccion,
                                modifier = Modifier.size(20.dp),
                            )
                            Text(
                                text = "Escuchar de nuevo",
                                fontSize = (16 * factor).sp,
                                fontWeight = FontWeight.Bold,
                                color = colores.azulAccion,
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun PildoraHablandoAnimada(
    factor: Float,
    modifier: Modifier = Modifier,
) {
    val colores = PuenteVozTheme.colores

    Surface(
        color = colores.azulAccion.copy(alpha = 0.12f),
        border = BorderStroke(1.dp, colores.azulAccion.copy(alpha = 0.4f)),
        shape = RoundedCornerShape(50),
        modifier = modifier,
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            OndasSonidoMiniAnimadas(
                color = colores.azulAccion,
                modifier = Modifier.size(width = 16.dp, height = 14.dp),
            )
            Text(
                text = "Hablando...",
                fontSize = (13 * factor).sp,
                fontWeight = FontWeight.Bold,
                color = colores.azulAccion,
            )
        }
    }
}

@Composable
private fun OndasSonidoMiniAnimadas(
    color: Color,
    modifier: Modifier = Modifier,
) {
    val transicion = rememberInfiniteTransition(label = "ondas_hablando")
    val altura1 by transicion.animateFloat(
        initialValue = 0.3f,
        targetValue = 1.0f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 400, easing = LinearEasing),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "bar_1",
    )
    val altura2 by transicion.animateFloat(
        initialValue = 0.8f,
        targetValue = 0.2f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 500, easing = LinearEasing),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "bar_2",
    )
    val altura3 by transicion.animateFloat(
        initialValue = 0.4f,
        targetValue = 0.9f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 450, easing = LinearEasing),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "bar_3",
    )

    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val barWidth = w / 5f
        val spacing = barWidth * 0.5f

        val barras = listOf(altura1, altura2, altura3)
        barras.forEachIndexed { i, factorBar ->
            val barHeight = (h * factorBar).coerceAtLeast(3.dp.toPx())
            val x = i * (barWidth + spacing) + spacing / 2
            val y = (h - barHeight) / 2
            drawRoundRect(
                color = color,
                topLeft = Offset(x, y),
                size = Size(barWidth, barHeight),
                cornerRadius = CornerRadius(barWidth / 2, barWidth / 2),
            )
        }
    }
}

@Composable
private fun TarjetaBorradorInscripcion(
    borrador: BorradorInscripcion,
    factor: Float,
) {
    val colores = PuenteVozTheme.colores
    Surface(
        color = colores.tarjetaPropuesta,
        border = BorderStroke(1.dp, colores.bordeTarjetaPropuesta),
        shape = RoundedCornerShape(14.dp),
        shadowElevation = 3.dp,
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 6.dp),
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                IconoFormularioBorrador(
                    color = colores.azulAccion,
                    modifier = Modifier.size((18 * factor).dp),
                )
                Text(
                    text = "Borrador de inscripción",
                    fontSize = (16 * factor).sp,
                    fontWeight = FontWeight.Bold,
                    color = colores.azulAccion,
                )
            }

            Column(
                modifier = Modifier.heightIn(max = 220.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                borrador.campos.forEach { campo ->
                    val estaConfirmado = campo in borrador.confirmados

                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(
                                color = colores.burbujaAsistente,
                                shape = RoundedCornerShape(8.dp),
                            )
                            .padding(horizontal = 10.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Text(
                            text = campo.replaceFirstChar {
                                if (it.isLowerCase()) it.titlecase(Locale.getDefault()) else it.toString()
                            },
                            fontSize = (14 * factor).sp,
                            fontWeight = FontWeight.Medium,
                            color = colores.textoAsistente,
                            modifier = Modifier.weight(1f),
                        )

                        Surface(
                            color = if (estaConfirmado) colores.verdeFondo else colores.ambarFondo,
                            shape = RoundedCornerShape(10.dp),
                            modifier = Modifier.weight(1f, fill = false),
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(4.dp),
                            ) {
                                Text(
                                    text = if (estaConfirmado) borrador.valores[campo] ?: "Confirmado" else "Sin preparar",
                                    fontSize = (12 * factor).sp,
                                    fontWeight = FontWeight.Bold,
                                    color = if (estaConfirmado) colores.textoAsistente else colores.ambarEstado,
                                    modifier = Modifier.weight(1f, fill = false),
                                )
                                if (estaConfirmado) {
                                    Canvas(
                                        modifier = Modifier.size((14 * factor).dp)
                                            .semantics { contentDescription = "Confirmado" },
                                    ) {
                                        val marca = Path().apply {
                                            moveTo(size.width * 0.15f, size.height * 0.55f)
                                            lineTo(size.width * 0.4f, size.height * 0.8f)
                                            lineTo(size.width * 0.87f, size.height * 0.23f)
                                        }
                                        drawPath(marca, colores.verdeEstado,
                                            style = Stroke(width = 2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun TarjetaPropuestaIntegrada(
    propuesta: PropuestaOficial?,
    urlPortal: String?,
    factor: Float,
    onAbrirPortal: (String) -> Unit,
) {
    val colores = PuenteVozTheme.colores
    val esTramite = propuesta?.tramite == true

    Surface(
        color = colores.tarjetaPropuesta,
        border = BorderStroke(1.dp, colores.bordeTarjetaPropuesta),
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                if (esTramite) {
                    IconoTramiteOficial(
                        color = colores.azulAccion,
                        modifier = Modifier.size((16 * factor).dp),
                    )
                } else {
                    IconoActividadRecomendada(
                        color = colores.azulAccion,
                        modifier = Modifier.size((16 * factor).dp),
                    )
                }
                Text(
                    text = if (esTramite) "Trámite oficial localizado" else "Actividad recomendada",
                    fontSize = (14 * factor).sp,
                    fontWeight = FontWeight.Bold,
                    color = colores.azulAccion,
                )
            }

            propuesta?.nombre?.takeIf { it.isNotBlank() }?.let { nombre ->
                Text(
                    text = nombre,
                    fontSize = (19 * factor).sp,
                    lineHeight = (26 * factor).sp,
                    fontWeight = FontWeight.Bold,
                    color = colores.textoAsistente,
                )
            }

            propuesta?.centro?.takeIf { it.isNotBlank() }?.let { centro ->
                Text(
                    text = "Centro: $centro",
                    fontSize = (16 * factor).sp,
                    lineHeight = (22 * factor).sp,
                    color = colores.textoAsistente,
                )
            }

            propuesta?.fechaInicio?.takeIf { it.isNotBlank() }?.let { fecha ->
                Text(
                    text = "Inicio: $fecha",
                    fontSize = (16 * factor).sp,
                    lineHeight = (22 * factor).sp,
                    color = colores.textoAsistente,
                )
            }

            if (urlPortal != null) {
                Spacer(modifier = Modifier.height(4.dp))
                Button(
                    onClick = { onAbrirPortal(urlPortal) },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = colores.azulAccion,
                        contentColor = Color.White,
                    ),
                    shape = RoundedCornerShape(12.dp),
                    modifier = Modifier
                        .widthIn(min = 220.dp, max = 320.dp)
                        .fillMaxWidth()
                        .defaultMinSize(minHeight = 52.dp),
                ) {
                    Text(
                        text = "Abrir portal oficial",
                        fontSize = (17 * factor).sp,
                        fontWeight = FontWeight.Bold,
                    )
                }
            }
        }
    }
}

@Composable
private fun ZonaMicrofonoInferior(
    grabando: Boolean,
    segundosGrabacion: Int,
    procesando: Boolean,
    factor: Float,
    onPulsarBotonPrincipal: () -> Unit,
    onCancelarGrabacion: () -> Unit,
) {
    val haptic = LocalHapticFeedback.current
    val colores = PuenteVozTheme.colores

    Surface(
        color = colores.panelInferiorFondo,
        shadowElevation = 12.dp,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .navigationBarsPadding(),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            HorizontalDivider(color = colores.bordeInferior)

            if (procesando) {
                LinearProgressIndicator(
                    color = colores.azulAccion,
                    trackColor = colores.burbujaUsuario,
                    modifier = Modifier.fillMaxWidth(),
                )
            }

            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 20.dp, vertical = 12.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                val textoEstado = when {
                    procesando -> "Procesando tu voz..."
                    grabando -> "Escuchando... ${formatearDuracion(segundosGrabacion)} / 00:30"
                    else -> "Pulsa el botón azul para hablar"
                }

                Text(
                    text = textoEstado,
                    fontSize = (18 * factor).sp,
                    fontWeight = FontWeight.SemiBold,
                    color = if (grabando) colores.rojoGrabacion else colores.textoAsistente,
                    textAlign = TextAlign.Center,
                )

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.Center,
                ) {
                    if (grabando) {
                        Spacer(modifier = Modifier.width(12.dp))
                    }

                    Box(
                        contentAlignment = Alignment.Center,
                        modifier = Modifier.size(148.dp),
                    ) {
                        if (grabando) {
                            OndasGrabacionActiva(
                                color = colores.rojoGrabacion,
                                modifier = Modifier.fillMaxSize(),
                            )
                        }

                        Button(
                            enabled = !procesando,
                            onClick = {
                                haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                                onPulsarBotonPrincipal()
                            },
                            shape = CircleShape,
                            colors = ButtonDefaults.buttonColors(
                                containerColor = if (grabando) colores.rojoGrabacion else colores.azulAccion,
                                contentColor = Color.White,
                                disabledContainerColor = colores.azulAccion.copy(alpha = 0.45f),
                                disabledContentColor = Color.White,
                            ),
                            elevation = ButtonDefaults.buttonElevation(
                                defaultElevation = 6.dp,
                                pressedElevation = 2.dp,
                            ),
                            modifier = Modifier
                                .size(126.dp)
                                .semantics {
                                    contentDescription = if (grabando) {
                                        "Detener grabación y enviar"
                                    } else {
                                        "Pulsar para hablar"
                                    }
                                },
                        ) {
                            Column(
                                horizontalAlignment = Alignment.CenterHorizontally,
                                verticalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                if (grabando) {
                                    IconoDetener(
                                        color = Color.White,
                                        modifier = Modifier.size(30.dp),
                                    )
                                    Text(
                                        text = "ENVIAR",
                                        fontSize = (18 * factor).sp,
                                        fontWeight = FontWeight.Bold,
                                    )
                                } else {
                                    IconoMicrofono(
                                        color = Color.White,
                                        modifier = Modifier.size(34.dp),
                                    )
                                    Text(
                                        text = if (procesando) "..." else "HABLAR",
                                        fontSize = (18 * factor).sp,
                                        fontWeight = FontWeight.Bold,
                                    )
                                }
                            }
                        }
                    }

                    AnimatedVisibility(
                        visible = grabando,
                        enter = fadeIn(),
                        exit = fadeOut(),
                    ) {
                        OutlinedButton(
                            onClick = {
                                haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                                onCancelarGrabacion()
                            },
                            border = BorderStroke(1.5.dp, colores.rojoGrabacion),
                            shape = RoundedCornerShape(14.dp),
                            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
                            modifier = Modifier
                                .padding(start = 12.dp)
                                .sizeIn(minWidth = 104.dp, minHeight = 56.dp),
                        ) {
                            Text(
                                text = "Cancelar",
                                fontSize = (17 * factor).sp,
                                fontWeight = FontWeight.Bold,
                                color = colores.rojoGrabacion,
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun OndasGrabacionActiva(
    color: Color,
    modifier: Modifier = Modifier,
) {
    val transicion = rememberInfiniteTransition(label = "ondas_grabacion")
    val progresoUno by transicion.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 1500, easing = LinearEasing),
            repeatMode = RepeatMode.Restart,
        ),
        label = "onda_1",
    )
    val progresoDos by transicion.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            animation = tween(
                durationMillis = 1500,
                delayMillis = 750,
                easing = LinearEasing,
            ),
            repeatMode = RepeatMode.Restart,
        ),
        label = "onda_2",
    )

    Canvas(modifier = modifier) {
        val radioBase = size.minDimension * 0.42f
        val radioMaximo = size.minDimension * 0.50f

        listOf(progresoUno, progresoDos).forEach { progreso ->
            val radio = radioBase + (radioMaximo - radioBase) * progreso
            val alpha = (1f - progreso) * 0.45f
            drawCircle(
                color = color.copy(alpha = alpha),
                radius = radio,
                style = Stroke(width = 6.dp.toPx()),
            )
        }
    }
}

@Composable
private fun IconoAltavoz(
    silenciado: Boolean,
    color: Color,
    modifier: Modifier = Modifier,
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val stroke = w * 0.10f

        val cuerpo = Path().apply {
            moveTo(w * 0.14f, h * 0.36f)
            lineTo(w * 0.32f, h * 0.36f)
            lineTo(w * 0.54f, h * 0.18f)
            lineTo(w * 0.54f, h * 0.82f)
            lineTo(w * 0.32f, h * 0.64f)
            lineTo(w * 0.14f, h * 0.64f)
            close()
        }
        drawPath(path = cuerpo, color = color)

        if (silenciado) {
            drawLine(
                color = color,
                start = Offset(w * 0.68f, h * 0.35f),
                end = Offset(w * 0.90f, h * 0.65f),
                strokeWidth = stroke,
                cap = StrokeCap.Round,
            )
            drawLine(
                color = color,
                start = Offset(w * 0.90f, h * 0.35f),
                end = Offset(w * 0.68f, h * 0.65f),
                strokeWidth = stroke,
                cap = StrokeCap.Round,
            )
        } else {
            drawArc(
                color = color,
                startAngle = -45f,
                sweepAngle = 90f,
                useCenter = false,
                topLeft = Offset(w * 0.50f, h * 0.30f),
                size = Size(w * 0.24f, h * 0.40f),
                style = Stroke(width = stroke, cap = StrokeCap.Round, join = StrokeJoin.Round),
            )
            drawArc(
                color = color,
                startAngle = -50f,
                sweepAngle = 100f,
                useCenter = false,
                topLeft = Offset(w * 0.54f, h * 0.16f),
                size = Size(w * 0.36f, h * 0.68f),
                style = Stroke(width = stroke, cap = StrokeCap.Round, join = StrokeJoin.Round),
            )
        }
    }
}

@Composable
private fun IconoModoTema(
    modoTema: ModoTema,
    color: Color,
    modifier: Modifier = Modifier,
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val stroke = w * 0.10f

        when (modoTema) {
            ModoTema.SISTEMA -> {
                // Mitad Sol / Mitad Luna
                drawCircle(
                    color = color,
                    radius = w * 0.30f,
                    style = Stroke(width = stroke),
                )
                val pathHalf = Path().apply {
                    moveTo(w * 0.5f, h * 0.2f)
                    arcTo(
                        rect = androidx.compose.ui.geometry.Rect(
                            w * 0.2f,
                            h * 0.2f,
                            w * 0.8f,
                            h * 0.8f
                        ),
                        startAngleDegrees = -90f,
                        sweepAngleDegrees = 180f,
                        forceMoveTo = false,
                    )
                    close()
                }
                drawPath(path = pathHalf, color = color)
            }

            ModoTema.CLARO -> {
                // Sol
                drawCircle(
                    color = color,
                    radius = w * 0.22f,
                    style = Stroke(width = stroke),
                )
                for (i in 0 until 8) {
                    val angle = Math.toRadians((i * 45).toDouble())
                    val x1 = (w / 2) + (w * 0.32f * kotlin.math.cos(angle)).toFloat()
                    val y1 = (h / 2) + (h * 0.32f * kotlin.math.sin(angle)).toFloat()
                    val x2 = (w / 2) + (w * 0.44f * kotlin.math.cos(angle)).toFloat()
                    val y2 = (h / 2) + (h * 0.44f * kotlin.math.sin(angle)).toFloat()
                    drawLine(
                        color = color,
                        start = Offset(x1, y1),
                        end = Offset(x2, y2),
                        strokeWidth = stroke,
                        cap = StrokeCap.Round,
                    )
                }
            }

            ModoTema.OSCURO -> {
                // Luna creciente
                val pathMoon = Path().apply {
                    moveTo(w * 0.65f, h * 0.15f)
                    cubicTo(
                        w * 0.25f, h * 0.20f,
                        w * 0.25f, h * 0.80f,
                        w * 0.65f, h * 0.85f,
                    )
                    cubicTo(
                        w * 0.40f, h * 0.70f,
                        w * 0.40f, h * 0.30f,
                        w * 0.65f, h * 0.15f,
                    )
                    close()
                }
                drawPath(path = pathMoon, color = color)
            }
        }
    }
}

@Composable
private fun IconoFormularioBorrador(
    color: Color,
    modifier: Modifier = Modifier,
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val stroke = w * 0.12f

        drawRoundRect(
            color = color,
            topLeft = Offset(w * 0.2f, h * 0.18f),
            size = Size(w * 0.6f, h * 0.72f),
            cornerRadius = CornerRadius(w * 0.08f, w * 0.08f),
            style = Stroke(width = stroke),
        )
        drawRoundRect(
            color = color,
            topLeft = Offset(w * 0.38f, h * 0.08f),
            size = Size(w * 0.24f, h * 0.16f),
            cornerRadius = CornerRadius(w * 0.04f, w * 0.04f),
        )
        drawLine(
            color = color,
            start = Offset(w * 0.32f, h * 0.40f),
            end = Offset(w * 0.68f, h * 0.40f),
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )
        drawLine(
            color = color,
            start = Offset(w * 0.32f, h * 0.58f),
            end = Offset(w * 0.68f, h * 0.58f),
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )
        drawLine(
            color = color,
            start = Offset(w * 0.32f, h * 0.76f),
            end = Offset(w * 0.52f, h * 0.76f),
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )
    }
}

@Composable
private fun IconoTramiteOficial(
    color: Color,
    modifier: Modifier = Modifier,
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val stroke = w * 0.12f

        // Documento con pliegue
        drawRoundRect(
            color = color,
            topLeft = Offset(w * 0.2f, h * 0.1f),
            size = Size(w * 0.6f, h * 0.8f),
            cornerRadius = CornerRadius(w * 0.08f, w * 0.08f),
            style = Stroke(width = stroke),
        )
        // Líneas de texto oficial
        drawLine(
            color = color,
            start = Offset(w * 0.35f, h * 0.32f),
            end = Offset(w * 0.65f, h * 0.32f),
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )
        drawLine(
            color = color,
            start = Offset(w * 0.35f, h * 0.50f),
            end = Offset(w * 0.65f, h * 0.50f),
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )
        drawLine(
            color = color,
            start = Offset(w * 0.35f, h * 0.68f),
            end = Offset(w * 0.52f, h * 0.68f),
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )
    }
}

@Composable
private fun IconoActividadRecomendada(
    color: Color,
    modifier: Modifier = Modifier,
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val stroke = w * 0.12f

        // Calendario / Actividad
        drawRoundRect(
            color = color,
            topLeft = Offset(w * 0.15f, h * 0.2f),
            size = Size(w * 0.7f, h * 0.68f),
            cornerRadius = CornerRadius(w * 0.1f, w * 0.1f),
            style = Stroke(width = stroke),
        )
        // Barra superior calendario
        drawLine(
            color = color,
            start = Offset(w * 0.15f, h * 0.4f),
            end = Offset(w * 0.85f, h * 0.4f),
            strokeWidth = stroke,
        )
        // Anillas superiores
        drawLine(
            color = color,
            start = Offset(w * 0.35f, h * 0.12f),
            end = Offset(w * 0.35f, h * 0.24f),
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )
        drawLine(
            color = color,
            start = Offset(w * 0.65f, h * 0.12f),
            end = Offset(w * 0.65f, h * 0.24f),
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )
    }
}

@Composable
private fun IconoCerrar(
    color: Color,
    modifier: Modifier = Modifier,
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val stroke = w * 0.14f
        drawLine(
            color = color,
            start = Offset(w * 0.2f, h * 0.2f),
            end = Offset(w * 0.8f, h * 0.8f),
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )
        drawLine(
            color = color,
            start = Offset(w * 0.8f, h * 0.2f),
            end = Offset(w * 0.2f, h * 0.8f),
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )
    }
}

@Composable
private fun IconoMicrofono(
    color: Color,
    modifier: Modifier = Modifier,
) {
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val stroke = w * 0.11f

        drawRoundRect(
            color = color,
            topLeft = Offset(w * 0.34f, h * 0.10f),
            size = Size(w * 0.32f, h * 0.46f),
            cornerRadius = CornerRadius(w * 0.16f, w * 0.16f),
        )

        drawArc(
            color = color,
            startAngle = 0f,
            sweepAngle = 180f,
            useCenter = false,
            topLeft = Offset(w * 0.22f, h * 0.26f),
            size = Size(w * 0.56f, h * 0.44f),
            style = Stroke(width = stroke, cap = StrokeCap.Round),
        )

        drawLine(
            color = color,
            start = Offset(w * 0.5f, h * 0.70f),
            end = Offset(w * 0.5f, h * 0.88f),
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )

        drawLine(
            color = color,
            start = Offset(w * 0.32f, h * 0.88f),
            end = Offset(w * 0.68f, h * 0.88f),
            strokeWidth = stroke,
            cap = StrokeCap.Round,
        )
    }
}

@Composable
private fun IconoDetener(
    color: Color,
    modifier: Modifier = Modifier,
) {
    Canvas(modifier = modifier) {
        val lado = size.minDimension * 0.72f
        val margen = (size.minDimension - lado) / 2f
        drawRoundRect(
            color = color,
            topLeft = Offset(margen, margen),
            size = Size(lado, lado),
            cornerRadius = CornerRadius(lado * 0.2f, lado * 0.2f),
        )
    }
}

private fun formatearDuracion(segundos: Int): String {
    val acotado = segundos.coerceIn(0, 59)
    val textoSegundos = acotado.toString().padStart(2, '0')
    return "00:$textoSegundos"
}

@Preview(name = "Conversación Modo Claro Phone", device = Devices.PHONE, showSystemUi = true)
@Composable
private fun PuenteVozConversacionPhonePreview() {
    PuenteVozTheme(modoTema = ModoTema.CLARO) {
        PantallaPrincipalPuenteVoz(
            uiState = PuenteVozUiState(
                estadoConexion = EstadoConexion.CONECTADO,
                sesionId = "demo-1",
                estaHablando = true,
                mensajes = listOf(
                    MensajeChat(
                        id = "1",
                        esUsuario = true,
                        texto = "Quiero un taller de informática para mayores",
                    ),
                    MensajeChat(
                        id = "2",
                        esUsuario = false,
                        texto = "He encontrado este taller en tu barrio:",
                        propuesta = PropuestaOficial(
                            id = "act-1",
                            nombre = "Informática básica y móvil",
                            centro = "CMAPM Benimaclet",
                            fechaInicio = "15 de enero",
                            urlTramite = "https://www.valencia.es",
                            tramite = false,
                        ),
                        urlPortal = "https://www.valencia.es",
                    ),
                ),
            ),
            onNuevaConsulta = {},
            onAlternarSilencio = {},
            onAlternarModoTema = {},
            onAlternarEscalaTipografica = {},
            onReintentarConexion = {},
            onDescartarError = {},
            onRepetirUltimaRespuesta = {},
            onIniciarGrabacion = {},
            onDetenerYEnviarGrabacion = {},
            onCancelarGrabacion = {},
            onPermisoMicrofonoDenegado = {},
        )
    }
}

@Preview(name = "Conversación Modo Oscuro Phone", device = Devices.PHONE, showSystemUi = true)
@Composable
private fun PuenteVozConversacionDarkPreview() {
    PuenteVozTheme(modoTema = ModoTema.OSCURO) {
        PantallaPrincipalPuenteVoz(
            uiState = PuenteVozUiState(
                estadoConexion = EstadoConexion.CONECTADO,
                sesionId = "demo-1",
                escalaTipografica = EscalaTipografica.GRANDE,
                mensajes = listOf(
                    MensajeChat(
                        id = "1",
                        esUsuario = true,
                        texto = "Necesito la cita previa para la dependencia",
                    ),
                    MensajeChat(
                        id = "2",
                        esUsuario = false,
                        texto = "He localizado la gestión oficial de cita previa:",
                        propuesta = PropuestaOficial(
                            id = "act-2",
                            nombre = "Solicitud de cita para valoración de dependencia",
                            centro = "Servicios Sociales Municipales",
                            fechaInicio = "Disponible hoy",
                            urlTramite = "https://www.valencia.es",
                            tramite = true,
                        ),
                        urlPortal = "https://www.valencia.es",
                    ),
                ),
            ),
            onNuevaConsulta = {},
            onAlternarSilencio = {},
            onAlternarModoTema = {},
            onAlternarEscalaTipografica = {},
            onReintentarConexion = {},
            onDescartarError = {},
            onRepetirUltimaRespuesta = {},
            onIniciarGrabacion = {},
            onDetenerYEnviarGrabacion = {},
            onCancelarGrabacion = {},
            onPermisoMicrofonoDenegado = {},
        )
    }
}

@Preview(name = "Grabación Activa Tablet", device = Devices.TABLET, showSystemUi = true)
@Composable
private fun PuenteVozGrabandoTabletPreview() {
    PuenteVozTheme(modoTema = ModoTema.CLARO) {
        PantallaPrincipalPuenteVoz(
            uiState = PuenteVozUiState(
                estadoConexion = EstadoConexion.SIN_CONEXION,
                grabando = true,
                segundosGrabacion = 8,
                vozSilenciada = true,
                errorBanner = "No puedo conectar con el servidor de PuenteVoz. Comprueba que estás en la misma red Wi-Fi.",
                mensajes = listOf(
                    MensajeChat(
                        id = "1",
                        esUsuario = false,
                        texto = "¿En qué puedo ayudarte?",
                    ),
                ),
            ),
            onNuevaConsulta = {},
            onAlternarSilencio = {},
            onAlternarModoTema = {},
            onAlternarEscalaTipografica = {},
            onReintentarConexion = {},
            onDescartarError = {},
            onRepetirUltimaRespuesta = {},
            onIniciarGrabacion = {},
            onDetenerYEnviarGrabacion = {},
            onCancelarGrabacion = {},
            onPermisoMicrofonoDenegado = {},
        )
    }
}
