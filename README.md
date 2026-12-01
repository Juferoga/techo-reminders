# techo-reminders

Funcion de recordatorios de cobro de Techo, una plataforma de arriendos para estudiantes.

> Proyecto academico, no es un canal oficial de la Universidad Distrital. Todos los datos son falsos.

Consulta en `payments` las cuentas proximas a vencer con saldo pendiente, calcula los dias hasta el
vencimiento en zona `America/Bogota` y publica el evento `rent.reminder-due` con un `eventId`
determinista UUID v5 por cuenta y fecha de referencia. En AWS corre como funcion Lambda disparada
por EventBridge (`techo_reminders.handler.handler`) y en local expone un servidor HTTP en el puerto
8401.

| Carpeta de `src/techo_reminders` | Que tiene |
| --- | --- |
| `reminders/` | logica de dominio para filtrar cuentas y emitir recordatorios |
| `payments/` | puerto y cliente HTTP paginado contra `GET /invoices` |
| `publishing/` | sobre de evento, UUID v5 determinista y publicadores SQS y SNS |
| `server/` | servidor HTTP local (`/health`, `/metrics`, `/invoke`) y errores RFC 9457 |
| `observability/` | contexto de traza (`X-Request-Id`, `traceparent`), registros JSON y metricas Prometheus |

## Como se corre

`.env.example` trae valores de juguete para la red de Compose.

```
cp .env.example .env
docker build --tag techo/reminders:dev .
docker run --rm --network techo_default --env-file .env --publish 127.0.0.1:8401:8401 techo/reminders:dev
```

Variables principales:

- `PORT`: puerto del servidor local (por defecto `8401`).
- `APP_ENV`: `local`, `dev`, `staging` o `prod`.
- `PAYMENTS_URL`: URL base de `payments` (obligatoria).
- `REMINDER_DAYS`: ventana de dias para `dueWithinDays` (por defecto `5`).
- `EVENT_PUBLISHER`: `sqs-routes` o `sns` (obligatoria).
- `AWS_REGION`: region AWS (por defecto `us-east-1`).
- `SQS_ENDPOINT` y `QUEUE_NOTIFICATIONS_URL`: usados con `EVENT_PUBLISHER=sqs-routes` (`QUEUE_NOTIFICATIONS_URL` obligatoria en ese modo).
- `EVENT_ROUTES_FILE`: archivo JSON opcional de rutas cuando `EVENT_PUBLISHER=sqs-routes`.
- `SNS_TOPIC_ARN`: obligatorio cuando `EVENT_PUBLISHER=sns`.

Rutas del servidor local:

- `GET /health`: responde `200` con `{"status":"UP"}` sin escribir registro.
- `GET /metrics`: expone metricas Prometheus sin escribir registro.
- `POST /invoke`: ejecuta la funcion en local; acepta un cuerpo JSON opcional `{"asOf":"AAAA-MM-DD"}`.

La imagen no trae `curl` ni `wget`. Para comprobar su salud usa:

```
python -c "import urllib.request; urllib.request.urlopen(\"http://127.0.0.1:8401/health\")"
```

## Como se prueba

```
docker build --target test .
```

La construccion falla si fallan las pruebas o la cobertura baja de 80 %. Las pruebas usan dobles
para `payments`, SQS y SNS.

## Licencia

El codigo y el contenido propio de este repo se publican bajo la
[GNU General Public License, version 2](LICENSE) (SPDX `GPL-2.0-only`). Las dependencias conservan
sus propias licencias.

## Aviso academico

Proyecto academico, no es un canal oficial de la Universidad Distrital. No uses datos reales.
