# Examen práctico del tercer parcial

## Auditoría y corrección de un dashboard financiero

**Duración:** 1 hora con 15 minutos  
**Modalidad:** individual  
**Uso de IA:** permitido  
**Entrega:** enlace al repositorio con el proyecto corregido y un `README.md`
creado por el estudiante

## Propósito

Este proyecto funciona parcialmente, pero contiene defectos intencionales. El
objetivo no es agregar muchas pantallas: es diagnosticar, corregir y comprobar
reglas financieras, seguridad, idempotencia y estado asíncrono.

Puedes utilizar herramientas de IA. Eres responsable de verificar todo el
código que aceptes y debes poder explicar las decisiones registradas en tu
`README.md`.

## Escenario

Una empresa consulta el movimiento diario de sus cuentas. El dashboard muestra:

- saldo inicial;
- ingresos y egresos del período;
- saldo acumulado;
- una gráfica y una tabla diaria;
- una operación de prueba enviada dos veces.

El sistema presenta estos síntomas:

1. El saldo y los días de la serie pueden ser incorrectos.
2. Una sesión podría consultar una cuenta perteneciente a otra empresa.
3. Repetir una operación con la misma llave crea dos movimientos.
4. Una petición lenta puede reemplazar el resultado de una petición más reciente.

Los comentarios `TODO EXAMEN` marcan el punto de partida y las reglas que debe
cumplir la solución. No contienen el algoritmo completo. Primero reproduce cada
problema y después modifica el código.

## Preparación

Necesitas Python 3.10 o superior y Git. Desde la carpeta que contiene `app/`,
`dashboard/`, `tests/` y `requirements.txt`:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
pytest
uvicorn app.main:app --reload
```

En Windows, activa el ambiente con `.venv\Scripts\activate`.

Abre `http://127.0.0.1:8000`. Si el puerto 8000 está ocupado, inicia con
`--port 8001` y usa la URL correspondiente. GraphiQL está disponible en
`http://127.0.0.1:8000/graphql`; los ejemplos están en `operaciones.graphql`.
Para autorizar una consulta, abre el panel Headers de GraphiQL y agrega:

```json
{ "Authorization": "Bearer admin-empresa-a" }
```

Al iniciar, `pytest` debe mostrar exactamente **4 pruebas correctas, 8 fallidas
y 3 omitidas**. Las fallas y las omisiones forman parte del examen: no
modifiques los resultados esperados de `tests/test_visible.py`, no elimines
pruebas y no agregues decoradores para ocultarlas. Un aviso de deprecación de
Starlette o HTTPX no cuenta como falla.

Los datos viven en memoria. `pytest` los reinicia antes de cada prueba, pero el
servidor conserva los movimientos creados desde el dashboard hasta que lo
detengas y vuelvas a iniciarlo. El botón **Ejecutar doble envío** modifica el
saldo de la sesión actual.

`document.css` solo se utiliza para generar el PDF de instrucciones. No
participa en la ejecución.

## Datos y sesiones disponibles

La fuente de los datos es `app/store.py`.

| Cuenta           | ID                  | Empresa | Saldo base | Estado   |
| ---------------- | ------------------- | ------: | ---------: | -------- |
| Banco            | `account-a-bank`    |       A |   1,000.00 | Activa   |
| Caja             | `account-a-cash`    |       A |     100.00 | Activa   |
| Ahorro           | `account-a-savings` |       A |       0.00 | Activa   |
| Cuenta cerrada   | `account-a-closed`  |       A |     300.00 | Inactiva |
| Cuenta privada B | `account-b-private` |       B |   5,000.00 | Activa   |

| Movimiento | Cuenta           | Fecha      | Tipo    |  Importe | Activo |
| ---------- | ---------------- | ---------- | ------- | -------: | ------ |
| Anterior   | Banco            | 2026-10-31 | Ingreso |   200.00 | Sí     |
| 1          | Banco            | 2026-11-01 | Ingreso |   300.00 | Sí     |
| 2          | Banco            | 2026-11-02 | Egreso  |   100.00 | Sí     |
| Inactivo   | Banco            | 2026-11-03 | Ingreso | 9,999.00 | No     |
| 3          | Banco            | 2026-11-04 | Ingreso |    50.00 | Sí     |
| Caja       | Caja             | 2026-11-02 | Egreso  |   150.00 | Sí     |
| Empresa B  | Cuenta privada B | 2026-11-02 | Ingreso | 2,500.00 | Sí     |

Las reglas de fechas son inclusivas:

- un movimiento anterior a `fromDate` afecta `openingBalance`;
- un movimiento ocurrido en `fromDate` pertenece a ese día;
- `fromDate` y `toDate` aparecen en la serie;
- un movimiento posterior a `toDate` no participa.

La fórmula del saldo inicial es:

```text
openingBalance =
    saldo base de la cuenta
    + net de sus movimientos activos anteriores a fromDate
```

El dashboard permite cambiar entre estas sesiones:

- `admin-empresa-a`: `accounts.read`, `transactions.read` y `transactions.write` en Empresa A;
- `consulta-empresa-a`: `accounts.read` y `transactions.read` en Empresa A;
- `admin-empresa-b`: los tres permisos en Empresa B;
- `sin-lectura-empresa-a`: token válido sin permisos financieros.

La empresa válida siempre sale de la sesión. No agregues un selector libre de
empresa.

## TODO EXAMEN 0 — Diagnóstico inicial

Antes de programar, crea `README.md` y registra:

- cada síntoma que lograste reproducir;
- tu hipótesis inicial;
- la evidencia utilizada;
- el orden en que decidiste trabajar.

Puedes corregir la hipótesis después. Se evalúa el razonamiento sustentado, no
que la primera idea sea perfecta.

## TODO EXAMEN 1 — Aislamiento entre empresas

Ubicación inicial: `app/services.py`.

Una cuenta solicitada debe:

- existir;
- estar activa;
- pertenecer a la empresa de la sesión;
- requerir `accounts.read`;
- rechazarse con `Cuenta no disponible` sin revelar nombre, saldo o empresa.

La misma regla debe proteger consultas y mutaciones.

Usa exactamente el mensaje `Cuenta no disponible` para una cuenta inexistente,
inactiva o de otra empresa. El mensaje no puede incluir su nombre, saldo,
empresa ni identificador.

Comprueba como mínimo:

- Empresa A puede consultar `account-a-bank`;
- Empresa B puede consultar su propia cuenta `account-b-private`;
- Empresa A no puede consultar ni modificar `account-b-private`;
- Empresa A no puede consultar `account-a-closed`, aunque le pertenezca;
- `sin-lectura-empresa-a` tiene un token válido, pero recibe
  `Permiso insuficiente`;
- un token ausente o inválido recibe `No autorizado`.

## TODO EXAMEN 2 — Serie financiera correcta

Ubicación inicial: `app/services.py`.

Para cualquier período válido:

- `openingBalance` incluye el saldo base y los movimientos **activos** anteriores;
- los movimientos inactivos no participan;
- cada día desde `fromDate` hasta `toDate`, incluidos ambos, aparece exactamente una vez;
- un día sin movimientos tiene ingresos y egresos en `0.00`;
- `net = totalIncome - totalExpense`;
- cada saldo agrega el `net` de ese día;
- el último punto coincide con `closingBalance`;
- los cálculos conservan `Decimal`.

Para Banco, del 1 al 7 de noviembre de 2026, la serie completa es:

| Fecha      | Ingresos | Egresos |     Net |    Saldo |
| ---------- | -------: | ------: | ------: | -------: |
| 2026-11-01 |   300.00 |    0.00 |  300.00 | 1,500.00 |
| 2026-11-02 |     0.00 |  100.00 | −100.00 | 1,400.00 |
| 2026-11-03 |     0.00 |    0.00 |    0.00 | 1,400.00 |
| 2026-11-04 |    50.00 |    0.00 |   50.00 | 1,450.00 |
| 2026-11-05 |     0.00 |    0.00 |    0.00 | 1,450.00 |
| 2026-11-06 |     0.00 |    0.00 |    0.00 | 1,450.00 |
| 2026-11-07 |     0.00 |    0.00 |    0.00 | 1,450.00 |

El saldo inicial de ese período es `1200.00`. Si el período empieza el 4 de
noviembre, el saldo inicial pasa a `1400.00` porque los movimientos activos
anteriores ya forman parte de él.

Caja termina en `-50.00` y Ahorro conserva siete días en cero. Estos casos
también están automatizados. No escribas los importes directamente en la
implementación: deben calcularse con `Decimal` a partir de los datos.

## TODO EXAMEN 3 — Idempotencia

Ubicación inicial: `app/store.py`.

`createTransaction` recibe `idempotencyKey`.

Dos operaciones son la misma cuando coinciden la llave y estos datos ya
normalizados:

- cuenta;
- fecha;
- tipo (`INCOME` o `EXPENSE`);
- importe como `Decimal`, no como texto original.

Debe cumplir:

1. La primera petición crea el movimiento.
2. Repetir la misma llave con los mismos datos devuelve el mismo identificador.
3. No se agrega una segunda fila.
4. Reutilizar la llave con cualquier dato distinto lanza `ValidationError`,
   importada desde `app.errors`.
5. El mensaje contiene la frase `otros datos`. Las pruebas visibles buscan esa
   frase dentro del texto.
6. La comprobación y la inserción quedan dentro del mismo bloque `with self._lock`.

No uses `ValueError`: GraphQL lo sustituye por `No fue posible completar la
operación` y la prueba no puede ver la causa. Dos movimientos legítimos con
datos iguales pueden existir si utilizan llaves distintas.

Las pruebas no cruzan empresas. Puedes hacer la llave única en todo el almacén
o única por empresa; explica en el README cuál opción elegiste. No rompas las
cuatro pruebas que ya pasan al iniciar.

## TODO EXAMEN 4 — Respuestas fuera de orden

Ubicación inicial: `dashboard/app.js`.

Cambiar los campos de fecha no consulta automáticamente. Hay que pulsar
**Actualizar**. Reproduce el problema con la sesión de Ana:

1. Elige del 1 al 7 de noviembre, retraso de 1.2 segundos y pulsa **Actualizar**.
2. Inmediatamente cambia el período, por ejemplo del 4 al 7 de noviembre, y
   selecciona **Sin retraso**.
3. Pulsa **Actualizar** antes de que termine la primera petición.

La gráfica muestra brevemente el segundo período y después vuelve al primero
cuando llega la respuesta lenta. Después de tu corrección debe permanecer en el
período más reciente.

Puedes usar `AbortController`, un número de secuencia u otra estrategia
equivalente. Si cancelas la petición anterior, no trates esa cancelación como
error ni borres el resultado nuevo: el `catch` actual limpia el dashboard.
Conserva el argumento `delayMs`; es la herramienta para reproducir el caso.

TODO 4 no tiene una prueba automatizada. Debes comprobarlo en el navegador y
explicar en `README.md` la estrategia y qué ocurre con la petición anterior.

## TODO EXAMEN 5 — Pruebas propias

Ubicación inicial: `tests/test_student.py`.

Reemplaza los tres casos omitidos por pruebas ejecutables:

1. una prueba financiera;
2. una prueba de seguridad o permisos;
3. una prueba de idempotencia.

No copies literalmente `tests/test_visible.py` ni cambies sus valores esperados
para hacerlas pasar. Cada prueba propia debe comprobar una condición adicional
y tener un nombre que explique el comportamiento esperado.

Al terminar:

```bash
pytest
```

No deben quedar pruebas fallidas ni omitidas.

## TODO EXAMEN 6 — README y decisión arquitectónica

Debes crear `README.md`. Incluye, como mínimo:

### 1. Ejecución

El README debe permitir que otra persona clone el repositorio y ejecute el
proyecto sin recibir instrucciones adicionales. Documenta (si aplica):

- requisitos previos y versión de Python utilizada;
- comando para clonar el repositorio;
- creación y activación del ambiente virtual;
- comandos para instalar todas las dependencias;
- variables de ambiente o configuración necesaria, si agregaste alguna;
- comando para iniciar la aplicación;
- URL que debe abrirse en el navegador;
- sesiones o tokens de demostración disponibles;
- comando para ejecutar todas las pruebas;
- resultado esperado de `pytest` al terminar el examen;
- solución a cualquier paso adicional necesario para reproducir tu entrega.

No escribas contraseñas, tokens reales ni otros secretos en el repositorio.

### 2. Diagnóstico y decisiones

Por cada TODO:

- síntoma y causa encontrada;
- solución seleccionada;
- alternativa descartada y motivo;
- evidencia o prueba que confirma la corrección.

### 3. Resultados

- resumen de `pytest`;
- saldo inicial y final de Banco del 1 al 7 de noviembre;
- explicación de un día sin movimientos;
- identificadores obtenidos al repetir una llave.

### 4. Decisión arquitectónica

Responde:

> La empresa quiere avisar al navegador cuando una cuenta entre en números
> rojos, aunque el cálculo se realice en segundo plano. ¿Usarías polling, SSE,
> WebSocket, una cola, publicación/suscripción o una combinación?

Incluye:

- flujo propuesto desde el movimiento hasta el navegador;
- diferencia entre comunicación interna y transporte al navegador;
- qué ocurre si el consumidor está desconectado;
- cómo evitarías repetir el efecto de un evento duplicado.

No es necesario implementar esta característica.

### 5. Uso responsable de IA

Indica brevemente:

- en qué tareas utilizaste IA;
- qué respuesta o código tuviste que corregir;
- cómo comprobaste que la solución respetaba las invariantes.

No se califica la cantidad de IA utilizada. Se califica la capacidad de
verificar sus resultados.

## Distribución sugerida de los 75 minutos

- **0–8 minutos:** ejecutar, observar y escribir el diagnóstico inicial.
- **8–25 minutos:** aislamiento por empresa y serie financiera.
- **25–40 minutos:** idempotencia.
- **40–50 minutos:** respuesta asíncrona fuera de orden.
- **50–63 minutos:** pruebas propias y ejecución completa.
- **63–75 minutos:** terminar `README.md` y la decisión arquitectónica.

## Entrega

Debes subir el proyecto completo a un repositorio Git y enviar por Teams el
enlace como entrega del examen, antes de la hora de cierre indicada en clase.
Puede ser público o privado, pero el docente debe poder abrirlo.

La raíz del repositorio debe ser la carpeta que contiene `app/`, `dashboard/`,
`tests/`, `requirements.txt` e `INSTRUCCIONES_EXAMEN.md`. Así los comandos del
README funcionan sin entrar a otra carpeta.

Antes de enviar:

- abre el enlace desde otra ventana o sesión para comprobar el acceso;
- confirma que el último commit contiene tus correcciones, pruebas y README;
- verifica que los comandos documentados funcionan desde una copia limpia.

El repositorio no debe incluir:

- `.venv`;
- `__pycache__`;
- `.pytest_cache`;
- secretos, contraseñas o tokens reales;
- archivos temporales del editor.

Debe incluir:

- código corregido;
- `tests/test_student.py` con tres pruebas reales;
- `README.md`;
- todos los archivos originales del proyecto.

La entrega enviada al docente debe contener:

- enlace directo al repositorio;
- nombre completo del estudiante;
- identificador del último commit entregado.

Un repositorio inaccesible o sin instrucciones suficientes para ejecutar el
proyecto se considera una entrega incompleta.

## Evaluación

- Diagnóstico y evidencia: **10 puntos**.
- Correctitud financiera: **20 puntos**.
- Seguridad y aislamiento por empresa: **15 puntos**.
- Idempotencia: **15 puntos**.
- Estado asíncrono del dashboard: **10 puntos**.
- Pruebas creadas por el estudiante: **15 puntos**.
- README y decisión arquitectónica: **15 puntos**.

**Total: 100 puntos.**

Una solución que funciona solo con los datos visibles, pero rompe las
invariantes con otros datos, no se considera correcta.
