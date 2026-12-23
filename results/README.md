# Resultados del experimento

La carpeta `20261223T163729_474470Z_2d0f7f71/` contiene datos sinteticos
de calidad del agua generados por la terminal virtual, no mediciones fisicas.

- `virtual_measurements.csv`: lecturas originales generadas localmente.
- `remote_virtual_data.csv`: lecturas exportadas del servidor remoto.
- `virtual_sync.csv` y `virtual_events.log`: solicitudes y eventos de la ejecucion.
- `virtual_summary.json`: resumen de la ejecucion.
- `config_snapshot.json`: configuracion empleada, sin credenciales.
- `pairing_20261223T164010_137403Z/`: comparacion de originales y exportacion remota.

El resumen existente del pareado informa 6172 parejas, cobertura del 100 % y
ninguna diferencia en los seis parametros. Se publica el resultado existente;
no se ha vuelto a ejecutar el experimento ni la comparacion para esta publicacion.

La ejecucion representa 43200 segundos simulados y aproximadamente 77.73 segundos
reales. Las latencias HTTP corresponden a solicitudes reales; el intervalo de
adquisicion de 7 segundos corresponde al reloj simulado.

El archivo historico `pairing_summary.json` conserva rutas absolutas del entorno
original y el nombre anterior `terminal_virtual_1.csv`. Ese archivo CSV se publica
ahora como `remote_virtual_data.csv` en la carpeta del experimento. Las rutas
historicas son metadatos de procedencia, no rutas necesarias para consultar los CSV.

La visualizacion en M4 y la concurrencia con la terminal fisica figuran como
pendientes en el resumen de la ejecucion.
