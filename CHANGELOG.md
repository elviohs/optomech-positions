# Cambios

## 1.7.0 — punto de referencia y espesor en caliente de lentes
- Punto de referencia CREO elegible por lente (columna *Ref. lente*): vértice de la cara 1 (por
  defecto, como en 1.6), vértice de la última cara, centro del espesor o asiento de la montura en la
  cara 1 o en la última cara. El asiento usa el diámetro de contacto (columna *Ø asiento*) y la flecha
  de la cónica. La orientación sigue siendo la de la cara 1. La vista 2D marca el punto con una ×.
- Espesor en el centro a la temperatura de montaje (columna *Dilat. vidrio*): curva del vidrio de
  `materiales.json` (automática por el nombre de Zemax con `alias_zemax`) o CTE medio en ppm/K. En
  dobletes cada tramo se dilata con su vidrio.
- `materiales.json`: campo `categoria` (estructural / vidrio). Nueva curva *Zafiro (NIST)* de la base
  criogénica de NIST, pendiente de verificar. Las listas de materiales del banco no muestran vidrios.
- Refracción: el aviso da la desviación y la inclinación del eje respecto al rayo y deja claro que
  no es un error.
- Excel (*Zemax global*): posición del punto usado, punto de referencia, espesor en caliente y origen
  de la dilatación del vidrio.

## 1.6.0 — lentes y ventanas
- Tipo de elemento (espejo, lente, ventana, otro) deducido de la columna *Glass* de Zemax y editable
  en la nueva columna *Tipo* de la tabla (doble clic). Se guarda en el perfil; los perfiles antiguos
  cargan con tipo automático.
- Una lente se trata como un único elemento de la cara 1 a la última cara, incluidos dobletes
  cementados y *coordinate breaks* intermedios. Sus caras 2 aparecen desmarcadas (*Cara 2 de …*); al
  releer un perfil antiguo que las tenga marcadas se avisa.
- Posición CREO de una lente: vértice de la primera cara (a la espera de poder elegir otro punto).
- Vista 2D: lentes y ventanas dibujadas entre sus dos caras; nuevo estado *refracción* (morado)
  cuando el rayo sale desviado; un espejo que el rayo atraviesa recto se marca como error.
- Excel: columna *Tipo* en *Posiciones CREO*; en *Zemax global*, tipo, vidrio, radios y cónica de
  las caras, superficie de la última cara y espesor en el centro.
- Nuevo ejemplo sintético `ejemplos/sistema_lente_espejo/`.
- Limitaciones: sin ley de Snell y espesor en frío (sin dilatación del vidrio).

## 1.5.4 — correcciones de la revisión externa
- Ficheros FEM: una fila con valores no numéricos se descarta entera (antes desalineaba las
  temperaturas de todos los nodos siguientes) y se avisa.
- Al abrir un perfil se descartan las superficies del anterior; no se calcula si el fichero Zemax
  indicado no es el que está cargado.
- Etiquetas repetidas: cada elemento guarda su nº de aparición (occurrence) y conserva su
  configuración al releer un Zemax renumerado. Los perfiles antiguos se adaptan solos.
- Offset de posición fuera de rango: se valida antes de calcular y la vista 2D ya no falla.
- Cerca de ty = ±90°: se usa la fórmula general (antes se forzaba tz = 0 hasta 0,08° de 90°, con
  errores de orientación); la convención tz = 0 solo con ty = 90° exacto. Aviso si |ty| está a
  menos de 0,5° de 90° y nueva columna 'Δ orient. redondeo' en el Excel.
- ty se calcula con atan2 y el ángulo entre orientaciones con una fórmula estable para ángulos pequeños.
- Búsqueda de nodos FEM lejos de la malla: de ~12 s a milisegundos.
- Número de versión visible en la ventana y en la pestaña Parametros del Excel (version.py).
- `python cli.py --version` muestra la versión.

## 1.5.3
- Corregido: `cli.py` fallaba (UnicodeEncodeError) al redirigir la salida a un fichero en Windows;
  la salida de la CLI se escribe ahora en UTF-8.

## 1.5.2 — revisión de fallos
- Validación de la configuración antes de calcular (GUI y CLI): acrónimos vacíos o repetidos,
  tolerancias, overrides y puntos FEM mal escritos, temperaturas iguales, material inexistente,
  casos sin T0 y nombres de caso que darían la misma pestaña en el Excel.
- Corregido: con acrónimos repetidos, los resultados de estabilidad se asignaban al elemento equivocado.
- Corregido: nombres de caso largos generaban pestañas de más de 31 caracteres (Excel puede no abrir el fichero).
- Nombres de caso únicos al añadirlos y renombrado con doble clic; cada pestaña de estabilidad indica
  el fichero del caso y el de referencia.
- El punto FEM admite x;y;z también en la tabla (antes la interfaz lo rechazaba).
- Lectura de CSV separados por comas; los modelos pequeños en mm ya no se interpretan como metros
  (umbral de extensión 5).
- Acrónimos por defecto útiles y únicos con etiquetas de varias palabras.
- Aviso si el perfil usa un material que no está en materiales.json (antes se cambiaba en silencio a CTE manual).
- Lanzadores .bat: admiten rutas de Python con espacios.

## 1.5.1
- Lectura robusta de ficheros con finales de línea anómalos (\r\r\n).
- Corrección de un test que fallaba en Windows; los tests automáticos se ejecutan también en Windows.
- CLAUDE.md con el contexto y las reglas del proyecto para trabajar con Claude Code.

## 1.5.0
- La tolerancia de posicionado por defecto pasa a la pestaña 1, junto al panel de tolerancias por
  elemento; la tabla muestra el valor por defecto aplicado.
- Ejecutable de Windows con PyInstaller (optomech-positions.spec, build_exe.bat) y workflow que lo
  compila, lo verifica (--autotest) y lo adjunta a la release al subir una etiqueta v*.
- materiales.json editable junto al ejecutable.

## 1.4.0
- Comprobación de espejos fuera de eje: el punto de impacto y la normal se calculan sobre la cónica
  (radio y cónica leídos de SURFACE DATA SUMMARY). Se muestra la distancia impacto − posición CREO.
- Lectura de tipo de superficie, radio, cónica y vidrio desde la tabla resumen de Zemax.

## 1.3.0
- Estabilidad con desplazamientos termo-estructurales de ANSYS (alternativa a temperaturas):
  1 fichero (UX, UY, UZ) o 3 ficheros por eje; unidades m/mm/µm desde la cabecera.
- Ajuste de sólido rígido por elemento con brazo de palanca: dX, dY, dZ y giros, en ejes
  globales y locales; ángulos Zemax perturbados; residuo del ajuste.
- Referencia opcional de desplazamientos (caso − referencia).
- Punto FEM admite x;y;z (búsqueda 3D de nodos).
- Formato de perfil v3 (compatible con perfiles anteriores).

## 1.2.0
- Pestaña "Vista 2D": planta/alzado/perfil con espejos, normales y rayo central; zoom, desplazamiento
  y detalles al pasar el ratón.
- Comprobación automática de la ley de reflexión en cada elemento (ok / transmisión / fuera de eje / error),
  con resumen en el registro al importar Zemax.
- Ejemplo sintético regenerado para que sea ópticamente coherente.

## 1.1.0
- Quitar elementos de la tabla tras importar Zemax (selección múltiple, tecla Supr); el perfil
  recuerda los elementos quitados y se pueden restaurar.
- Panel para asignar la tolerancia de posicionado (posición y ángulo) a uno o varios elementos.
- El Excel se abre automáticamente al terminar el cálculo (opcional).

## 1.0.0
- Versión inicial pública: conversión Zemax → CREO, tolerancias por elemento, curvas NIST
  (Al 6061-T6, AISI 304/304L/316), estudio de estabilidad con ficheros ANSYS, GUI, CLI y tests.
