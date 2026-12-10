/* Crea la base de datos. El nombre llega desde .env (RAG_DB_NOMBRE).
   Los scripts de esta carpeta se ejecutan en orden alfabético y son idempotentes. */
IF DB_ID(N'$(DB_NOMBRE)') IS NULL
    CREATE DATABASE [$(DB_NOMBRE)] COLLATE Modern_Spanish_CI_AI;
GO
