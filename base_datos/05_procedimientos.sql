/* Procedimientos autorizados (esquema "api") del Estudio Contable Ayni S.A.C.

   Cada procedimiento:
     1. Declara parámetros tipados. Los textos son más anchos que el valor válido
        para detectar excesos (SQL Server truncaría en silencio).
     2. Valida formato, listas de valores y rangos; si falla, THROW 50001, 50002 o 50003.
     3. Lee solo de vistas de "info" con columnas explícitas.
     4. Limita filas con TOP y devuelve COUNT(*) OVER () AS total_coincidencias.
     5. No usa SQL dinámico (ni EXEC de cadenas ni sp_executesql).

   Los nombres y el orden de los parámetros coinciden con config/negocio.yaml. */
USE [$(DB_NOMBRE)];
GO
IF SCHEMA_ID(N'api') IS NULL EXEC (N'CREATE SCHEMA api AUTHORIZATION dbo');
GO
IF SCHEMA_ID(N'interno') IS NULL EXEC (N'CREATE SCHEMA interno AUTHORIZATION dbo');
GO

/* ---------- Validadores internos reutilizables ---------- */
CREATE OR ALTER PROCEDURE interno.usp_validar_limite @limite INT AS
BEGIN
    SET NOCOUNT ON;
    IF @limite IS NULL OR @limite < 1 OR @limite > 50
        THROW 50003, N'El límite debe estar entre 1 y 50.', 1;
END;
GO

CREATE OR ALTER PROCEDURE interno.usp_validar_cliente @codigo_cliente NVARCHAR(40) AS
BEGIN
    SET NOCOUNT ON;
    -- CLI-001 tiene 7 caracteres: en NVARCHAR ocupa 14 bytes.
    IF @codigo_cliente IS NOT NULL
       AND (DATALENGTH(@codigo_cliente) <> 14 OR @codigo_cliente NOT LIKE N'CLI-[0-9][0-9][0-9]')
        THROW 50001, N'Código de cliente no válido (formato CLI-001).', 1;
END;
GO

CREATE OR ALTER PROCEDURE interno.usp_validar_contador @codigo_contador NVARCHAR(40) AS
BEGIN
    SET NOCOUNT ON;
    IF @codigo_contador IS NOT NULL
       AND (DATALENGTH(@codigo_contador) <> 12 OR @codigo_contador NOT LIKE N'CON-[0-9][0-9]')
        THROW 50001, N'Código de contador no válido (formato CON-01).', 1;
END;
GO

CREATE OR ALTER PROCEDURE interno.usp_validar_rango
    @desde DATE, @hasta DATE, @obligatorio BIT AS
BEGIN
    SET NOCOUNT ON;
    IF @obligatorio = 1 AND (@desde IS NULL OR @hasta IS NULL)
        THROW 50002, N'Debe indicar las fechas desde y hasta.', 1;
    IF (@desde IS NULL AND @hasta IS NOT NULL) OR (@desde IS NOT NULL AND @hasta IS NULL)
        THROW 50002, N'Las fechas desde y hasta deben indicarse juntas.', 1;
    IF @desde IS NOT NULL AND (@desde > @hasta OR DATEDIFF(DAY, @desde, @hasta) > 366)
        THROW 50003, N'Rango de fechas no válido (máximo 366 días).', 1;
END;
GO

/* ---------- Procedimientos autorizados ---------- */
CREATE OR ALTER PROCEDURE api.usp_obligaciones
    @codigo_cliente     NVARCHAR(40) = NULL,
    @codigo_contador    NVARCHAR(40) = NULL,
    @tipo_obligacion    NVARCHAR(60) = NULL,
    @estado_obligacion  NVARCHAR(30) = NULL,
    @desde              DATE = NULL,
    @hasta              DATE = NULL,
    @limite             INT = 20 AS
BEGIN
    SET NOCOUNT ON;
    EXEC interno.usp_validar_cliente @codigo_cliente;
    EXEC interno.usp_validar_contador @codigo_contador;
    EXEC interno.usp_validar_rango @desde, @hasta, 0;
    EXEC interno.usp_validar_limite @limite;
    IF @tipo_obligacion IS NOT NULL
       AND @tipo_obligacion NOT IN (N'igv_renta', N'cuota_nrus', N'plame', N'libros_electronicos')
        THROW 50001, N'Tipo de obligación no válido.', 1;
    IF @estado_obligacion IS NOT NULL
       AND @estado_obligacion NOT IN (N'pendiente', N'presentada', N'vencida')
        THROW 50001, N'Estado de obligación no válido.', 1;
    IF @codigo_cliente IS NULL AND @codigo_contador IS NULL AND @desde IS NULL
        THROW 50002, N'Indique un cliente, un contador o un rango de fechas de vencimiento.', 1;

    SELECT TOP (@limite)
           codigo_obligacion, codigo_cliente, razon_social, regimen, codigo_contador, tipo,
           periodo, fecha_vencimiento, estado, COUNT(*) OVER () AS total_coincidencias
    FROM info.vw_obligaciones
    WHERE (@codigo_cliente IS NULL OR codigo_cliente = @codigo_cliente)
      AND (@codigo_contador IS NULL OR codigo_contador = @codigo_contador)
      AND (@tipo_obligacion IS NULL OR tipo = @tipo_obligacion)
      AND (@estado_obligacion IS NULL OR estado = @estado_obligacion)
      AND (@desde IS NULL OR fecha_vencimiento BETWEEN @desde AND @hasta)
    ORDER BY fecha_vencimiento DESC, codigo_obligacion DESC
    OPTION (RECOMPILE);
END;
GO

CREATE OR ALTER PROCEDURE api.usp_comprobantes
    @codigo_cliente      NVARCHAR(40) = NULL,
    @estado_comprobante  NVARCHAR(30) = NULL,
    @desde               DATE = NULL,
    @hasta               DATE = NULL,
    @limite              INT = 20 AS
BEGIN
    SET NOCOUNT ON;
    EXEC interno.usp_validar_cliente @codigo_cliente;
    EXEC interno.usp_validar_rango @desde, @hasta, 0;
    EXEC interno.usp_validar_limite @limite;
    IF @estado_comprobante IS NOT NULL
       AND @estado_comprobante NOT IN (N'valido', N'observado', N'anulado')
        THROW 50001, N'Estado de comprobante no válido.', 1;
    IF @codigo_cliente IS NULL AND @desde IS NULL
        THROW 50002, N'Indique un cliente o un rango de fechas de emisión.', 1;

    SELECT TOP (@limite)
           codigo_comprobante, codigo_cliente, tipo_comprobante, serie_numero, fecha_emision,
           importe, estado, observacion, COUNT(*) OVER () AS total_coincidencias
    FROM info.vw_comprobantes
    WHERE (@codigo_cliente IS NULL OR codigo_cliente = @codigo_cliente)
      AND (@estado_comprobante IS NULL OR estado = @estado_comprobante)
      AND (@desde IS NULL OR fecha_emision BETWEEN @desde AND @hasta)
    ORDER BY fecha_emision DESC, codigo_comprobante DESC
    OPTION (RECOMPILE);
END;
GO

CREATE OR ALTER PROCEDURE api.usp_honorarios
    @codigo_cliente   NVARCHAR(40) = NULL,
    @estado_honorario NVARCHAR(30) = NULL,
    @limite           INT = 20 AS
BEGIN
    SET NOCOUNT ON;
    EXEC interno.usp_validar_cliente @codigo_cliente;
    EXEC interno.usp_validar_limite @limite;
    IF @estado_honorario IS NOT NULL
       AND @estado_honorario NOT IN (N'pagado', N'pendiente', N'vencido')
        THROW 50001, N'Estado de honorario no válido.', 1;
    IF @codigo_cliente IS NULL AND @estado_honorario IS NULL
        THROW 50002, N'Indique un cliente o un estado de honorario.', 1;

    SELECT TOP (@limite)
           codigo_cliente, razon_social, codigo_contador, periodo, monto, fecha_vencimiento, estado,
           COUNT(*) OVER () AS total_coincidencias
    FROM info.vw_honorarios
    WHERE (@codigo_cliente IS NULL OR codigo_cliente = @codigo_cliente)
      AND (@estado_honorario IS NULL OR estado = @estado_honorario)
    ORDER BY fecha_vencimiento, codigo_cliente
    OPTION (RECOMPILE);
END;
GO

CREATE OR ALTER PROCEDURE api.usp_ficha_cliente
    @codigo_cliente NVARCHAR(40) AS
BEGIN
    SET NOCOUNT ON;
    IF @codigo_cliente IS NULL THROW 50002, N'Debe indicar el código del cliente.', 1;
    EXEC interno.usp_validar_cliente @codigo_cliente;

    SELECT TOP (1)
           codigo_cliente, razon_social, regimen, codigo_contador, fecha_inicio, honorario_mensual,
           COUNT(*) OVER () AS total_coincidencias
    FROM info.vw_clientes
    WHERE codigo_cliente = @codigo_cliente
    ORDER BY codigo_cliente;
END;
GO
