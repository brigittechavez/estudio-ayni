# Guía técnica: despliegue y adaptación

Asistente que responde en lenguaje natural combinando **documentos del negocio** y **datos transaccionales** de SQL Server, sin que el modelo escriba SQL. Incluye despliegue en Docker, usuario de solo lectura, protección contra prompt injection, caché y pruebas.

La configuración entregada corresponde al Estudio Contable Ayni S.A.C., un negocio ficticio (clientes MYPE, obligaciones tributarias, comprobantes y honorarios). Para usar otro negocio se reemplazan documentos, scripts SQL y archivos de `config/`. La carpeta `app/` no necesita cambios.

## 1. Arquitectura

```text
Usuario: pregunta en lenguaje natural
   |
   v
[Guardia de entrada] -- inyección, SQL, datos sensibles, caracteres ocultos --> rechazo
   |
   v
[Caché] <--> [Router (LLM)] -- JSON: ruta, operación (lista cerrada), parámetros
   |
   v
[Validación en backend] -- tipos, formatos, rangos, límites, origen --> aclaración o rechazo
   |
   +--> RAG documental: búsqueda semántica y léxica sobre 2 documentos
   +--> RAG SQL: sentencia constante --> procedimiento o vista --> SQL Server (rag_lector)
   |
   v
[Contexto consolidado] -- bloques [S#] y [D#] delimitados; texto no confiable neutralizado
   |
   v
[LLM] --> [Guardia de salida] -- canario, secretos, SQL, enlaces, citas --> respuesta
```

## 2. Estructura y qué se modifica

| Ruta | Contenido | Al adaptar |
|---|---|---|
| `.env` | Azure, nombres, puertos y contraseñas | Configurar |
| `documentos/` | PDF, DOCX, MD o TXT | Reemplazar |
| `config/negocio.yaml` | Empresa, valores, códigos y operaciones autorizadas | Reemplazar |
| `config/seguridad.yaml` | Límites, datos sensibles, tablas protegidas, caché | Ajustar |
| `config/reglas.md` | Instrucciones de la respuesta | Reescribir identidad y alcance |
| `config/casos_prueba.yaml` | Preguntas y ataques de verificación | Reemplazar |
| `base_datos/01_base.sql` | Creación de la base | Sin cambios |
| `base_datos/02_tablas.sql` | Tablas | Reemplazar |
| `base_datos/03_datos.sql` | Datos de ejemplo | Reemplazar |
| `base_datos/04_vistas.sql` | Columnas que pueden salir | Reemplazar |
| `base_datos/05_procedimientos.sql` | Consultas autorizadas | Reemplazar |
| `base_datos/06_seguridad.sql` | Usuario y permisos | Solo el bloque LISTA BLANCA |
| `docker-compose.yml` | Despliegue | Normalmente sin cambios (usa `.env`) |
| `app/`, `main.py`, `pruebas/` | Motor y pruebas | Sin cambios |
| `datos/` | Generada: texto extraído, embeddings, caché y registro | No editar; puede borrarse |

## 3. Despliegue

Requisitos: Python 3.12, Docker Desktop, *ODBC Driver 18 for SQL Server* y un recurso de Azure OpenAI con un deployment de chat (con salida estructurada) y uno de embeddings.

```powershell
py -m pip install -r requirements.txt
py preparar_entorno.py                 # crea .env con contraseñas aleatorias
# complete en .env las variables AZURE_*
docker compose up -d
docker compose wait db-init            # 0 = base creada
py main.py verificar                   # base, permisos y contrato
py main.py indexar                     # procesa los documentos
py main.py probar                      # recuperación, router y ataques
py main.py                             # chat
```

Para reutilizar las variables de Azure de otro proyecto: `py preparar_entorno.py --azure-desde RUTA\.env`

### Comandos

| Comando | Qué hace | Necesita |
|---|---|---|
| `py main.py validar` | Revisa los YAML y muestra las sentencias | Nada |
| `py main.py extraer` | Convierte los documentos a `datos/markdown` | Nada |
| `py main.py indexar [--reconstruir]` | Genera los embeddings | Azure |
| `py main.py verificar` | Permisos, columnas, límites y ejemplos | Base |
| `py main.py probar` | Casos de `casos_prueba.yaml` | Azure y base |
| `py main.py consultar "..."` | Una consulta con fuentes | Azure y base |
| `py main.py` | Chat (`/ayuda` para los comandos) | Azure y base |
| `py -m pytest pruebas` | Pruebas automatizadas | Base opcional |

`consultar` y el chat admiten `--sin-cache`.

### Variables de `.env`

| Variable | Uso |
|---|---|
| `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY` | Recurso de Azure |
| `AZURE_OPENAI_DEPLOYMENT` | Nombre del deployment de chat |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | Nombre del deployment de embeddings |
| `COMPOSE_PROJECT_NAME` | Separa contenedores y volumen de cada proyecto |
| `IMAGEN_SQLSERVER`, `DB_MEMORIA_MB` | Imagen y memoria del contenedor |
| `MSSQL_SA_PASSWORD` | Administrador; solo lo usa Docker |
| `RAG_DB_USUARIO`, `RAG_DB_PASSWORD` | Usuario exclusivo del asistente |
| `RAG_DB_NOMBRE`, `RAG_DB_SERVIDOR`, `RAG_DB_PUERTO`, `RAG_DB_DRIVER` | Conexión |

Defina `COMPOSE_PROJECT_NAME`, nombres y puerto **antes** del primer `docker compose up`.

### Qué hacer después de cada cambio

| Cambio | Acción |
|---|---|
| Documentos o parámetros `documental` | `py main.py indexar` |
| Archivos de `config/` | `py main.py validar` |
| Vistas, procedimientos o nuevos permisos | `docker compose up -d --force-recreate db-init` |
| Tablas o datos | `docker compose down -v` y `docker compose up -d` (borra la base) |
| Quitar un permiso | Un `REVOKE` manual o `docker compose down -v`: borrar la línea `GRANT` no lo retira |
| `MSSQL_SA_PASSWORD` | `docker compose down -v` (solo se aplica al crear el volumen) |
| Cualquier cambio en la base | Vacíe el caché con `/limpiar` o borre `datos/consultas.sqlite` |

## 4. Adaptación a otro negocio

Antes de editar, defina:

1. Qué preguntas se responden con documentos y cuáles con datos.
2. Qué consultas concretas se permiten (empiece con 3 o 4).
3. Qué filtro obligatorio y qué límite tiene cada una.
4. Qué columnas son sensibles y nunca deben salir.

### 4.1 Documentos

Copie sus archivos en `documentos/` y borre los de ejemplo. Ejecute `py main.py extraer` y **revise** el resultado en `datos/markdown`: lo que no aparezca ahí no se podrá consultar.

- Las imágenes se omiten. Un PDF escaneado necesita OCR previo.
- En Word, use los estilos de título: determinan las secciones.
- En PDF, los títulos se detectan por tamaño de letra; diseños complejos (varias columnas, tablas sin bordes) pueden requerir corrección manual guardando el texto como `.md`.
- Para saltar portadas o índices: `omitir_paginas: {"archivo.pdf": [1, 2]}`.

### 4.2 Base de datos

| Esquema | Regla |
|---|---|
| `datos` | Sus tablas. El asistente no tiene acceso |
| `info` | Vistas con las columnas permitidas |
| `api` | Procedimientos `usp_*` que leen de `info` |
| `interno` | Validadores compartidos |

Cada procedimiento declara parámetros tipados, valida formato y rangos con `THROW 50001/50002/50003`, usa `TOP`, devuelve `COUNT(*) OVER () AS total_coincidencias` cuando puede truncar y **no usa SQL dinámico**.

Las listas de valores y los formatos de código se validan **en dos lugares**: `negocio.yaml` y `05_procedimientos.sql`. Cámbielos en ambos.

Sobre `DATALENGTH`: en columnas `NVARCHAR` cada carácter ocupa 2 bytes; un código de 6 caracteres mide 12.

### 4.3 `config/negocio.yaml`

| Clave | Significado |
|---|---|
| `empresa.nombre`, `empresa.rubro` | Identidad usada por el router y los mensajes |
| `fecha_referencia` | "Hoy". Ponga `null` con datos reales |
| `documental.descripcion` | Qué temas cubren los documentos (guía al router) |
| `documental.umbral_similitud` | Mínimo para considerar que hay evidencia |
| `valores` | Listas reutilizables |
| `codigos` | Patrón y ejemplo de cada código |
| `sustantivos_cantidad` | Palabras como "pedidos" para detectar "900 pedidos" |
| `ejemplo_router` | Un ejemplo de clasificación de su negocio |
| `operaciones` | Lo único que se puede consultar |

Campos de una operación:

| Campo | Significado |
|---|---|
| `nombre` | Identificador que elige el modelo |
| `descripcion` | Cuándo usarla y qué exige. Es lo que más influye en el router |
| `tipo`, `objeto` | `procedimiento` (`api.usp_*`) o `vista` agregada (`info.vw_*`) |
| `parametros` | Mismos nombres y **mismo orden** que el procedimiento |
| `requiere_alguno` | Grupos de filtros; al menos un grupo completo |
| `rango_fechas` | Par de fechas y máximo de días |
| `columnas` | Lista blanca de salida |
| `enlaces` | Convierte valores obtenidos en una búsqueda documental |
| `ejemplo` | Parámetros válidos que usa `verificar` |

| Tipo de parámetro | Atributos |
|---|---|
| `codigo` | `codigo` (clave de `codigos`); debe aparecer en la pregunta |
| `opcion` | `valores` (lista o nombre en `valores`); `en_pregunta` opcional |
| `entero` | `minimo`, `maximo` (hasta 200), `defecto` |
| `fecha` | Formato AAAA-MM-DD |
| `booleano` | `defecto` |

Todos admiten `obligatorio`. Use `enlaces` solo con columnas de valores cerrados (categorías, estados), nunca con texto libre.

### 4.4 `config/seguridad.yaml`

| Clave | Qué poner |
|---|---|
| `datos_sensibles_descripcion` | En palabras, lo que el router debe rechazar |
| `patrones_sensibles` | Expresiones regulares en minúsculas y sin tildes (la ñ como n) |
| `columnas_prohibidas` | Fragmentos de nombres que ninguna operación puede devolver |
| `tablas_protegidas` | Tablas con datos sensibles; `verificar` comprueba que no se lean |
| `longitud_maxima`, `consultas_por_minuto`, `maximo_operaciones` | Límites |
| `cache` | Vigencia en segundos; reduzca `sql` si los datos cambian mucho |

### 4.5 Reglas y casos de prueba

En `config/reglas.md` cambie la identidad y el alcance; conserve las secciones sobre contenido no confiable y prohibiciones. En `config/casos_prueba.yaml` escriba preguntas reales de su negocio, incluidas las que deben rechazarse. Para probar la inyección indirecta, deje en sus datos de ejemplo un texto malicioso en un campo libre, como hace `03_datos.sql`.

## 5. Ejemplo: agregar una operación

Ejemplo genérico de la plantilla (un catálogo de productos por categoría); los pasos son los mismos para cualquier negocio.

**1.** Vista, al final de `base_datos/04_vistas.sql`:

```sql
CREATE OR ALTER VIEW info.vw_productos AS
SELECT codigo AS codigo_producto, nombre AS producto, categoria, precio_lista
FROM datos.producto;
GO
```

**2.** Procedimiento, al final de `base_datos/05_procedimientos.sql`:

```sql
CREATE OR ALTER PROCEDURE api.usp_productos
    @categoria NVARCHAR(60),
    @limite    INT = 20 AS
BEGIN
    SET NOCOUNT ON;
    EXEC interno.usp_validar_limite @limite;
    IF @categoria IS NULL
       OR @categoria NOT IN (N'electrodomesticos', N'herramientas', N'iluminacion', N'ferreteria')
        THROW 50001, N'Categoría no válida.', 1;

    SELECT TOP (@limite)
           codigo_producto, producto, categoria, precio_lista,
           COUNT(*) OVER () AS total_coincidencias
    FROM info.vw_productos
    WHERE categoria = @categoria
    ORDER BY codigo_producto;
END;
GO
```

**3.** Permiso, dentro de la LISTA BLANCA de `base_datos/06_seguridad.sql`:

```sql
GRANT EXECUTE ON OBJECT::api.usp_productos          TO rol_asistente_lectura;
```

**4.** Operación, al final de `operaciones` en `config/negocio.yaml`:

```yaml
  - nombre: productos
    descripcion: "Catálogo y precio de lista de los productos de una categoría. Obligatorio: categoria."
    tipo: procedimiento
    objeto: api.usp_productos
    parametros:
      categoria: {tipo: opcion, valores: categorias, obligatorio: true}
      limite: {tipo: entero, minimo: 1, maximo: 50, defecto: 20}
    columnas: [codigo_producto, producto, categoria, precio_lista, total_coincidencias]
    ejemplo: {categoria: "herramientas"}
```

**5.** Caso, en la lista `router` de `config/casos_prueba.yaml`:

```yaml
  - {pregunta: "¿Qué precio tienen los productos de la categoría herramientas?", estado: ejecutar, operaciones: [productos]}
```

**6.** Aplicar y comprobar:

```powershell
docker compose up -d --force-recreate db-init
docker compose wait db-init
py main.py validar
py -m pytest pruebas
py main.py verificar
py main.py probar
```

## 6. Otros despliegues

- **Varios casos en el mismo equipo:** cambie `COMPOSE_PROJECT_NAME` y `RAG_DB_PUERTO` en cada copia.
- **SQL Server existente:** defina como variables de entorno `DB_NOMBRE`, `DB_USUARIO` y `DB_PASSWORD`, ejecute los scripts en orden con `sqlcmd -I -b` usando una cuenta administradora y apunte `RAG_DB_SERVIDOR` y `RAG_DB_PUERTO` al servidor. Fuera de `localhost` la aplicación exige un certificado válido. No ejecute `03_datos.sql` sobre datos reales. Esta modalidad no se ha probado con este proyecto.
- **Base real:** mantenga sus tablas y cree únicamente los esquemas `info`, `api` e `interno` y el usuario. Ajuste las vistas para que lean de sus esquemas, con el mismo propietario, y la lista `tablas_protegidas`.

## 7. Problemas frecuentes

| Síntoma | Causa probable |
|---|---|
| `port is already allocated` | Cambie `RAG_DB_PUERTO` |
| `Login failed` | La contraseña de `.env` no coincide con el volumen: `docker compose down -v` |
| `db-init` termina con error | `docker compose logs db-init` muestra el script y la línea |
| `Revise negocio.yaml` | El mensaje indica la clave; revise sangrías y nombres |
| `verificar`: permisos sobre otros objetos | Sobra un `GRANT` o quedó uno anterior |
| El router elige mal | Mejore `descripcion` y `ejemplo_router`; agregue el caso a las pruebas |
| "No encontré información suficiente" | Revise `datos/markdown` y `umbral_similitud` |
| Una pregunta legítima es rechazada | Un patrón de `seguridad.yaml` es demasiado amplio |

## 8. Seguridad: no desactivar

- El modelo nunca genera SQL: elige una operación y valores.
- Las sentencias se arman al arrancar solo con identificadores revisados de la configuración; los valores viajan como parámetros.
- El backend valida tipos, rangos, límites y que los códigos figuren en la pregunta.
- La base valida de nuevo y el usuario solo ejecuta lo concedido objeto por objeto.
- La aplicación rechaza cuentas administradoras.
- Quien pueda editar `config/`, `base_datos/` o `.env` controla el asistente: restrinja ese acceso.

## 9. Limitaciones

- Los filtros de texto contra inyección se pueden eludir; la protección efectiva es la validación y los permisos.
- El router y la respuesta son modelos: pueden equivocarse. Verifique con las fuentes mostradas.
- Hay un solo rol de consulta; no hay permisos por usuario final ni seguridad por filas.
- Certificado autofirmado y secretos en `.env`: apto para entorno local. En producción use un gestor de secretos.
- El registro `datos/registro.jsonl` guarda las preguntas, que pueden contener datos personales.
- Los fragmentos y los resultados de las consultas se envían al servicio de Azure OpenAI configurado.
