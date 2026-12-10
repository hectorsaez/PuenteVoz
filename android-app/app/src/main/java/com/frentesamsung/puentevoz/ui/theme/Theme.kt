package com.frentesamsung.puentevoz.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color

enum class ModoTema {
    SISTEMA,
    CLARO,
    OSCURO,
}

enum class EscalaTipografica(val factor: Float, val etiqueta: String) {
    NORMAL(1.0f, "Aa"),
    GRANDE(1.2f, "Aa+"),
    EXTRA_GRANDE(1.4f, "Aa++"),
}

data class ColoresPuenteVoz(
    val fondoPantalla: Color,
    val fondoCabecera: Color,
    val textoCabecera: Color,
    val burbujaAsistente: Color,
    val bordeBurbujaAsistente: Color,
    val textoAsistente: Color,
    val burbujaUsuario: Color,
    val textoUsuario: Color,
    val tarjetaPropuesta: Color,
    val bordeTarjetaPropuesta: Color,
    val textoSecundario: Color,
    val azulAccion: Color,
    val rojoGrabacion: Color,
    val rojoFondo: Color,
    val verdeEstado: Color,
    val verdeFondo: Color,
    val ambarEstado: Color,
    val ambarFondo: Color,
    val panelInferiorFondo: Color,
    val bordeInferior: Color,
)

val PuenteVozLightColores = ColoresPuenteVoz(
    fondoPantalla = PuenteVozFondoLight,
    fondoCabecera = PuenteVozMarinoLight,
    textoCabecera = Color.White,
    burbujaAsistente = PuenteVozBurbujaAsistenteLight,
    bordeBurbujaAsistente = PuenteVozBordeSutilLight,
    textoAsistente = PuenteVozTextoAsistenteLight,
    burbujaUsuario = PuenteVozBurbujaUsuarioLight,
    textoUsuario = PuenteVozTextoUsuarioLight,
    tarjetaPropuesta = PuenteVozTarjetaPropuestaLight,
    bordeTarjetaPropuesta = PuenteVozTarjetaPropuestaBordeLight,
    textoSecundario = PuenteVozTextoSecundarioLight,
    azulAccion = PuenteVozAzulAccionLight,
    rojoGrabacion = PuenteVozRojoGrabacionLight,
    rojoFondo = PuenteVozRojoFondoLight,
    verdeEstado = PuenteVozVerdeEstadoLight,
    verdeFondo = PuenteVozVerdeFondoLight,
    ambarEstado = PuenteVozAmbarEstadoLight,
    ambarFondo = PuenteVozAmbarFondoLight,
    panelInferiorFondo = PuenteVozPanelInferiorLight,
    bordeInferior = PuenteVozBordeSutilLight,
)

val PuenteVozDarkColores = ColoresPuenteVoz(
    fondoPantalla = PuenteVozFondoDark,
    fondoCabecera = PuenteVozMarinoDark,
    textoCabecera = PuenteVozTextoAsistenteDark,
    burbujaAsistente = PuenteVozBurbujaAsistenteDark,
    bordeBurbujaAsistente = PuenteVozBordeSutilDark,
    textoAsistente = PuenteVozTextoAsistenteDark,
    burbujaUsuario = PuenteVozBurbujaUsuarioDark,
    textoUsuario = PuenteVozTextoUsuarioDark,
    tarjetaPropuesta = PuenteVozTarjetaPropuestaDark,
    bordeTarjetaPropuesta = PuenteVozTarjetaPropuestaBordeDark,
    textoSecundario = PuenteVozTextoSecundarioDark,
    azulAccion = PuenteVozAzulAccionDark,
    rojoGrabacion = PuenteVozRojoGrabacionDark,
    rojoFondo = PuenteVozRojoFondoDark,
    verdeEstado = PuenteVozVerdeEstadoDark,
    verdeFondo = PuenteVozVerdeFondoDark,
    ambarEstado = PuenteVozAmbarEstadoDark,
    ambarFondo = PuenteVozAmbarFondoDark,
    panelInferiorFondo = PuenteVozPanelInferiorDark,
    bordeInferior = PuenteVozBordeSutilDark,
)

val LocalColoresPuenteVoz = staticCompositionLocalOf { PuenteVozLightColores }

private val LightColorScheme = lightColorScheme(
    primary = PuenteVozAzulAccionLight,
    onPrimary = Color.White,
    background = PuenteVozFondoLight,
    surface = PuenteVozBurbujaAsistenteLight,
)

private val DarkColorScheme = darkColorScheme(
    primary = PuenteVozAzulAccionDark,
    onPrimary = Color.White,
    background = PuenteVozFondoDark,
    surface = PuenteVozBurbujaAsistenteDark,
)

@Composable
fun PuenteVozTheme(
    modoTema: ModoTema = ModoTema.SISTEMA,
    content: @Composable () -> Unit,
) {
    val enModoOscuro = when (modoTema) {
        ModoTema.SISTEMA -> isSystemInDarkTheme()
        ModoTema.CLARO -> false
        ModoTema.OSCURO -> true
    }

    val colores = if (enModoOscuro) PuenteVozDarkColores else PuenteVozLightColores
    val colorScheme = if (enModoOscuro) DarkColorScheme else LightColorScheme

    CompositionLocalProvider(
        LocalColoresPuenteVoz provides colores,
    ) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography = PuenteVozTypography,
            content = content,
        )
    }
}

object PuenteVozTheme {
    val colores: ColoresPuenteVoz
        @Composable
        @ReadOnlyComposable
        get() = LocalColoresPuenteVoz.current
}
