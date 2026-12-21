"""Datos dictados «a prueba de tontos»: lo raro se entiende y lo inválido se rechaza con un motivo."""
import pytest

import dictado


# --- Números hablados ----------------------------------------------------------------------------

@pytest.mark.parametrize("dicho,cifras", [
    ("seis uno dos tres", "6123"),
    ("doce treinta y cuatro cincuenta y seis setenta y ocho", "12345678"),
    ("seiscientos doce, trescientos cuarenta y cinco, seiscientos setenta y ocho", "612345678"),
    ("cuarenta y seis cero dos cinco", "46025"),
    ("ciento cinco", "105"),
    ("doble cinco cero", "550"),
    ("veintitrés", "23"),
    ("612 34 56 78", "612345678"),
])
def test_cifras_habladas(dicho, cifras):
    assert dictado.cifras_habladas(dicho) == cifras


# --- DNI, NIE y NIF ------------------------------------------------------------------------------

@pytest.mark.parametrize("dicho,valor", [
    ("12345678Z", "12345678Z"),
    ("12.345.678-z", "12345678Z"),
    ("doce, treinta y cuatro, cincuenta y seis, setenta y ocho, zeta", "12345678Z"),
    ("uno dos tres cuatro cinco seis siete ocho, letra zeta de Zaragoza", "12345678Z"),
    ("1234567L", "01234567L"),                         # DNI antiguo sin el cero
    ("X1234567L", "X1234567L"),
    ("equis uno dos tres cuatro cinco seis siete ele", "X1234567L"),
    ("i griega uno dos tres cuatro cinco seis siete", "Y1234567X"),   # sin letra: se calcula
    ("Y 1234567 X", "Y1234567X"),                      # la «y» inicial es la letra del NIE
    ("zeta uno dos tres cuatro cinco seis siete", "Z1234567R"),
    ("X01234567L", "X1234567L"),                       # NIE antiguo con cero
    ("K1234567L", "K1234567L"),                        # NIF especial (menores, no residentes…)
    ("eme uno dos tres cuatro cinco seis siete ele", "M1234567L"),
])
def test_documentos_validos(dicho, valor):
    assert dictado.documento(dicho) == (valor, None)


@pytest.mark.parametrize("dicho,motivo", [
    ("12345678A", "documento_letra_no_coincide"),
    ("X1234567A", "documento_letra_no_coincide"),
    ("123456", "documento_faltan_cifras"),
    ("123456789Z", "documento_sobran_cifras"),
    ("X123456L", "documento_faltan_cifras"),
    ("mi pasaporte es AB123456", "documento_pasaporte"),
    ("no me acuerdo", "documento_formato"),
    ("", "documento_formato"),
])
def test_documentos_invalidos_dicen_por_que(dicho, motivo):
    assert dictado.documento(dicho) == (None, motivo)


def test_documento_que_exige_letra():
    assert dictado.documento("12345678", exigir_letra=True) == (None, "documento_sin_letra")
    assert dictado.tipo_documento("X1234567L") == "nie"
    assert dictado.tipo_documento("K1234567L") == "nif"
    assert dictado.tipo_documento("12345678Z") == "dni"


# --- Teléfono --------------------------------------------------------------------------------------

@pytest.mark.parametrize("dicho", [
    "612345678", "+34 612 345 678", "0034612345678", "más treinta y cuatro seis uno dos tres cuatro cinco seis siete ocho",
    "seiscientos doce, treinta y cuatro, cincuenta y seis, setenta y ocho", "612-34-56-78",
    "612345678 612345678",                             # lo repitió dos veces
    "mi móvil es el 612 345 678",
])
def test_telefonos_validos(dicho):
    assert dictado.telefono(dicho) == ("612345678", None)


def test_telefono_fijo_de_valencia():
    assert dictado.telefono("96 352 54 78") == ("963525478", None)


@pytest.mark.parametrize("dicho,motivo", [
    ("61234567", "telefono_faltan_cifras"),
    ("6123456789", "telefono_sobran_cifras"),
    ("512345678", "telefono_no_valido"),
    ("900123456", "telefono_especial"),
    ("no tengo", "telefono_formato"),
])
def test_telefonos_invalidos(dicho, motivo):
    assert dictado.telefono(dicho) == (None, motivo)


# --- Correo ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("dicho,valor", [
    ("maria arroba gmail punto com", "maria@gmail.com"),
    ("Mi correo es maria punto garcia arroba hotmail punto es", "maria.garcia@hotmail.es"),
    ("pepe almohadilla uno arroba gmail punto com", "pepe#1@gmail.com"),
    ("ana dólar arroba gmail punto com", "ana$@gmail.com"),
    ("juan más ofertas arroba gmail punto com", "juan+ofertas@gmail.com"),
    ("luis guion bajo ruiz arroba outlook punto es", "luis_ruiz@outlook.es"),
    ("luis guion ruiz arroba yahoo punto es", "luis-ruiz@yahoo.es"),
    ("carmen ochenta y cinco arroba gmail punto com", "carmen85@gmail.com"),
    ("be de barcelona o be de barcelona arroba gmail punto com", "bob@gmail.com"),
    ("hache e ce te o erre arroba gmail punto com", "hector@gmail.com"),
    ("Núñez arroba gmail punto com", "nunez@gmail.com"),
    ("pepe arroba gmail punto con", "pepe@gmail.com"),   # errata habitual del dominio
    ("pepe arroba gmail punto es", "pepe@gmail.com"),    # gmail solo existe como .com
    ("pepe arroba gmial punto com", "pepe@gmail.com"),
    ("pepe arroba gmail", "pepe@gmail.com"),
    ("MARIA ARROBA GMAIL PUNTO COM en minúsculas", "maria@gmail.com"),
    ("O'Neil&co@Example.org", "O'Neil&co@example.org"),  # escrito: se respetan los símbolos
    ("a{b}|c~d@example.com", "a{b}|c~d@example.com"),
    ("pepe porcentaje asterisco igual interrogación arroba telefonica punto net", "pepe%*=?@telefonica.net"),
    # Las fórmulas de dictado y las cortesías no se pegan al correo.
    ("Puedes apuntar pv punto voz nueve ocho tres nueve arroba g mail.", "pv.voz9839@gmail.com"),
    ("Anota ana arroba correo punto example, por favor.", "ana@correo.example"),
    ("Aquí lo tienes, pepe arroba hotmail punto com", "pepe@hotmail.com"),
    ("ponce arroba gmail punto com", "ponce@gmail.com"),
    ("anota pepe@x.com, por favor", "pepe@x.com"),
    # Whisper pega la arroba a lo que sigue y escribe «ge mail» con jota (captura de la tablet, 14/12).
    ("María García, López, Arrobajemail.com", "mariagarcialopez@gmail.com"),
    ("pepe arrobagmail punto com", "pepe@gmail.com"),
    ("pepe arroba jemail punto com", "pepe@gmail.com"),
])
def test_correos_validos(dicho, valor):
    assert dictado.email(dicho) == (valor, None)


def test_correo_escrito_dentro_de_otra_frase_no_se_adivina():
    # Antes se pegaba la frase entera al correo: «Eldepruebaerapv.voz0226@gmail.com».
    assert dictado.email("El de prueba era pv.voz0226@gmail.com, el mío te lo doy luego.") == (None, "email_en_frase")


def test_y_final_tras_las_cifras_es_la_letra():
    assert dictado.documento("9 3 0 6 0 6 5 1 Y") == ("93060651Y", None)
    assert dictado.documento("ocho y la letra zeta")[0] is None  # la «y» del medio sigue siendo relleno


@pytest.mark.parametrize("dicho,motivo", [
    ("maria punto com", "email_sin_arroba"),
    ("maria empresa punto com", "email_sin_arroba"),  # sin dominio corriente no se pone la arroba
    ("maria arroba arroba gmail", "email_varias_arrobas"),
    ("maria arroba", "email_sin_dominio"),
    ("arroba gmail punto com", "email_sin_nombre"),
    ("maria punto punto garcia arroba gmail punto com", "email_puntos"),
    ("punto maria arroba gmail punto com", "email_puntos"),
    ("maria arroba midominio", "email_sin_dominio"),
    ("maria@ejemplo.c", "email_dominio_no_valido"),
    ("ma ria(x)@gmail.com", "email_en_frase")  # escrito con un espacio: no se adivina,
])
def test_correos_invalidos(dicho, motivo):
    assert dictado.email(dicho) == (None, motivo)


# --- Nombres --------------------------------------------------------------------------------------

@pytest.mark.parametrize("dicho,campo,valor", [
    ("maría", "nombre", "María"),
    ("MARÍA JOSÉ", "nombre", "María José"),
    ("María de los Ángeles", "nombre", "María de los Ángeles"),
    ("José María del Carmen", "nombre", "José María del Carmen"),
    ("de la fuente", "apellidos", "de la Fuente"),
    ("garcía-pérez", "apellidos", "García-Pérez"),
    ("o'connor", "apellidos", "O'Connor"),
    ("Ibáñez", "apellidos", "Ibáñez"),
    ("Puig i Ferrer", "apellidos", "Puig i Ferrer"),
    ("Françoise", "nombre", "Françoise"),
    ("McDonald", "apellidos", "McDonald"),
])
def test_nombres_validos(dicho, campo, valor):
    assert dictado.nombre_propio(dicho, campo) == (valor, None)


@pytest.mark.parametrize("dicho,campo,motivo", [
    ("María 2", "nombre", "nombre_con_cifras"),
    ("ma#ría", "nombre", "nombre_caracteres"),
    ("J García", "apellidos", "nombre_inicial"),
    ("quiero apuntarme", "nombre", "nombre_frase"),
    ("María Luisa Carmen Pilar", "nombre", "nombre_largo"),
    ("de la", "apellidos", "nombre_incompleto"),
])
def test_nombres_invalidos(dicho, campo, motivo):
    assert dictado.nombre_propio(dicho, campo) == (None, motivo)


@pytest.mark.parametrize("dicho, terminacion", [
    ("juan punto vila arroba gmail punto es", "es"),  # se cambia por .com y hay que decirlo
    ("juan.vila@gmail.es", "es"),
    ("pepe arroba gmail punto net", "net"),
    ("pepe arroba gmail punto com", None),
    ("pepe arroba gmail punto con", None),  # «com» mal oído: no hace falta avisar
    ("pepe arroba gmail", None),
    ("pepe arroba hotmail punto es", None),  # hotmail.es existe y no se toca
])
def test_gmail_cambiado_se_avisa(dicho, terminacion):
    valor, _ = dictado.email(dicho)
    assert dictado.gmail_corregido(dicho, valor) == terminacion
