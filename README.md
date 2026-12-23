# Terminal virtual de calidad del agua

## Pareado de originales y exportacion remota

Guardar los datos de la terminal virtual exportados del servidor remoto como
`remote_virtual_data.csv` en el directorio del experimento y ejecutar:

```powershell
python pair_measurements.py results/<directorio-del-experimento>
```

El pareado usa UUID de dispositivo y fecha exacta; interpreta la fecha remota
sin zona con el offset de simulation_start del config_snapshot del experimento.
No compara por posicion ni usa los valores para decidir la correspondencia.
Los identificadores UUID originales y numericos remotos se conservan por separado.
Verifica los seis parametros con aritmetica decimal y compara lote_id contra
SQLite en modo solo lectura. Los duplicados de clave se reportan como ambiguos.
Genera en una nueva carpeta pairing_* el detalle, resumen, originales y remotas
sin pareja, y claves ambiguas. No modifica los archivos de entrada ni M3.

## Conductividad y TDS: escenario estable

Se configura conductividad central 350 microS/cm, con limites simulados 330-370,
y TDS derivado con factor 0.5: centro 175 ppm y limites 165-185 ppm.
Estos limites estrechos son una eleccion del escenario, no valores normativos
ni un intervalo universal de agua potable. El generador retorna suavemente al
centro, de modo que no recorre necesariamente todos los limites configurados.
La relacion TDS/conductividad es una aproximacion configurable; no una medicion
independiente. Los demas parametros y los datos historicos se conservan.

Referencias consultadas: la EPA describe conductividad habitual en aguas potables
de EE.UU. de 50 a 1500 microS/cm en su informe de indicadores de distribucion:
https://www.epa.gov/sites/default/files/2021-05/documents/issuepaper_tcr_indicators_posted.pdf
La OMS indica buena aceptabilidad de sabor, generalmente, con TDS inferiores a
unos 600 mg/L; eso no establece por si solo la potabilidad:
https://cdn.who.int/media/docs/default-source/wash-documents/water-safety-and-quality/dwq-guidelines-4/gdwq_4ed_with_third-addenda_acceptability-aspects.pdf

## Cambio de funcionamiento: reloj simulado y ejecucion secuencial

Configurar `simulation_start` en `config.json` para elegir la fecha y hora de
la primera lectura, por ejemplo `"simulation_start": "2026-12-23T06:00:00-03:00"`.
Tambien se acepta `"2026-12-23T06:00:00"`, interpretado en la zona local del
equipo. Con `null` o cadena vacia se usa la hora real de arranque. Debe incluir
fecha y hora; no basta solo la fecha. Esta opcion solo afecta al modo simulado:
no programa ni retrasa el arranque del proceso. Las siguientes lecturas avanzan
cada 7 segundos desde esa fecha, durante las 12 horas simuladas configuradas.
El resumen separa `simulation_start` del inicio real `start` del experimento.

La configuracion actual usa `time_mode: "simulated"`. Se toma una hora inicial
y las fechas de las lecturas se calculan sumando 0, 7, 14, 21... segundos.
No hay esperas reales: al llegar a 300 segundos virtuales se envia un lote,
se espera su respuesta y se continua generando hasta el siguiente envio.
No hay adquisicion concurrente durante las solicitudes. Si dos eventos coinciden,
primero se adquiere y luego se envia. Se preservan loteId y contenido en reintentos.
`duration_seconds` representa segundos **simulados** en este modo; null continua
hasta Ctrl+C y puede producir muchos datos y envios rapidamente.
Los eventos y tiempos HTTP siguen siendo reales para medir las solicitudes;
solo las fechas de adquisicion y el calendario de eventos son simulados.
El resumen indica el modo, duracion real y duracion simulada. El intervalo observado
corresponde a las fechas generadas; no es una medida de periodicidad fisica.
No se calcula adquisicion-confirmacion mezclando fechas simuladas con horas reales.
Puede haber lecturas fechadas en el futuro respecto del servidor.

Para recuperar la ejecucion original con hilos y esperas reales, configurar
`time_mode: "real"`. Las descripciones de intervalos reales mas abajo corresponden
a ese modo. Las validaciones antiguas de VALIDATION.md corresponden al modo real.

Implementacion independiente de M1 y M2 en Python 3.10+, sin dependencias externas.
Todos los valores son **sinteticos**, no mediciones reales ni limites regulatorios.
No hay eventos de contaminacion, perdida de confirmaciones ni fallos inducidos.

M1 genera valores con paseo aleatorio acotado y retorno suave al centro, semilla
configurable, TDS = conductividad * 0.5 y dependencia inversa aproximada del
oxigeno respecto de la temperatura. Los rangos y centros estan en `config.json`.
La temperatura y el oxigeno no representan un modelo termodinamico calibrado.
La interfaz en memoria `readline()` emite las etiquetas UTF-8 de `sensor_service.py`.
M2 normaliza esas lineas, persiste inmediatamente en SQLite y envia en otro hilo.

## Instalacion y configuracion

Desde la raiz del repositorio, en PowerShell:

```powershell
Copy-Item .env.example .env
# Editar DEVICE_TOKEN en .env y base_url en config.json antes de ejecutar.
python main.py
```

No se recibio un JWT de este dispositivo. No reutilizar el de la terminal fisica.
El UUID predeterminado es `c78c4bba-cb64-41c8-bd93-de7c30e03a70`.
La direccion del servidor y endpoints se copiaron del `config.json` fisico:
la direccion es un marcador que debe sustituirse por la direccion real.
`url_consulta` se conserva como referencia; la terminal no descarga configuracion
remota para evitar que cambie sus intervalos experimentales.
El archivo `.env` esta ignorado por Git. No publicar ni copiar sus credenciales
en los resultados. La renovacion de JWT usa `/sync/refresh-token` y guarda el
nuevo token en ese archivo; el lote se reintenta en el siguiente ciclo.

`duration_seconds: null` ejecuta hasta Ctrl+C o SIGTERM; un numero positivo
limita la duracion real en segundos. Adquisicion inmediata y luego cada 7 s;
primer envio a los 300 s y despues cada 300 s. Un lote normal contiene 42/43
lecturas. Los hilos son independientes y usan plazos monotonicos; no se recuperan
ciclos atrasados acelerando la generacion. Al cerrar se espera la solicitud HTTP
en curso y se escribe el resumen. No se hace un envio adicional fuera de horario:
los pendientes se retoman automaticamente al siguiente arranque.

SQLite usa WAL y transacciones; `data/virtual.db` conserva mediciones y el JSON
inmutable de cada lote, incluidos los numeros de intento tras reinicios. Un lote
pendiente siempre tiene prioridad; las lecturas nuevas esperan el siguiente lote.
El limite por lote es 1000 como en el servicio fisico. No borrar la base para
resolver un fallo de red. Un bloqueo del sistema operativo impide dos procesos
sobre la misma base. La terminal fisica usa otros archivos y no se importa.

## Contratos adaptados del proyecto

Se adaptaron el mapeo y normalizacion de `sensor_service.py`, los seis campos y
las transacciones/lotes de `db_service.py`, `payload_lote` y la confirmacion de
`sync_service.py`, y Bearer/renovacion de `auth_service.py`. No se importan esos
modulos porque dependen de estado global, archivos fisicos y simulacion de fallos.
La precision predeterminada de dos decimales es configurable: el lector fisico
acepta flotantes y este repositorio no contiene el firmware para verificar su
precision exacta. Los nuevos componentes viven exclusivamente en esta carpeta.

POST a `/lecturas/add`, Content-Type application/json y Authorization Bearer.
JSON: `dispositivoId`, `loteId`, `lecturas`; cada lectura contiene `fecha`, `od`,
`ph`, `con`, `tur`, `tsd`, `tem`. SQLite y CSV conservan las fechas de adquisicion
con zona; al crear el JSON se convierten a hora local del equipo y se omite el
offset, igual que la terminal fisica: M3 espera java.time.LocalDateTime.
Configurar el equipo con la zona America/Asuncion. Se acepta exclusivamente
HTTP 200/201 con objeto JSON `success: true`.
Si M3 devuelve explicitamente el error de parseo LocalDateTime, se archiva el
lote rechazado sin alterar su JSON ni marcarlo enviado, y sus lecturas se liberan
para un nuevo lote con formato corregido. Los demas fallos conservan su lote.
No se agrega la marca sintetica al contrato del servidor. Si M3 almacena un lote
pero se pierde la respuesta, la idempotencia depende de su tratamiento de loteId.

## Resultados y verificacion

Cada ejecucion crea `results/<fecha-UTC>_<id>/` con `virtual_measurements.csv`,
`virtual_sync.csv`, `virtual_events.log`, `virtual_summary.json` y configuracion
sin token. Copiar ese directorio permite exportar el experimento. Los CSV indican
`synthetic`; la respuesta HTTP se reduce a `success` para no registrar contenido
sensible. Los errores contienen solo la clase de excepcion.

El resumen cuenta las mediciones de esta ejecucion; `database_pending` incluye
las anteriores. Los intentos y lotes corresponden a solicitudes de esta ejecucion,
incluidos lotes recuperados. La tasa de sincronizacion es sincronizadas/locales.
La latencia HTTP usa perf_counter y excluye el procesamiento local; las estadisticas
normales incluyen solo envios exitosos en primer intento global del lote.
Los fallos y reintentos aparecen en el CSV, separados por resultado y numero de
intento. La desviacion es poblacional; p95 usa interpolacion lineal.
El tiempo adquisicion-confirmacion se informa aparte e incluye la espera del lote.
Valores nulos indican que no existen observaciones suficientes, no latencia cero.

Prueba local de adquisicion sin red: configurar una duracion finita y ejecutar
`python main.py --offline`. Esta ejecucion no prueba integracion
y sus pendientes se enviaran si posteriormente se usa la misma base en modo normal.
Para pruebas usar una base y directorio propios dentro de esta carpeta.
Pruebas automatizadas: `python -m unittest discover -s tests -v`.
El servidor HTTP local de pruebas nunca contacta M3 ni produce evidencia experimental
de extensibilidad; sus casos de error son pruebas unitarias, no fallos del experimento.

Para comprobar extensibilidad ejecutar en modo normal durante al menos 10 minutos,
con M3 y la terminal fisica funcionando, y contrastar los lotes confirmados con
los registros centrales filtrados por UUID y fecha. En M4 seleccionar ese dispositivo
y verificar fechas y los seis valores contra el CSV. Registrar tiempos de inicio
de configuracion y primera confirmacion para medir incorporacion; no se estima
ese tiempo a partir del desarrollo. Registrar tambien evidencia de actividad de la
terminal fisica durante el mismo periodo. No se requieren cambios locales en M3/M4,
pero su compatibilidad y disponibilidad en web necesitan esa comprobacion real.
La marca sintetica solo esta en archivos locales: identificar este dispositivo
como experimental al analizar datos centrales. No interpretar los datos como agua real.

Limitaciones: servidor real y token pendientes, firmware no disponible, reloj del
equipo debe estar sincronizado, confirmacion HTTP no prueba por si sola PostgreSQL
ni M4. El timeout de urllib limita operaciones de socket, no garantiza un plazo
total estricto ante un servidor que entregue bytes lentamente. Tras un cierre
forzado SQLite conserva datos; el CSV/resumen de ese arranque puede quedar incompleto.
