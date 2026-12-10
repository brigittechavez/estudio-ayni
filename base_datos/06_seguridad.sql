/* Usuario exclusivo del asistente con privilegio mínimo.
   Usuario y contraseña llegan desde .env; aquí no se escriben.

   AL ADAPTAR: edite únicamente el bloque "LISTA BLANCA". Debe haber un GRANT por
   cada operación de config/negocio.yaml, ni más ni menos. */
USE master;
GO
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'$(DB_USUARIO)')
    CREATE LOGIN [$(DB_USUARIO)] WITH PASSWORD = N'$(DB_PASSWORD)',
        CHECK_POLICY = ON, DEFAULT_DATABASE = [$(DB_NOMBRE)];
ELSE
    ALTER LOGIN [$(DB_USUARIO)] WITH PASSWORD = N'$(DB_PASSWORD)';
GO
DENY VIEW ANY DATABASE TO [$(DB_USUARIO)];
GO

USE [$(DB_NOMBRE)];
GO
IF USER_ID(N'$(DB_USUARIO)') IS NULL
    CREATE USER [$(DB_USUARIO)] FOR LOGIN [$(DB_USUARIO)] WITH DEFAULT_SCHEMA = api;
IF DATABASE_PRINCIPAL_ID(N'rol_asistente_lectura') IS NULL
    CREATE ROLE rol_asistente_lectura AUTHORIZATION dbo;
ALTER ROLE rol_asistente_lectura ADD MEMBER [$(DB_USUARIO)];
GO

/* ===================== LISTA BLANCA ===================== */
GRANT EXECUTE ON OBJECT::api.usp_obligaciones       TO rol_asistente_lectura;
GRANT EXECUTE ON OBJECT::api.usp_comprobantes       TO rol_asistente_lectura;
GRANT EXECUTE ON OBJECT::api.usp_honorarios         TO rol_asistente_lectura;
GRANT EXECUTE ON OBJECT::api.usp_ficha_cliente      TO rol_asistente_lectura;
GRANT SELECT  ON OBJECT::info.vw_resumen_cartera    TO rol_asistente_lectura;
/* ======================================================== */

/* Defensa en profundidad: aunque alguien conceda algo por error, DENY prevalece. */
DENY SELECT, INSERT, UPDATE, DELETE, EXECUTE, ALTER, REFERENCES ON SCHEMA::datos   TO rol_asistente_lectura;
DENY INSERT, UPDATE, DELETE, ALTER                              ON SCHEMA::info    TO rol_asistente_lectura;
DENY INSERT, UPDATE, DELETE, ALTER                              ON SCHEMA::api     TO rol_asistente_lectura;
DENY SELECT, INSERT, UPDATE, DELETE, EXECUTE, ALTER             ON SCHEMA::interno TO rol_asistente_lectura;
DENY CREATE TABLE, CREATE VIEW, CREATE PROCEDURE, CREATE FUNCTION                  TO rol_asistente_lectura;
GO
PRINT 'Seguridad aplicada.';
GO
