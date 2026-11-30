# NovaDistribuidora · Laboratorio 3

- El contrato de la API está en `instrucciones.pdf` y las reglas comerciales están en `politicas.md`. Conserva los archivos docentes en sus rutas actuales y mantén los datos y las credenciales fuera del repositorio y de las imágenes.
- Usa el entorno existente `lab03`. Ejecuta las pruebas con `python -m pytest` desde la raíz.
- `app/data.py` carga los cinco Parquet con pandas y conserva los índices en memoria por ruta. `DATA_DIR` permite cambiar la ubicación de los datos.
- `app/schemas.py` define el contrato HTTP y el esquema intermedio de operaciones ordenadas. La interpretación identifica productos, cantidades, unidades e intención. `app/business.py` aplica las reglas y redacta el mensaje mediante plantillas de Python.
- Usa `Decimal` para los montos con redondeo `ROUND_HALF_UP` por línea. Toma la primera visita estrictamente posterior a la fecha efectiva en Guatemala. Consolida las cantidades del mismo SKU entregado antes de calcular el descuento.
- Mantén el núcleo y sus pruebas independientes de OpenRouter, FastAPI y MLflow. Evita RAG, bases vectoriales, LangGraph y arquitecturas de múltiples agentes.
