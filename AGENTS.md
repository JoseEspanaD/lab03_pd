# NovaDistribuidora · Laboratorio 3

- Usa `instrucciones.pdf` como contrato de la API, `politicas.md` como fuente de reglas comerciales y `catalogo_problemas.md` como referencia de casos. Conserva los archivos docentes en sus rutas y mantén datos, credenciales y almacenamiento local de MLflow fuera de Git y de las imágenes.
- Usa el entorno `lab03` y ejecuta `python -m pytest` desde la raíz. Los tests toman los Parquet de `datos/` y simulan OpenRouter.
- Mantén la interpretación limitada a operaciones de pedido y el núcleo comercial independiente de OpenRouter, FastAPI y MLflow. Conserva `Decimal` con redondeo `ROUND_HALF_UP` por línea, cantidades consolidadas por SKU entregado para el descuento y la primera visita estrictamente posterior a la fecha efectiva en Guatemala.
- Conserva los modelos `:free`, los límites de precio cero y la ausencia de fallback y reintentos automáticos. Antes de realizar inferencias, comprueba la cuota y el presupuesto autorizado.
- Conserva los resultados y capturas originales de evaluación. Consulta [README.md](README.md) para ejecutar el proyecto y [DECISIONES.md](DECISIONES.md) para su diseño.
