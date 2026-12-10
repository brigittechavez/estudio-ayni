/* Tablas transaccionales del Estudio Contable Ayni S.A.C. (datos ficticios).
   Esquema "datos": el usuario del asistente NO tiene acceso.
   Las columnas marcadas con SENSIBLE nunca aparecen en las vistas. */
USE [$(DB_NOMBRE)];
GO
IF SCHEMA_ID(N'datos') IS NULL EXEC (N'CREATE SCHEMA datos AUTHORIZATION dbo');
GO

/* Personal del estudio. */
IF OBJECT_ID(N'datos.contador') IS NULL
CREATE TABLE datos.contador (
    contador_id  INT            NOT NULL PRIMARY KEY,
    codigo       NVARCHAR(6)    NOT NULL UNIQUE,      -- CON-01
    nombre       NVARCHAR(80)   NOT NULL,             -- SENSIBLE
    colegiatura  NVARCHAR(15)   NOT NULL,             -- SENSIBLE
    correo       NVARCHAR(80)   NOT NULL,             -- SENSIBLE
    sueldo       DECIMAL(10,2)  NOT NULL              -- SENSIBLE
);

/* MYPEs atendidas por el estudio. */
IF OBJECT_ID(N'datos.cliente') IS NULL
CREATE TABLE datos.cliente (
    cliente_id         INT            NOT NULL PRIMARY KEY,
    codigo             NVARCHAR(7)    NOT NULL UNIQUE,  -- CLI-001
    razon_social       NVARCHAR(100)  NOT NULL,
    ruc                NCHAR(11)      NOT NULL,         -- SENSIBLE
    regimen            NVARCHAR(10)   NOT NULL
        CHECK (regimen IN (N'nrus', N'rer', N'rmt', N'general')),
    contador_id        INT            NOT NULL REFERENCES datos.contador,
    representante      NVARCHAR(80)   NOT NULL,         -- SENSIBLE
    dni_representante  NCHAR(8)       NOT NULL,         -- SENSIBLE
    telefono           NVARCHAR(15)   NOT NULL,         -- SENSIBLE
    correo             NVARCHAR(80)   NOT NULL,         -- SENSIBLE
    direccion          NVARCHAR(120)  NOT NULL,         -- SENSIBLE
    honorario_mensual  DECIMAL(10,2)  NOT NULL,
    fecha_inicio       DATE           NOT NULL
);

/* Credenciales de acceso a SUNAT: tabla protegida completa. */
IF OBJECT_ID(N'datos.credencial_sunat') IS NULL
CREATE TABLE datos.credencial_sunat (
    cliente_id   INT            NOT NULL PRIMARY KEY REFERENCES datos.cliente,
    usuario_sol  NVARCHAR(20)   NOT NULL,           -- SENSIBLE
    clave_sol    NVARCHAR(40)   NOT NULL,           -- SENSIBLE
    actualizado  DATE           NOT NULL
);

/* Obligaciones tributarias y laborales por periodo. */
IF OBJECT_ID(N'datos.obligacion') IS NULL
BEGIN
    CREATE TABLE datos.obligacion (
        obligacion_id       INT           NOT NULL PRIMARY KEY,
        codigo              NVARCHAR(9)   NOT NULL UNIQUE,  -- OBL-00001
        cliente_id          INT           NOT NULL REFERENCES datos.cliente,
        tipo                NVARCHAR(25)  NOT NULL
            CHECK (tipo IN (N'igv_renta', N'cuota_nrus', N'plame', N'libros_electronicos')),
        periodo             NCHAR(7)      NOT NULL,         -- AAAA-MM
        fecha_vencimiento   DATE          NOT NULL,
        estado              NVARCHAR(12)  NOT NULL
            CHECK (estado IN (N'pendiente', N'presentada', N'vencida')),
        fecha_presentacion  DATE          NULL
    );
    CREATE INDEX ix_obligacion_vencimiento ON datos.obligacion (fecha_vencimiento) INCLUDE (cliente_id, estado);
END;

/* Comprobantes electrónicos registrados por el estudio. */
IF OBJECT_ID(N'datos.comprobante') IS NULL
BEGIN
    CREATE TABLE datos.comprobante (
        comprobante_id  INT            NOT NULL PRIMARY KEY,
        codigo          NVARCHAR(9)    NOT NULL UNIQUE,  -- CPE-00001
        cliente_id      INT            NOT NULL REFERENCES datos.cliente,
        tipo            NVARCHAR(20)   NOT NULL
            CHECK (tipo IN (N'factura', N'boleta', N'nota_credito', N'recibo_honorarios')),
        serie_numero    NVARCHAR(13)   NOT NULL,
        fecha_emision   DATE           NOT NULL,
        importe         DECIMAL(12,2)  NOT NULL,
        estado          NVARCHAR(10)   NOT NULL
            CHECK (estado IN (N'valido', N'observado', N'anulado')),
        observacion     NVARCHAR(300)  NOT NULL          -- texto libre: NO CONFIABLE
    );
    CREATE INDEX ix_comprobante_fecha ON datos.comprobante (fecha_emision) INCLUDE (cliente_id, estado);
END;

/* Honorarios que el estudio cobra a cada cliente. */
IF OBJECT_ID(N'datos.honorario') IS NULL
CREATE TABLE datos.honorario (
    honorario_id       INT            NOT NULL PRIMARY KEY,
    cliente_id         INT            NOT NULL REFERENCES datos.cliente,
    periodo            NCHAR(7)       NOT NULL,
    monto              DECIMAL(10,2)  NOT NULL,
    fecha_vencimiento  DATE           NOT NULL,
    estado             NVARCHAR(10)   NOT NULL
        CHECK (estado IN (N'pagado', N'pendiente', N'vencido')),
    fecha_pago         DATE           NULL,
    UNIQUE (cliente_id, periodo)
);
GO
