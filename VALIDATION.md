# Validacion realizada el 23 de diciembre de 2026

## Correccion y prueba real posterior

El handshake autenticado retorno HTTP 200, success:true. El POST de lecturas
retornaba HTTP 500 por DateTimeParseException: M3 usa LocalDateTime y no acepta
el sufijo +00:00. Se adapto la fecha JSON al formato local sin zona que emplea
la terminal fisica, manteniendo la fecha original en SQLite/CSV.

Se conservaron el contenido y los intentos del lote rechazado
0f0a98bc-1775-463a-8334-69b303523b79 como evidencia. Tras rechazo explicito de
parseo, se reasignaron sus lecturas a un nuevo lote con formato compatible.
El lote 251e5d36-91f8-41d2-9376-f1bed7a9bcb4 transmitio 43 lecturas reales del
experimento sintetico: HTTP 200, success:true, registros locales confirmados.
Evidencia: results/verification_datetime_20261223T152503_704995Z/virtual_sync.csv.
Las cinco pruebas automatizadas pasan. No se verifico directamente PostgreSQL
ni la visualizacion en M4. Las limitaciones de credenciales que aparecen abajo
corresponden a la validacion inicial, anterior a esta comprobacion real.

Entorno: Windows, Python 3.13. Solo se agregaron archivos en terminal_virtual/;
git diff de archivos existentes vacio al finalizar la comprobacion.

`python -m unittest discover -s terminal_virtual/tests -v`: 3 pruebas correctas.

- 2000 muestras reproducibles, rangos, cambios acotados y TDS derivado.
- Lote inmutable tras nuevas adquisiciones y reapertura SQLite; contador de
  intentos persistente; siguiente lote separado tras confirmacion.
- HTTP real contra loopback, Bearer y estructura JSON, rechazo de success:false,
  confirmacion success:true, reintento con mismo contenido, exclusion de respuesta
  sensible y exclusion del reintento de las estadisticas de latencia normal.

La primera ejecucion detecto conexiones SQLite sin cerrar; se corrigio el gestor
de contexto y la repeticion termino correctamente. `compileall` tambien correcto.

Ejecucion efectiva sin red:

```powershell
python terminal_virtual/main.py --config terminal_virtual/validation_config.json --offline
```

Configuracion separada, 7 s de adquisicion, 300 s de sincronizacion (deshabilitada
por offline), duracion solicitada 15 s. Resultados:

- Duracion observada: 15.005806799978018 s.
- Intervalo medio observado: 7.003835558891296 s.
- Generadas y almacenadas: 3; sincronizadas: 0; pendientes: 3.
- Intentos HTTP: 0; errores de servicios: ninguno.
- Directorio: results/offline_validation/20261223T150352_495818Z_4370041a/.
- Base separada: data/offline_validation.db.

Esta prueba verifica adquisicion y cierre del proceso, no un experimento de
extensibilidad. No se midieron latencias de M3 ni tiempos de incorporacion.
No se verificaron PostgreSQL, M4, renovacion real de JWT, concurrencia con el
equipo fisico ni ciclos completos de 300 s contra el servidor central.
La direccion fisica disponible es un marcador y no se proporciono el JWT del
dispositivo virtual. Esas verificaciones requieren completar la configuracion y
seguir el procedimiento del README. No hubo cambios en M3/M4 ni acceso a ellos.
