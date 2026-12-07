# Examen práctico del tercer parcial: auditoría y corrección de un dashboard financiero

**Estudiante:** Dylan Vazquez Soriano

## 1. Ejecución

### Requisitos previos
- Python 3.10 o superior (utilicé Python 3.14.3)
- Git.

### Instalación y arranque

```bash
git clone https://github.com/Gimer0x/proyecto-base.git
cd proyecto-base-main

python3 -m venv .venv
source .venv/bin/activate          # En Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt

uvicorn app.main:app --reload
```

- Dashboard: `http://127.0.0.1:8000`
- GraphiQL: `http://127.0.0.1:8000/graphql`
- Si el puerto 8000 está ocupado: `uvicorn app.main:app --reload --port 8001`.
- No se agregaron variables de ambiente ni configuración adicional.

### Sesiones de demostración

| Token | Empresa | Permisos |
| --- | --- | --- |
| `admin-empresa-a` | A | `accounts.read`, `transactions.read`, `transactions.write` |
| `consulta-empresa-a` | A | `accounts.read`, `transactions.read` |
| `admin-empresa-b` | B | los tres permisos |
| `sin-lectura-empresa-a` | A | ninguno |

En GraphiQL se envía en el panel Headers: `{ "Authorization": "Bearer admin-empresa-a" }`.
Son tokens de demostración incluidos en el proyecto base, no secretos reales.

### Pruebas

```bash
pytest
```

Resultado esperado al terminar el examen: **15 passed**, sin pruebas fallidas ni omitidas
(las 12 visibles + las 3 propias). Puede aparecer un aviso de deprecación de
Starlette/HTTPX; no cuenta como falla.

---

## 2. Diagnóstico y decisiones

<!-- El TODO 0 (diagnóstico inicial) va en su propia sección, escrita aparte. -->

### TODO 1: Aislamiento entre empresas

**Síntoma y causa.** `get_account_for_session` solo comprobaba que la cuenta
existiera. No le importaba a quién pertenecía ni si estaba activa. Por eso la
Empresa A podía consultar `account-b-private` (y ver su nombre y saldo) y también
`account-a-closed`, que está inactiva. Tener el permiso `accounts.read` responde a
"¿puedo leer cuentas?", pero no a "¿puedo leer *esta* cuenta?". Faltaba la
verificación a nivel de objeto.

**Solución.** En `app/services.py`, la cuenta se rechaza con
`ValidationError("Cuenta no disponible")` cuando:
- no existe,
- no está activa (`is_active` es `False`), o
- su `company_id` no coincide con el de la **sesión**.

La empresa sale siempre de la sesión (el token), nunca de un dato enviado por el
cliente. Se usa el mismo mensaje en los tres casos para no revelar si una cuenta
ajena existe. Como la regla vive en `get_account_for_session`, protege tanto la
consulta de la serie como la mutación `createTransaction`.

**Alternativa descartada.** Validar la empresa en cada resolver de `schema.py`.
Habría que repetir la regla y bastaría olvidarla en uno para abrir un hueco.

**Evidencia.** Pasan `test_foreign_account_is_not_visible`,
`test_inactive_account_is_not_available` y `test_company_owner_can_read_its_account`.
Además, mi prueba `test_student_security_case` comprueba que una mutación entre
empresas también se rechaza.

### TODO 2: Serie financiera

**Síntoma y causa.** El sistema no calculaba bien las cuentas del negocio: al
consultar un período específico no se obtenían los datos esperados. Se
identificaron tres defectos:
1. **Ignoraba el pasado:** el saldo inicial era solo el saldo base de la cuenta,
   sin los movimientos activos anteriores a `fromDate`.
2. **Incluía movimientos inactivos:** por ejemplo, los 9,999.00 del 3 de noviembre
   inflaban el saldo.
3. **Solo generaba días con movimientos:** Banco devolvía 4 puntos en lugar de 7 y
   Ahorro no devolvía ninguno.

**Solución.** En `app/services.py`:
- se filtran los movimientos con `is_active`;
- `openingBalance = saldo base + net de los movimientos activos anteriores a fromDate`;
- se recorre **cada día** de `fromDate` a `toDate` (ambos incluidos) y los días sin
  movimientos tienen ingresos y egresos en `0.00`;
- `net = ingresos − egresos` y cada saldo suma el `net` de su día;
- todos los cálculos usan `Decimal`, sin `float`.

**Alternativa descartada.** Escribir directamente los importes esperados. Pasaría
las pruebas visibles, pero rompería con otros datos, y el enunciado lo prohíbe.
También descarté `float` porque no representa con exactitud importes monetarios.

**Evidencia.** Pasan `test_series_preserves_financial_invariants`,
`test_partial_period_uses_prior_active_transactions`,
`test_cash_account_can_close_negative` y `test_savings_account_returns_zero_days`.
Mi prueba `test_student_financial_invariant` cubre un período de un solo día.

### TODO 3: Idempotencia

**Síntoma y causa.** `Store.create_transaction` recibía `idempotencyKey` pero nunca
la consultaba, así que cada llamada creaba una fila nueva (`tx-100`, `tx-101`...).
Un reintento (por ejemplo, un doble envío) duplicaba el movimiento. El método debía:
1. devolver la transacción existente si la llave y los datos coinciden;
2. rechazar la llave si ya se usó con datos diferentes;
3. comprobar y crear dentro de la misma sección crítica.

**Solución.** En `app/store.py`, dentro de un mismo bloque `with self._lock`:
- se busca una transacción con la misma llave **en la misma empresa**;
- si coinciden cuenta, fecha, tipo e importe normalizado (`Decimal` con
  `quantize("0.01")`), se devuelve la existente, con el mismo identificador y sin
  agregar otra fila;
- si la llave existe con otros datos, se lanza `ValidationError` (importada de
  `app.errors`) con un mensaje que contiene "otros datos";
- si no existe, se crea la transacción.

Comprobar e insertar en el mismo bloque evita la condición de carrera en la que dos
peticiones simultáneas pasan la comprobación a la vez y ambas insertan. Se usa
`ValidationError` y no `ValueError` porque `graphql_error()` solo conserva el mensaje
de los errores de dominio; cualquier otro se reemplaza por "No fue posible completar
la operación".

**Decisión: llave única por empresa.** Elegí que cada empresa tenga su propio
espacio de llaves. Con una llave global, una empresa podría descubrir qué llaves usa
otra al recibir el error "otros datos", lo que sería una filtración de información.

**Alternativa descartada.** Llave única en todo el almacén: es más simple, pero
filtra información entre empresas y una empresa podría bloquear llaves de otra.

**Evidencia.** Pasan `test_repeating_the_same_key_returns_the_same_transaction` y
`test_reusing_a_key_with_different_data_is_rejected`. Mi prueba
`test_student_idempotency_case` comprueba que otra llave sí crea otro movimiento y
que `25.0` y `25.00` cuentan como la misma operación.

### TODO 4: Respuestas fuera de orden

**Síntoma y causa.** Al pulsar **Actualizar** con retraso de 1.2 s y, antes de que
termine, volver a pulsarlo con otro período (4–7 de noviembre) y **Sin retraso**, la
gráfica mostraba primero el período nuevo y después regresaba al viejo. Es una
condición de carrera: `loadSeries` pintaba cualquier respuesta en cuanto llegaba. No
importa qué petición se envió última, sino cuál respondió última, y la lenta (la más
antigua) terminaba después y sobrescribía el resultado correcto.

**Solución.** En `dashboard/app.js` combiné dos mecanismos:
1. **`AbortController`:** al iniciar una consulta se cancela la anterior con
   `abort()`, y el `signal` se pasa al `fetch`.
2. **Número de secuencia:** cada consulta recibe un número creciente; antes de
   pintar se comprueba que siga siendo la más reciente y, si no, se descarta.

En el `catch`, un `AbortError` o una respuesta que ya no es la vigente se ignoran con
un `return`. Es necesario porque el `catch` original llamaba a `clearDashboard()` y
habría borrado el resultado nuevo al cancelar la petición vieja. También `loadAccounts`
invalida cualquier serie en vuelo, para que un cambio de sesión no reciba datos de la
sesión anterior. Se conserva el argumento `delayMs`.

**Qué ocurre con la petición anterior.** El navegador la cancela y deja de esperar su
respuesta. El servidor puede seguir ejecutando el retraso (`asyncio.sleep`) hasta
terminar, pero esa respuesta nunca llega a pintarse.

**Alternativa descartada.** Usar solo el número de secuencia. Evita pintar datos
viejos, pero la petición obsoleta sigue abierta consumiendo red hasta que responde. La
secuencia queda como respaldo por si una respuesta llega antes de poder cancelarse.

**Evidencia.** No tiene prueba automatizada; lo comprobé en el navegador:
1. Sesión de Ana, período 1–7 nov, retraso 1.2 s, **Actualizar**.
2. De inmediato, período 4–7 nov, **Sin retraso**, **Actualizar**.
3. Antes de la corrección: [COMPLETA: lo que viste, p. ej. la gráfica volvía al
   período 1–7 nov al llegar la respuesta lenta].
4. Después de la corrección: [COMPLETA: lo que viste, p. ej. la gráfica permanece en
   4–7 nov y en Network la primera petición aparece como cancelada].

### TODO 5: Pruebas propias

Reemplacé las tres pruebas omitidas de `tests/test_student.py`. Cada una comprueba una
condición que `tests/test_visible.py` no cubre:

| Prueba | Condición adicional que verifica |
| --- | --- |
| `test_student_financial_invariant` | Período de **un solo día** (`fromDate == toDate`): un único punto, saldo inicial 1500.00 (1000 + 200 + 300 anteriores), `net = ingresos − egresos` y el saldo del punto coincide con `closingBalance` (1400.00). |
| `test_student_security_case` | **Mutación** entre empresas: Empresa B intenta crear un movimiento en `account-a-bank`, recibe `Cuenta no disponible` y no se agrega ninguna fila. |
| `test_student_idempotency_case` | Una **llave distinta** con datos idénticos sí crea otro movimiento, y `25.0` equivale a `25.00` (mismo identificador). |

**Por qué no duplican las visibles.** Las visibles de la serie usan períodos de 7 y 2
días, y ninguna cubre `fromDate == toDate`. Las de aislamiento prueban lectura, no
escritura entre empresas. Las de idempotencia no cubren llaves distintas ni la
normalización del importe.

**Evidencia.** `pytest` termina sin pruebas fallidas ni omitidas.

---

## 3. Resultados

- **Resumen de `pytest`:** [COMPLETA con tu salida real, p. ej. `15 passed`].
- **Banco, del 1 al 7 de noviembre de 2026:** saldo inicial **1,200.00** (1,000.00 base
  + 200.00 del 31 de octubre) y saldo final **1,450.00**.
- **Día sin movimientos:** por ejemplo el 3 de noviembre en Banco. Aparece en la serie
  con ingresos `0.00`, egresos `0.00` y `net` `0.00`, y su saldo es igual al del día
  anterior (1,400.00). El movimiento inactivo de 9,999.00 de ese día no participa.
- **Identificadores al repetir una llave:** [COMPLETA con lo que muestre el botón
  *Ejecutar doble envío*, p. ej. `firstId: tx-100`, `secondId: tx-100`,
  `sameId: true`]. Son iguales, y no se agrega una segunda fila.

---

## 4. Decisión arquitectónica

> La empresa quiere avisar al navegador cuando una cuenta entre en números rojos,
> aunque el cálculo se realice en segundo plano.

**Propuesta: una combinación.** Una cola o publicación/suscripción para la
comunicación interna y **SSE** (Server-Sent Events) para el transporte hacia el navegador.

### Flujo propuesto
1. Se crea un movimiento y se guarda en el almacén.
2. Se publica un evento `MovimientoCreado` (con su identificador) en la cola.
3. Un *worker* en segundo plano consume el evento y recalcula el saldo de la cuenta.
4. Si el saldo queda negativo, publica un evento `CuentaEnNumerosRojos` y guarda la
   notificación con un identificador creciente.
5. El servidor web lee esas notificaciones y las envía por SSE al navegador de las
   sesiones de **esa empresa** (respetando el aislamiento del TODO 1).
6. El dashboard recibe el evento y muestra el aviso.

### Comunicación interna vs. transporte al navegador
Son dos problemas distintos:
- **Comunicación interna** (servicio a servicio): desacopla quién genera el movimiento
  de quién calcula el saldo. Aquí encajan la cola o pub/sub, que ofrecen reintentos,
  almacenamiento durable y varios consumidores.
- **Transporte al navegador:** el navegador no se suscribe a la cola, necesita un canal
  HTTP hacia el servidor. Aquí encaja SSE.

**Por qué SSE y no WebSocket ni polling.** El aviso va en una sola dirección (servidor →
navegador), y SSE lo resuelve sobre HTTP con reconexión automática. WebSocket es
bidireccional y más complejo de lo necesario. El polling funcionaría, pero consulta
constantemente aunque no haya novedades y retrasa el aviso hasta el siguiente ciclo.

### Si el consumidor está desconectado
- **Worker caído:** los eventos permanecen en la cola durable y se procesan al volver.
  El mensaje solo se confirma (*ack*) cuando el procesamiento terminó, para no perderlo
  si el worker falla a la mitad.
- **Navegador desconectado:** la notificación queda guardada con su identificador. Al
  reconectarse, SSE envía `Last-Event-ID` y el servidor reenvía lo que se perdió. Así
  el aviso no depende de que la pestaña estuviera abierta.

### Cómo evitar repetir el efecto de un evento duplicado
Las colas suelen entregar *al menos una vez*, así que un evento puede llegar dos veces.
El consumidor debe ser **idempotente**, la misma idea del TODO 3:
- cada evento lleva un identificador único (por ejemplo, el id del movimiento);
- antes de actuar, el consumidor consulta una tabla de eventos procesados y, si ya está,
  lo ignora;
- registrar el evento y generar la notificación ocurre en una sola operación atómica;
- además, la notificación tiene una llave única (cuenta + movimiento), de modo que un
  duplicado no puede crear un segundo aviso.

No se implementó esta característica; es solo la propuesta de diseño.

---

## 5. Uso responsable de IA

- **En qué tareas la utilicé:** [COMPLETA: p. ej. entender los defectos de cada TODO,
  proponer la corrección de `services.py` y `store.py`, la estrategia de cancelación en
  `app.js`, la redacción de pruebas y borradores del README].
- **Qué tuve que corregir:** [COMPLETA con algo real que tú hayas revisado o corregido,
  p. ej. un `import` faltante, una condición mal escrita o un valor que no coincidía
  con los datos del proyecto].
- **Cómo comprobé las invariantes:**
  - Ejecuté `pytest` completo y revisé que pasaran las 12 visibles y mis 3 propias.
  - Rompí el código a propósito (por ejemplo, quité la comprobación `is_active`) para
    confirmar que la prueba correspondiente fallaba.
  - Comprobé a mano que `net = ingresos − egresos` y que el último saldo coincide con
    `closingBalance`.
  - Verifiqué el TODO 4 en el navegador, ya que no tiene prueba automatizada.