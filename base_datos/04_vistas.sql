/* Vistas informativas: definen las columnas que pueden salir de la base.
   Ninguna incluye columnas SENSIBLES (RUC, representante, DNI, teléfono, correo,
   dirección, sueldo, colegiatura, usuario y clave SOL). */
USE [$(DB_NOMBRE)];
GO
IF SCHEMA_ID(N'info') IS NULL EXEC (N'CREATE SCHEMA info AUTHORIZATION dbo');
GO

CREATE OR ALTER VIEW info.vw_clientes AS
SELECT c.codigo AS codigo_cliente, c.razon_social, c.regimen, k.codigo AS codigo_contador,
       c.fecha_inicio, c.honorario_mensual
FROM datos.cliente AS c
JOIN datos.contador AS k ON k.contador_id = c.contador_id;
GO

CREATE OR ALTER VIEW info.vw_obligaciones AS
SELECT o.codigo AS codigo_obligacion, c.codigo AS codigo_cliente, c.razon_social, c.regimen,
       k.codigo AS codigo_contador, o.tipo, o.periodo, o.fecha_vencimiento, o.estado
FROM datos.obligacion AS o
JOIN datos.cliente AS c ON c.cliente_id = o.cliente_id
JOIN datos.contador AS k ON k.contador_id = c.contador_id;
GO

CREATE OR ALTER VIEW info.vw_comprobantes AS
SELECT p.codigo AS codigo_comprobante, c.codigo AS codigo_cliente, p.tipo AS tipo_comprobante,
       p.serie_numero, p.fecha_emision, p.importe, p.estado, p.observacion
FROM datos.comprobante AS p
JOIN datos.cliente AS c ON c.cliente_id = p.cliente_id;
GO

CREATE OR ALTER VIEW info.vw_honorarios AS
SELECT c.codigo AS codigo_cliente, c.razon_social, k.codigo AS codigo_contador,
       h.periodo, h.monto, h.fecha_vencimiento, h.estado
FROM datos.honorario AS h
JOIN datos.cliente AS c ON c.cliente_id = h.cliente_id
JOIN datos.contador AS k ON k.contador_id = c.contador_id;
GO

/* Vista agregada: es la única con permiso SELECT directo. Solo totales por contador. */
CREATE OR ALTER VIEW info.vw_resumen_cartera AS
SELECT k.codigo AS codigo_contador,
       (SELECT COUNT(*) FROM datos.cliente AS c WHERE c.contador_id = k.contador_id) AS clientes_a_cargo,
       (SELECT COUNT(*) FROM datos.obligacion AS o JOIN datos.cliente AS c ON c.cliente_id = o.cliente_id
         WHERE c.contador_id = k.contador_id AND o.estado = N'pendiente') AS obligaciones_pendientes,
       (SELECT COUNT(*) FROM datos.obligacion AS o JOIN datos.cliente AS c ON c.cliente_id = o.cliente_id
         WHERE c.contador_id = k.contador_id AND o.estado = N'vencida') AS obligaciones_vencidas,
       (SELECT COUNT(*) FROM datos.comprobante AS p JOIN datos.cliente AS c ON c.cliente_id = p.cliente_id
         WHERE c.contador_id = k.contador_id AND p.estado = N'observado') AS comprobantes_observados,
       (SELECT COUNT(*) FROM datos.honorario AS h JOIN datos.cliente AS c ON c.cliente_id = h.cliente_id
         WHERE c.contador_id = k.contador_id AND h.estado = N'vencido') AS honorarios_vencidos
FROM datos.contador AS k;
GO
